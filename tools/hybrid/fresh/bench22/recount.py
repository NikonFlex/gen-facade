"""Recompute winners with exact rational arithmetic from independently parsed journals."""

import json
from fractions import Fraction
from math import isclose
from pathlib import Path


def require(condition):
    if not condition:
        raise ValueError("Inconsistent benchmark journal or summary")


base = Path.cwd()
rows = [
    json.loads(row)
    for part in sorted(base.glob("part[012].jsonl"))
    for row in part.read_text().splitlines()
]
require(len(rows) == 20000)
totals = json.loads((base / "summary.json").read_text())
for mode, title in enumerate(("free", "fixed")):
    summary = totals[title]
    picks = {name: [0] * 5 for name in ("first", "coverage", "joint")}
    sums = {name: [0.0, 0.0, 0.0] for name in picks}
    accepted = 0
    overlap = 0
    for i, row in enumerate(rows[mode::2]):
        require(row["i"] == i and row["fixed"] == mode and len(row["batch"]) == 5)
        scores = {}
        for j, entry in enumerate(row["batch"]):
            if entry.get("error") is not None:
                continue
            accepted += 1
            overlap += entry["overlaps"]
            vals = tuple(
                Fraction(entry[key]).limit_denominator(100)
                for key in ("coverage", "vertical", "regular")
            )
            scores[j] = vals
        if not scores:
            continue
        by_coverage = max(scores, key=lambda x: scores[x][0])
        by_sum = max(scores, key=lambda x: sum(scores[x]))
        for name, winner in zip(picks, [min(scores), by_coverage, by_sum], strict=True):
            picks[name][winner] += 1
            for k, val in enumerate(scores[winner]):
                sums[name][k] += float(val)
    require(accepted == summary["all"]["n"])
    require(overlap == summary["all"]["overlaps"])
    for name in picks:
        require(picks[name] == summary[name]["pick"])
        for val, k in zip(sums[name], ("coverage", "vertical", "regular"), strict=True):
            require(isclose(val, summary[name][k], abs_tol=1e-8))
    print(title, accepted, overlap, picks["joint"], "ok")
