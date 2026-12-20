"""D24–25. Замороженный выбор участков, отдельный контроль подсказки размера."""

import json
from statistics import mean

import numpy

from tools.hybrid.fresh.generate import runs, violations
from tools.hybrid.fresh.joint_rooms import MODELS, SEEDS, balanced, network, predict
from tools.hybrid.fresh.measure import evaluate, f1
from tools.hybrid.fresh.room_choice import OUT, PATH, axes, export, inputs, sections
from tools.hybrid.fresh.rooms import DIMS, spans

NAMES = {
    "lev2": dict(S=["mud", "bath", "open"], E=["open"], N=["open", "C", "B", "A"], W=["A", "mud"]),
    "lev3": dict(E=["bed1", "open"], N=["open"], W=["open", "bath", "bed2"], S=["bed2", "bed1"]),
}
FORMATS = {"base": (1.2, 0.9, 1.2), "wide": (1.8, 0.9, 1.2), "tall": (0.9, 0.5, 2.1)}


def slots(row, i, parts):
    if row["windows"]:
        raise ValueError("Оси открыты")
    return [
        (i, max(lo, a), min(hi, b), k)
        for a, b, k in parts
        for lo, hi in runs(row)
        if min(hi, b) - max(lo, a) >= 0.9 - 1e-9
    ]


def prepare(path):
    rows = [r for r in json.loads((path / "blind.json").read_text()) if r["level"] == 0]
    seg = []
    for i, r in enumerate(rows):
        if path.name == "kit":
            parts = spans(r, json.loads((PATH / "spaces.json").read_text()), DIMS, 0.35)
        else:
            parts = [
                (*s, k)
                for s, k in zip(sections(path.name, r), NAMES[path.name][r["side"]], strict=True)
            ]
        seg.extend(slots(r, i, parts))
    return rows, seg


def choose(rows, seg):
    import torch

    lengths = numpy.array([b - a for _, a, b, _ in seg])
    walls = numpy.array([i for i, *_ in seg])
    groups = numpy.unique([k for *_, k in seg], return_inverse=True)[1]
    pool = numpy.zeros(len(seg), dtype=bool)
    for i in numpy.unique(walls):
        for g in numpy.unique(groups[walls == i]):
            idx = numpy.flatnonzero((walls == i) & (groups == g))
            pool[idx[lengths[idx].argmax()]] = True
    ids = [numpy.flatnonzero(pool & (groups == g)) for g in numpy.unique(groups)]
    other = numpy.zeros(len(seg))
    long = numpy.zeros(len(seg), dtype=bool)
    single = numpy.zeros(len(seg), dtype=bool)
    for idx in ids:
        long[idx[lengths[idx].argmax()]] = True
        if len(idx) == 1:
            single[idx] = True
        for j in idx:
            other[j] = max(lengths[idx[idx != j]], default=0.0)
    result = {
        "all": numpy.ones_like(pool),
        "separate": pool,
        "long": long,
        "ratio": pool & (lengths >= 0.75 * other),
    }
    mask = numpy.zeros_like(pool)
    mask[pool] = balanced(lengths[pool], walls[pool], groups[pool])
    result["balance"] = mask
    for mode in ("local", "linked"):
        data = (
            numpy.stack(
                [
                    lengths,
                    [rows[i]["length"] for i in walls],
                    other if mode == "linked" else numpy.zeros_like(other),
                ],
                axis=1,
            )
            / 10
        )
        for seed in SEEDS:
            net = network()
            net.load_state_dict(torch.load(MODELS / f"{mode}-{seed}.pt", weights_only=True))
            chosen = pool & ((predict(net.eval(), data) > 0) | single)
            result[f"{mode}_{seed}"] = chosen.copy()
            for idx in ids:
                if not chosen[idx].any():
                    chosen[idx] = long[idx]
            result[f"{mode}_safe_{seed}"] = chosen
    return result


def project(rows, seg, mask, fmt):
    width, sill, height = fmt
    preds = []
    for active, (i, a, b, _) in zip(mask, seg, strict=True):
        box = dict(offset=(a + b) / 2, width=width, sill=sill, height=height, side=rows[i]["side"])
        if active and width <= b - a + 1e-8 and not violations(rows[i], box):
            preds.append(box)
    return preds


def omit(seg, i, x, mask=None):
    return min(
        (j for j, (k, *_) in enumerate(seg) if k == i and (mask is None or mask[j])),
        key=lambda j: abs((seg[j][1] + seg[j][2]) / 2 - x),
        default=None,
    )


def by_side(rows, boxes, truth):
    pairs = [
        ([b for b in boxes if b["side"] == r["side"]], [t for t in truth if t["side"] == r["side"]])
        for r in rows
    ]
    return pairs


def score(rows, boxes, truth):
    pairs = by_side(rows, boxes, truth)
    n, m = len(boxes), len(truth)
    hits = sum(axes(b, g, 0.15) for b, g in pairs)
    out = dict(
        n=n,
        total=m,
        hits=hits,
        missing=m - hits,
        extra=n - hits,
        blank=sum(len(b) for b, g in pairs if not g),
        f150=f1(n, hits, m),
        f300=f1(n, sum(axes(b, g, 0.3) for b, g in pairs), m),
    )
    for k in ("x50", "x75", "mask50", "mask75"):
        out[k] = f1(n, sum(evaluate(b, g, k)[1] for b, g in pairs), m)
    return out


def project_data(path):
    rows, seg = prepare(path)
    choices = choose(rows, seg)
    truth = [t for t in json.loads((path / "truth.json").read_text()) if t["level"] == 0]
    return rows, seg, choices, truth


def evaluate_project(path):
    rows, seg, choices, truth = project_data(path)
    for name, mask in choices.items():
        for label, fmt in FORMATS.items():
            boxes = project(rows, seg, mask, fmt)
            yield dict(
                project=path.name,
                method=name,
                format=label,
                lost=int(mask.sum()) - len(boxes),
                **score(rows, boxes, truth),
            )


def hints(path):
    rows, seg, choices, truth = project_data(path)
    for name in ["all", "long", "ratio", "balance"]:
        records = {k: [] for k in (*FORMATS, "copy")}
        for j, t in enumerate(truth):
            mask = choices[name].copy()
            i = next(i for i, r in enumerate(rows) if r["side"] == t["side"])
            skip = omit(seg, i, t["offset"], mask)
            if skip is not None:
                mask[skip] = False
            target = truth[:j] + truth[j + 1 :]
            for label, fmt in dict(FORMATS, copy=(t["width"], t["sill"], t["height"])).items():
                boxes = project(rows, seg, mask, fmt)
                records[label].append(
                    dict(lost=int(mask.sum()) - len(boxes), **score(rows, boxes, target))
                )
        for key, data in records.items():
            yield dict(
                project=path.name,
                method=name,
                format=key,
                hints=len(data),
                worst75=min(d["mask75"] for d in data),
                **{k: mean(d[k] for d in data) for k in data[0]},
            )


if __name__ == "__main__":
    import torch

    torch.set_num_threads(1)
    paths = [p for p in inputs() if p.name in ("kit", *NAMES)]
    export([s for p in paths for s in evaluate_project(p)], OUT / "joint-projects.tsv")
    export([s for p in paths for s in hints(p)], OUT / "joint-hints.tsv")
