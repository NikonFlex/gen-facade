"""Rotation certificates, paired effects, and exchanges of actual openings."""

import copy
import json

import numpy

from tools.hybrid.gf862.core import inputs

from .metric import baselines, perturb, run
from .style.metrics import paired
from .transport import ROOT, invariant

BATH = perturb.RoomFunction.BATH.value
DIR = ROOT / "metric"


def move(target, source):
    target["x"] += (target["w"] - source["w"]) / 2
    target["y"] = source["y"] + 3 * (target["floor"] - source["floor"])
    for k in ("w", "h", "shape"):
        target[k] = source[k]


def exchange(walls, level):
    out = copy.deepcopy(walls)
    holes = [e for w in out for e in w["windows"]]
    living = [e for e in holes if e["use"] in perturb.LIVING_USES]
    bath = [e for e in holes if e["use"] == BATH]
    n = round(level * min(len(living), len(bath)))
    for a, b in zip(living[:n], bath[:n], strict=True):
        saved = a.copy()
        move(a, b)
        move(b, saved)
    return out


def swap(h):
    walls = h["original_walls"]
    levels = perturb.ROOM_SWAP_LEVELS
    altered = [exchange(walls, f) for f in levels]
    scores = [baselines.all_metrics(walls, w) for w in altered]
    rho = {k: run.spearman_rho(list(levels), [s[k] for s in scores]) for k in run.ALL_SERIES}
    return dict(id=h["id"], levels=levels, walls=altered, scores=scores, spearman=rho)


def macro(rows):
    x = numpy.asarray(rows, float)
    ids = numpy.random.default_rng(863).integers(len(x), size=(10000, len(x)))
    bs = numpy.nanmean(x[ids], axis=1).mean(1)
    lo, hi = numpy.quantile(bs, [0.025, 0.975])
    return dict(mean=float(numpy.nanmean(x, axis=0).mean()), lo=float(lo), hi=float(hi))


def paired_curves(houses):
    names = list(houses[0]["families"])[:3]
    table = {}
    for m in run.ALL_SERIES:
        entries = []
        for h in houses:
            fam = h["families"]
            entries.append([fam[k]["spearman"][m] if fam[k] else numpy.nan for k in names])
        table[m] = numpy.array(entries)
    return {m: dict(score=macro(v), gap=macro(table["fgw"] - v)) for m, v in table.items()}


def rotation(h):
    w = h["original_walls"]
    d = [invariant(w, w[i:] + w[:i]) for i in range(len(w))]
    changed = drops = rises = 0
    steps = h["deletion"]["points"]
    for a, b in zip(steps, steps[1:], strict=False):
        if a["dropped"] != b["dropped"]:
            delta = b["metrics"]["fgw"] - a["metrics"]["fgw"]
            drops += int(delta < -1e-8)
            rises += int(delta > 1e-8)
            changed += 1
    return dict(id=h["id"], distances=d, changed=changed, drops=drops, rises=rises)


def main():
    raw = json.loads((DIR / "raw.json").read_text())
    fixed = json.loads((DIR / "corrected_raw.json").read_text())
    swaps = [swap(h) for h in raw["fresh_swap_houses"]]
    means = {k: paired([r["spearman"][k] for r in swaps]) for k in run.ALL_SERIES}
    result = dict(
        rotations=list(map(rotation, raw["houses"])),
        macro=paired_curves(raw["houses"]),
        fixed=paired_curves(fixed["houses"]),
        swaps=swaps,
        rho=means,
    )
    inputs.store(ROOT / "stress.json", result)


if __name__ == "__main__":
    main()
