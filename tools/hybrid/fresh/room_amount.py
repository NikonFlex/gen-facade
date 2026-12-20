"""D21. Что меняет разрешение глухих участков и пар при фиксированных центрах."""

import json
import math
from itertools import product

from tools.hybrid.fresh.generate import runs, violations
from tools.hybrid.fresh.measure import best_pool
from tools.hybrid.fresh.room_choice import CLEAR, OUT, axes, even, export, inputs, limits, sections


def choices(row, parts, width, maximum=2):
    if row["windows"]:
        raise ValueError("Оси уже открыты")
    options = []
    rules = {k: [] for k in ("one", "step3.0", "step4.2")}
    for lo, hi in runs(row):
        for left, right in parts:
            a, b = max(lo, left), min(hi, right)
            if b - a < width - 1e-9:
                continue
            pool = [[]]
            for n in range(1, maximum + 1):
                group = [dict(offset=x, width=width, sill=0.9, height=1.2) for x in even(a, b, n)]
                if n == 2 and (b - a) / 2 < width + 0.3 - 1e-9:
                    break
                if any(violations(row, w) for w in group):
                    break
                pool.append(group)
            options.append(pool)
            rules["one"].extend(pool[min(1, len(pool) - 1)])
            for step in (3.0, 4.2):
                count = math.floor((b - a) / step + 0.5 + 1e-10)
                rules[f"step{step}"].extend(pool[min(count, len(pool) - 1)])
    return [[w for group in pick for w in group] for pick in product(*options)], rules


def mobile(row, parts, width, group, margin):
    """Точное попадание. Интервалы осей не пересекаются, достаточно двух крайних."""
    single = pairs = 0
    for _, _, slots in limits(row, parts, width):
        for _, (a, b) in slots:
            xs = [
                w["offset"] for w in group if a + margin - 1e-9 <= w["offset"] <= b - margin + 1e-9
            ]
            if xs:
                single += 1
                pairs += 1 + (max(xs) - min(xs) >= width + 0.3 - 1e-9)
    return single, pairs


def exact(path, width):
    rows = json.loads((path / "blind.json").read_text())
    zones = [sections(path.name.split("-")[0], r) for r in rows]
    truth = json.loads((path / "truth.json").read_text())
    for margin in (0.0, 0.15):
        counts = []
        for r, z in zip(rows, zones, strict=True):
            group = [w for w in truth if (w["side"], w["level"]) == (r["side"], r["level"])]
            counts.append(mobile(r, z, width, group, margin))
        yield dict(
            project=path.name,
            width=width,
            margin=margin,
            total=len(truth),
            single=sum(a for a, b in counts),
            pair=sum(b for a, b in counts),
        )


def comparison(path, width):
    rows = json.loads((path / "blind.json").read_text())
    variants = []
    for row in rows:
        parts = sections(path.name.split("-")[0], row)
        all_pairs, rules = choices(row, parts, width)
        singles, _ = choices(row, parts, width, 1)
        variants.append(
            dict({k: [v] for k, v in rules.items()}, oracle01=singles, oracle012=all_pairs)
        )
    truth = json.loads((path / "truth.json").read_text())
    groups = [
        [w for w in truth if (w["side"], w["level"]) == (r["side"], r["level"])] for r in rows
    ]
    for tol in (150, 300):
        scores = {}
        for key in variants[0]:
            data = [
                [(len(b), axes(b, g, tol / 1000)) for b in v[key]]
                for v, g in zip(variants, groups, strict=True)
            ]
            result = best_pool(data, len(truth))
            result.pop("path")
            result["max_hits"] = sum(max(h for _, h in row) for row in data)
            scores[key] = result["f1"]
            yield dict(
                project=path.name, width=width, tol=tol, method=key, total=len(truth), **result
            )
        if not scores["one"] <= scores["oracle01"] <= scores["oracle012"] == max(scores.values()):
            raise ValueError("Нарушена вложенность")


if __name__ == "__main__":
    export(
        [
            s
            for p in inputs()
            if p.name.split("-")[0] in ("kit", *CLEAR)
            for w in (0.9, 1.2, 1.8)
            for s in comparison(p, w)
        ],
        OUT / "room-amount.tsv",
    )
    export(
        [
            s
            for p in inputs()
            if p.name.split("-")[0] in ("kit", *CLEAR)
            for w in (0.9, 1.2, 1.8)
            for s in exact(p, w)
        ],
        OUT / "room-mobile.tsv",
    )
