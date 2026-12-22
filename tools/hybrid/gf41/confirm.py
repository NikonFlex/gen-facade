"""Замороженный повтор на следующей серии 421000. Отдельный каталог результатов."""
import json
from pathlib import Path

from genfacade import config
from genfacade.datasets import store
from genfacade.schema import Mode, Source
from genfacade.train import evaluate, tokens
from tools.hybrid.gf40 import catalogue, generalize, transfer
from tools.hybrid.gf41 import axes, heights, ledger, summary

OLD = Path("outputs/night")
ROOT = Path("outputs/confirm/external")
OUT = Path("outputs/repeat")


def freeze(root=ROOT, out=OUT, prefix="r3-", previous_sets=()):
    data = generalize.examples(root, out, "rotation")
    samples = {prefix+k[3:]: s for k, s in data.items()}
    old = out/"input"
    previous = [store.read(old, Source.SYNTHETIC, k).plan.outline
                for k, v in json.loads((old/"ids.json").read_text()).items() if v == "val"]
    for folder, source in [("hold/work", Path("outputs/rotation/adapted.json")),
                           ("fresh/external", OLD/"manifest.json"), *previous_sets]:
        previous += [store.read(Path("outputs")/folder, Source.SYNTHETIC, k[3:]).plan.outline
                     for k in json.loads(source.read_text())["ids"]]
    record = dict(ids=list(samples), unseen=[k for k, s in samples.items()
                  if generalize.distant(s.plan.outline, previous)], seeds=list(transfer.SEEDS))
    manifest = out/"manifest.json"
    if manifest.exists() and json.loads(manifest.read_text()) != record:
        raise ValueError("изменился состав серии")
    manifest.write_text(json.dumps(record))
    print(record, flush=True)
    return samples


def extra(samples, cfg):
    table = catalogue.catalogue(transfer.strict(catalogue.ROOT))
    words = tokens.vocabulary(cfg)
    records, alignment = [], []
    for seed in transfer.SEEDS:
        for i in range(0, 2*len(samples), 8):
            for r in json.loads(ledger.path("adapted", seed, i).read_text()):
                uid, mode = r["id"], Mode(r["mode"])
                target = samples[uid].sheet
                case = evaluate.Case(uid, mode, [], [], evaluate._as_input(target, mode))
                raw = evaluate.judge(r["answer"], case, words, cfg).sheet
                if raw is None:
                    failure = ledger.verify(None, target, cfg)
                    failure["strict"] = failure["window"]
                    records.append(dict(group="fresh", id=uid, mode=mode, seed=seed,
                                        base=failure, safe=failure, revision=failure))
                    if mode == Mode.WITH_OPENINGS:
                        alignment.append(dict(id=uid, seed=seed, raw=[0, 0], plan=[0, 0],
                                              snap=[0, 0], joint=[0, 0], old=failure,
                                              new=failure, rejected=True))
                    continue
                normal = axes.snap(raw, cfg.checks)
                extra = heights.assess(normal, target, table, cfg)
                records.append(dict(group="fresh", id=uid, mode=mode, seed=seed, **extra))
                if mode == Mode.WITH_OPENINGS:
                    alignment.append(dict(id=uid, seed=seed, **axes.compare(raw, target, cfg)))
        print("измерены", seed, len(records), flush=True)
    (OUT/"axes.json").write_text(json.dumps(alignment, ensure_ascii=False))
    (OUT/"heights.json").write_text(json.dumps(records, ensure_ascii=False))
    rows = json.loads((OUT/"rows.json").read_text())
    scores = summary.exam()
    key = lambda r: (r["id"], r["mode"], r["seed"])  # noqa: E731
    indexed = {key(r): r for r in rows}
    pairs = [dict(id=r["id"], mode=r["mode"], seed=r["seed"], initial=r["base"],
                  adapted=r["safe"], rule=indexed[key(r)]["rule"]) for r in records]
    unseen = json.loads((OUT/"manifest.json").read_text())["unseen"]
    for name, grid in [("models", rows), ("heights", pairs)]:
        for state, group in [("first", [r for r in grid if r["seed"] == 0]), ("all", grid),
                             ("unseen", [r for r in grid if r["id"] in unseen])]:
            if group:
                (OUT/f"{name}-{state}.json").write_text(json.dumps(scores(group)))


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    ledger.OUT = OUT
    cfg = config.load()
    samples = freeze()
    ledger.decode(samples, cfg)
    ledger.evaluate_all(samples, cfg)
    extra(samples, cfg)
