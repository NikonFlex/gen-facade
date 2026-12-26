"""Exploratory extension on the exact same real plans with all checkpoints frozen."""

import json

import torch

from . import inputs, net, repair, study, totals

EXTRA = inputs.ROOT / "extra"


def controls():
    return ("before", *net.METHODS[1:])


def run():
    torch.set_num_threads(1)
    plans = json.loads((inputs.FILES / "resval.json").read_text())
    models = {k: study.load(k) for k in net.METHODS}
    folders = [EXTRA / name for name in (*net.METHODS[1:], "natural")]
    for folder in folders:
        folder.mkdir(exist_ok=True, parents=True)
    for i, p in enumerate(plans):
        path = f"{i:03}.json"
        before = json.loads((study.RAW / "before" / path).read_text())
        for name in net.METHODS[1:]:
            rec = study.series(p, models[name], before["seed"])
            inputs.store(EXTRA / name / path, rec)
        items = before["samples"]
        ids = [j for j, t in enumerate(items) if not t["metrics"]["full"]]
        change = repair.compare(p, models[study.MULTI], items, ids, 862400 + i)
        inputs.store(EXTRA / "natural" / path, change)
        print(i, p["id"], flush=True)


def summarize():
    rows = {"before": [totals.measures(r) for r in totals.read("before")]}
    # Same reporting code in a separate process, leave primary artifacts untouched.
    study.RAW = EXTRA
    for name in net.METHODS[1:]:
        rows[name] = [totals.measures(r) for r in totals.read(name)]
    result = dict(
        means={k: totals.summarize(v) for k, v in rows.items()},
        rows=rows,
        diff={k: totals.diff(rows["before"], rows[k], rows[k][0]) for k in net.METHODS[1:]},
        repair=totals.intervention("natural"),
        raw={str(p): inputs.digest(p) for p in sorted(EXTRA.glob("*/*.json"))},
    )
    inputs.store(EXTRA / "summary.json", result)


if __name__ == "__main__":
    run()
    summarize()
