"""Матрица горизонтального решения GPT и высот из 31 дома."""
import json
from pathlib import Path

from genfacade import config
from genfacade.datasets import store
from genfacade.follow import follow
from genfacade.schema import ElementClass, FacadeSheet, Mode, Source
from genfacade.snap import snap
from genfacade.train import evaluate, tokens
from tools.hybrid.gf40 import catalogue, measure, transfer
from tools.hybrid.gf41 import ledger


def revise(sheet, table):
    levels = sheet.spec.floor_levels()
    new = sheet.model_copy(deep=True)
    for face in new.facades:
        moves = {}
        for e in face.elements:
            if e.cls != ElementClass.WINDOW or not e.floor or e.floor > sheet.spec.floors:
                continue
            key = min(table, key=lambda x: (round(abs(x-e.w_m), 4), x))
            offset, height = table[key]
            moves[e.id] = e.model_copy(update={"y_m": levels[e.floor-1]+offset, "h_m": height})
        face.elements = [moves.get(e.id) or follow(e, moves, face.elements) for e in face.elements]
    return new


def f1(metrics):
    a, b, c = metrics
    return 2*a/max(1, b+c)


def medoid(sheets, records):
    ranks = []
    for i, a in enumerate(sheets):
        similarity = sum(f1(transfer.matches(a, b, ElementClass.WINDOW))
                         for j, b in enumerate(sheets) if i != j)
        ranks.append((not records[i]["base"]["errors"], similarity, -i))
    return -max(ranks)[2]


def data(group, cfg):
    if group == "fresh":
        for uid in json.loads((ledger.OUT/"manifest.json").read_text())["ids"]:
            target = store.read(ledger.ROOT, Source.SYNTHETIC, uid[3:]).sheet
            for mode in Mode:
                sheets = [FacadeSheet.model_validate_json(
                    (ledger.OUT/f"{uid}-{mode}-adapted-{seed}.sheet").read_text())
                    for seed in range(3)]
                yield uid, mode, target, sheets
    else:
        words = tokens.vocabulary(cfg)
        for r in json.loads(Path(f"outputs/{group}/adapted.json").read_text())["rows"]:
            uid, mode = r["id"], Mode(r["mode"])
            if group == "manual":
                target = store.read(Path("../gen-facade/data/samples"), Source.MANUAL, uid).sheet
            else:
                target = store.read(Path("outputs/hold/work"), Source.SYNTHETIC, uid[3:]).sheet
            case = evaluate.Case(uid, mode, [], [], evaluate._as_input(target, mode))
            raw = evaluate.judge(r["answer"], case, words, cfg).sheet
            yield uid, mode, target, [snap(raw, cfg.checks)]


def assess(sheet, target, table, cfg):
    base = measure.measure(target, sheet, cfg)
    trial = revise(sheet, table)
    a, b = [sorted((f.side.index, w.id, w.x_m, w.w_m) for f in s.facades
                   for w in f.elements if w.fixed) for s in (sheet, trial)]
    if a != b:
        raise ValueError("изменены закреплённые поля")
    new = measure.measure(target, trial, cfg)
    return dict(base=base, revision=new, safe=base if new["errors"] else new)


def report(rows):
    for group in ("fresh", "rotation", "manual"):
        for mode in Mode:
            subset = [r for r in rows if r["mode"] == mode and r["group"] == group]
            if not subset:
                continue
            for choice in (["first", "median", "all"] if group == "fresh" else ["first"]):
                selected = [r for r in subset if choice == "all" or
                            (r["selected"] if choice == "median" else r["seed"] == 0)]
                summary = []
                for arm in ("base", "safe"):
                    for key in ("window", "strict"):
                        values = zip(*(r[arm][key] for r in selected), strict=True)
                        summary.append(round(f1(list(map(sum, values))), 4))
                print(group, mode, choice, len(selected), summary,
                      sum(bool(r["revision"]["errors"]) for r in selected), flush=True)


if __name__ == "__main__":
    cfg = config.load()
    table = catalogue.catalogue(transfer.strict(catalogue.ROOT))
    rows = []
    for group in ("fresh", "rotation", "manual"):
        for uid, mode, target, sheets in data(group, cfg):
            records = [assess(sheet, target, table, cfg) for sheet in sheets]
            best = medoid(sheets, records)
            rows.extend(dict(group=group, id=uid, mode=mode, seed=i, selected=i == best, **r)
                        for i, r in enumerate(records))
        (ledger.OUT/"heights.json").write_text(json.dumps(rows, ensure_ascii=False))
        print(group, len(rows), flush=True)
    report(rows)
