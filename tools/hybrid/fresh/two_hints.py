"""D27. Два раскрытых фасада и общий набор скрытых целей для всех правил."""

import json
from statistics import mean

import numpy

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.apertures import ROOT
from tools.hybrid.fresh.room_choice import OUT, export, inputs


def trial(side, y, pitch, by_side=False):
    if len(set(side)) < 3:
        return {}
    i, j = numpy.where(side[:, None] != side[None, :])
    hidden = (side[None, :] != side[i, None]) & (side[None, :] != side[j, None])
    frequency = (side[:, None] == side[None, :]).sum(1)
    weights = 1 / (frequency[i] * frequency[j]) if by_side else None
    fixed = numpy.broadcast_to([0.9, 2.1], (len(i), 2))
    mid = (y[i] + y[j]) / 2
    methods = dict(
        fixed=fixed,
        prop=numpy.broadcast_to([0.3 * pitch, 0.75 * pitch], fixed.shape),
        first=y[i],
        mid=mid,
    )
    masks = {}
    for tol in (25, 100, 200):
        mask = numpy.max(abs(y[i] - y[j]), axis=1) <= tol / 1000 + 1e-7
        masks[f"agree{tol}"] = numpy.average(mask, weights=weights)
        methods[f"agree{tol}"] = numpy.where(mask[:, None], mid, fixed)

    def average(data):
        return numpy.average((data * hidden).sum(1) / hidden.sum(1), weights=weights)

    result = {}
    for name, p in methods.items():
        low, high = p[:, 0, None], p[:, 1, None]
        intersect = numpy.maximum(0, numpy.minimum(high, y[:, 1]) - numpy.maximum(low, y[:, 0]))
        union = numpy.maximum(high, y[:, 1]) - numpy.minimum(low, y[:, 0])
        iou = intersect / union
        err = abs(p[:, None, :] - y).mean(-1) * 1000
        result[name] = dict(
            pairs=len(i),
            applied=masks.get(name, float(name in (vocab.FIRST_HINT, "mid"))),
            mae=average(err),
            v50=average(iou >= 0.5 - 1e-7),
            v75=average(iou >= 0.75 - 1e-7),
            outside=numpy.average(((low < 0) | (high > pitch + 1e-7)).ravel(), weights=weights),
        )
    for name, p in masks.items():
        result[name.replace("agree", "random")] = {
            k: (1 - p) * v + p * result["mid"][k] for k, v in result["fixed"].items()
        }
    return result


def examples(source, by_side):
    if isinstance(source, str):
        with numpy.load(ROOT / f"{source}.npz") as d:
            for x, y, valid in zip(d["x"], d["y"], d["valid"], strict=True):
                keep = valid & (x[:, 1] == 0)
                yield trial(x[keep, 0], y[keep].astype(float), float(x[0, 2]), by_side)
    else:
        rows = json.loads((source / "given.json").read_text())
        data = [t for t in json.loads((source / "truth.json").read_text()) if not t["level"]]
        yield trial(
            numpy.array([t["side"] for t in data]),
            numpy.array([[t["sill"], t["sill"] + t["height"]] for t in data]),
            rows[0]["pitch"],
            by_side,
        )


def report(source, by_side=False):
    raw = list(examples(source, by_side))
    items = [x for x in raw if x]
    for key in items[0]:
        yield dict(
            dataset=source if isinstance(source, str) else source.name,
            method=key,
            plans=len(items),
            skipped=len(raw) - len(items),
            **{k: mean(x[key][k] for x in items) for k in items[0][key]},
        )


if __name__ == "__main__":
    export(
        [r for s in ("validation", "shift", *inputs()) for r in report(s)], OUT / "two-hints.tsv"
    )
    export(
        [r for s in ("validation", "shift", *inputs()) for r in report(s, True)],
        OUT / "two-sides.tsv",
    )
