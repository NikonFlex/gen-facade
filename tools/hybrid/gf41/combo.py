"""Перенос осей, высоты и выбор среди сохранённых ответов без доступа к эталону."""
import json
from pathlib import Path

from genfacade import baselines, config
from genfacade.datasets import store
from genfacade.schema import Mode, Source, Split
from genfacade.snap import snap
from genfacade.train import evaluate, tokens
from tools.hybrid.gf40 import catalogue, measure, transfer
from tools.hybrid.gf41 import axes, confirm, heights, ledger

OUT = ledger.OUT/"combo.json"
MANUAL = Path("../gen-facade/data/samples")
VAL = ("st-104890 st-106763 st-108060 st-108242 st-18457 st-25739 st-39522 st-43341 "
       "st-53626 st-54687 st-55255 st-55356 st-55357 st-55409 st-55437").split()


def inputs(group):
    manual = group == "val"
    series = ledger if group == "411000" else confirm
    names = VAL if manual else json.loads((series.OUT/"manifest.json").read_text())["ids"]
    runs = []
    for seed, tag in enumerate(("adapted", "seed1", "seed2")):
        if manual:
            data = json.loads(Path(f"outputs/manual/{tag}.json").read_text())
            if data["ids"] != VAL:
                raise ValueError(tag)
            rows = data["rows"]
        else:
            rows = [r for p in series.OUT.glob(f"adapted-{seed}-*.json")
                    for r in json.loads(p.read_text())]
        by_key = {(r["id"], Mode(r["mode"])): r["answer"] for r in rows}
        if len(rows) != len(by_key) or set(by_key) != {(n, m) for n in names for m in Mode}:
            raise ValueError((group, tag))
        runs.append(by_key)
    for uid in names:
        if manual:
            sample = store.read(MANUAL, Source.MANUAL, uid)
            if sample.split != Split.VAL or sample.id != uid:
                raise ValueError(uid)
        else:
            sample = store.read(series.ROOT, Source.SYNTHETIC, uid[3:])
        for mode in Mode:
            yield uid, mode, sample.sheet, [run[uid, mode] for run in runs]


def locks(sheet):
    return sorted((f.side.index, w.id, w.cls, w.x_m, w.w_m) for f in sheet.facades
                  for w in f.elements if w.fixed)


def candidates(raw, table, cfg, score):
    base = snap(raw, cfg.checks)
    joint = axes.replace(base, [axes.follow_axes(a, b, cfg.checks)
                                for a, b in zip(raw.facades, base.facades, strict=True)])
    if locks(base) != locks(joint):
        raise ValueError("изменён план")
    if score(joint)["errors"] or score(joint)["axes"][0] < score(base)["axes"][0]:
        joint = base
    final = heights.revise(joint, table)
    if locks(base) != locks(final):
        raise ValueError("изменён план")
    rejected = bool(score(final)["errors"])
    return dict(base=base, axes=joint, hybrid=joint if rejected else final), rejected


def compare(case, answers, target, ctx):
    cfg, table, words = ctx
    cache = {}

    def score(sheet):
        key = sheet.model_dump_json()
        if key not in cache:
            cache[key] = dict(**measure.measure(target, sheet, cfg),
                              axes=axes.counts(sheet, cfg.checks))
        return cache[key]

    rule = baselines.genplan(case.bare, cfg)
    controls = dict(rule=score(rule))
    if case.mode == Mode.WITH_OPENINGS:
        controls["table"] = score(catalogue.fill(rule.model_copy(deep=True), table))
    variants, rejected = [], []
    for answer in answers:
        raw = evaluate.judge(answer, case, words, cfg).sheet
        arms, reject = candidates(raw, table, cfg, score)
        variants.append(arms)
        rejected.append(reject)
    result = {}
    for arm in variants[0]:
        sheets = [v[arm] for v in variants]
        stats = [score(s) for s in sheets]
        pick = heights.medoid(sheets, [dict(base=s) for s in stats])
        valid = [s for s, m in zip(sheets, stats, strict=True) if not m["errors"]]
        result[arm] = dict(stats=stats, pick=pick, diversity=ledger.diversity(valid))
    return dict(controls=controls, arms=result, rejected=rejected, floors=target.spec.floors)


def run(groups, out):
    cfg = config.load()
    table = catalogue.catalogue(transfer.strict(catalogue.ROOT))
    ctx = cfg, table, tokens.vocabulary(cfg)
    rows = []
    for group in groups:
        for uid, mode, target, answers in inputs(group):
            case = evaluate.Case(uid, mode, [], [], evaluate._as_input(target, mode))
            row = compare(case, answers, target, ctx)
            rows.append(dict(group=group, uid=uid, mode=mode, **row))
            print(group, uid, mode, len(rows), flush=True)
            out.with_suffix(".part").write_text(json.dumps(rows, ensure_ascii=False))
    out.with_suffix(".part").replace(out)


if __name__ == "__main__":
    run(("421000", "val"), OUT)
