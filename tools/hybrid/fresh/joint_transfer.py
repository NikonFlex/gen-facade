"""D26. Размер образца с исключением целого фасада из оценки."""

import json
from statistics import mean

import numpy as np
import torch

from tools.hybrid.fresh.generate import layout, runs, violations
from tools.hybrid.fresh.joint_scores import FORMATS, choose, prepare, project
from tools.hybrid.fresh.measure import evaluate, f1
from tools.hybrid.fresh.room_choice import OUT, axes, export, inputs


def given(rows, fmt):
    _, sill, height = fmt
    blocks = [
        dict(**w, side=r["side"], sill=sill, height=height) for r in rows for w in r["windows"]
    ]
    mapped = {r["side"]: r for r in rows}
    return [w for w in blocks if not violations(mapped[w["side"]], w)]


def sources(path):
    known = [r for r in json.loads((path / "given.json").read_text()) if not r["level"]]
    rows = [r for r in json.loads((path / "blind.json").read_text()) if not r["level"]]
    if any(r["windows"] for r in rows):
        raise ValueError("Оси открыты")
    seg = [
        (i, x["offset"] - 2.1, x["offset"] + 2.1, None)
        for i, r in enumerate(rows)
        for x in layout(runs(r), 4.2, 1.2)
    ]
    yield "grid", seg, np.ones(len(seg), dtype=bool), rows
    if path.name != "skr":
        _, seg = prepare(path)
        for key, mask in choose(rows, seg).items():
            if key in ("all", "ratio") or "_safe_" in key:
                yield key, seg, mask, rows
    yield "given", [], None, known


def grid(rows, seg, fmt):
    result = []
    for i, a, b, _ in seg:
        w = dict(side=rows[i]["side"], offset=(a + b) / 2, width=fmt[0], sill=fmt[1], height=fmt[2])
        if not violations(rows[i], w):
            result.append(w)
    return result


def metrics(rows, truth, boxes, open_side):
    pairs = [
        ([b for b in boxes if b["side"] == r["side"]], [t for t in truth if t["side"] == r["side"]])
        for r in rows
        if r["side"] != open_side
    ]
    total = sum(len(g) for _, g in pairs)
    n = sum(len(b) for b, _ in pairs)
    hits = sum(evaluate(b, g, "mask75")[1] for b, g in pairs)
    return dict(
        n=n,
        total=total,
        f150=f1(n, sum(axes(b, g, 0.15) for b, g in pairs), total),
        mask50=f1(n, sum(evaluate(b, g, "mask50")[1] for b, g in pairs), total),
        hits75=hits,
        mask75=f1(n, hits, total),
        recall75=hits / total,
        subset75=f1(hits, hits, total),
    )


def trials(path):
    variants = list(sources(path))
    truth = [t for t in json.loads((path / "truth.json").read_text()) if not t["level"]]
    for key, seg, mask, rows in variants:
        for side in sorted({t["side"] for t in truth}):
            samples = [t for t in truth if t["side"] == side]
            for label in ("base", "vertical", "copy"):
                records = []
                for t in samples:
                    fmt = (
                        FORMATS["base"]
                        if label == "base"
                        else (t["width"] if label == "copy" else 1.2, t["sill"], t["height"])
                    )
                    if key == "given":
                        boxes = given(rows, fmt)
                        planned = sum(len(r["windows"]) for r in rows if r["side"] != side)
                    else:
                        boxes = (
                            grid(rows, seg, fmt) if key == "grid" else project(rows, seg, mask, fmt)
                        )
                        planned = sum(
                            int(active)
                            for active, (i, *_) in zip(mask, seg, strict=True)
                            if rows[i]["side"] != side
                        )
                    data = metrics(rows, truth, boxes, side)
                    records.append(dict(lost=planned - data["n"], **data))
                yield dict(
                    project=path.name,
                    method=key,
                    mode=label,
                    side=side,
                    samples=len(samples),
                    **{k: mean(r[k] for r in records) for k in records[0]},
                )


def summary(rows):
    for p, m, k in sorted({(x["project"], x["method"], x["mode"]) for x in rows}):
        data = [x for x in rows if (x["project"], x["method"], x["mode"]) == (p, m, k)]
        yield dict(
            project=p,
            method=m,
            mode=k,
            sides=len(data),
            worst=min(x["mask75"] for x in data),
            **{
                key: mean(x[key] for x in data)
                for key in data[0]
                if key not in ("project", "method", "mode", "side", "samples")
            },
        )


if __name__ == "__main__":
    torch.set_num_threads(1)
    results = [x for p in inputs() if p.name in ("kit", "skr", "lev2", "lev3") for x in trials(p)]
    export(results, OUT / "joint-sides.tsv")
    export(list(summary(results)), OUT / "joint-transfer.tsv")
