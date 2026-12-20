"""D18–19. Разделяем вклад числа окон и положения перегородок."""

import json
import random
from pathlib import Path
from statistics import mean

from tools.hybrid.fresh.aperture_scores import export
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import interval, layout, runs, violations
from tools.hybrid.fresh.measure import evaluate, f1, matches
from tools.hybrid.fresh.rooms import DIMS, PATH, spans

OUT = Path("docs/hybrid")
# Лист 03, мм в направлении развёртки снаружи, только сплошные перегородки.
CLEAR = {
    "lev2": dict(S=[3470, 3150, 10220], E=[7020], N=[7300, 3120, 3120, 3210], W=[3910, 3020]),
    "lev3": dict(E=[3600, 6130], N=[5820], W=[4040, 2000, 3600], S=[2865, 2865]),
}


def partition(project, side, length):
    start, pieces = 90, []
    for size in CLEAR[project][side]:
        pieces.append((start / 1000, (start + size) / 1000))
        start += size + 90
    if start != round(length * 1000):
        raise ValueError("Цепь перегородок не замкнулась")
    return pieces


def sections(project, row):
    if project == "kit":
        rooms = json.loads((PATH / "spaces.json").read_text())
        return [(a, b) for a, b, _ in spans(row, rooms, DIMS, 0.35)]
    return partition(project, row["side"], row["length"])


def even(a, b, n):
    return [a + (b - a) * (i + 0.5) / n for i in range(n)]


def limits(row, parts, width):
    # При верхе 2,10 м оба края блока должны пройти под скатом.
    edge, peak = row["edge"], row["peak"]
    if peak < 2.1:
        return
    inset = 0 if edge >= 2.1 else row["length"] * 0.5 * (2.1 - edge) / (peak - edge)
    for lo, hi in runs(row):
        group = []
        for left, right in parts:
            a, b = max(lo, left), min(hi, right)
            x, y = a + width / 2, b - width / 2
            start = max(x, inset + width / 2)
            stop = min(y, row["length"] - inset - width / 2)
            if start - 1e-9 <= (x + y) / 2 <= stop + 1e-9:
                group.append(((x + y) / 2, (start, stop)))
        yield lo, hi, group


def nearest(boxes, bounds):
    return [
        dict(w, offset=max(a, min(b, w["offset"]))) for w, (a, b) in zip(boxes, bounds, strict=True)
    ]


def ceiling(bounds, targets, tol=0.15):
    tol += 1e-9
    return matches(
        [
            [j for j, t in enumerate(targets) if a - tol <= t["offset"] <= b + tol]
            for a, b in bounds
        ],
        len(targets),
    )


def boxes_for(row, parts, width):
    return [
        dict(offset=x, width=width, sill=0.9, height=1.2)
        for _, _, group in limits(row, parts, width)
        for x, _ in group
    ]


def proposals(row, parts, width):
    if row["windows"]:
        raise ValueError("Оси уже открыты")
    result = {k: [] for k in ("room", "count", "half", "equal")}
    for step in (3.0, 4.2):
        result[f"grid{step}"] = [
            w for w in layout(runs(row), step, width) if not violations(row, w)
        ]
    n = len(parts)
    uniform = [(row["length"] * i / n, row["length"] * (i + 1) / n) for i in range(n)]
    result["equal"] = boxes_for(row, uniform, width)
    result["room"] = boxes_for(row, parts, width)
    bounds = []
    for lo, hi, group in limits(row, parts, width):
        for (_, span), x in zip(group, even(lo, hi, len(group)), strict=True):
            result["count"].append(dict(offset=x, width=width, sill=0.9, height=1.2))
            bounds.append(span)
    result["nearest"] = nearest(result["count"], bounds)
    for key, base in [("half", "count"), ("safehalf", "nearest")]:
        result[key] = [
            dict(w, offset=(w["offset"] + v["offset"]) / 2)
            for w, v in zip(result["room"], result[base], strict=True)
        ]
    for boxes in result.values():
        edges = sorted(map(interval, boxes))
        if any(violations(row, w) for w in boxes) or any(
            x[1] > y[0] + 1e-8 for x, y in zip(edges, edges[1:], strict=False)
        ):
            raise ValueError("Нарушена геометрия контроля")
    return result


def axes(boxes, targets, tol):
    return matches(
        [
            [j for j, t in enumerate(targets) if abs(b["offset"] - t["offset"]) <= tol + 1e-9]
            for b in boxes
        ],
        len(targets),
    )


def split_zone(parts, at):
    if at is None:
        return parts
    return [(x, y) for a, b in parts for x, y in ((a, min(b, at)), (max(a, at), b)) if x < y]


def diagnostics(path, width, dashed=False):
    project = path.name.split("-")[0]
    rows = json.loads((path / "blind.json").read_text())
    zones = [sections(project, r) for r in rows]
    if dashed:
        cuts = {"lev2": {"S": 10.4, "E": 3.2}, "lev3": {"E": 5.825, "N": 3.0}}
        zones = [
            split_zone(z, cuts[project].get(r["side"])) for r, z in zip(rows, zones, strict=True)
        ]
    bounds = [
        [v for _, _, group in limits(r, z, width) for _, v in group]
        for r, z in zip(rows, zones, strict=True)
    ]
    options = [proposals(r, s, width) for r, s in zip(rows, zones, strict=True)]
    truth = json.loads((path / "truth.json").read_text())
    groups = [
        [w for w in truth if (w["side"], w["level"]) == (r["side"], r["level"])] for r in rows
    ]
    if sum(map(len, groups)) != len(truth):
        raise ValueError("Пропущенные цели")
    available = sum(ceiling(b, g) for b, g in zip(bounds, groups, strict=True))
    by_wall = sum(min(len(b), len(g)) for b, g in zip(bounds, groups, strict=True))
    for key in options[0]:
        pairs = [(o[key], g) for o, g in zip(options, groups, strict=True)]
        n, total = sum(len(b) for b, _ in pairs), len(truth)
        outside = sum(
            not any(a <= x + 1e-8 and b >= y - 1e-8 for a, b in s)
            for o, s in zip(options, zones, strict=True)
            for x, y in map(interval, o[key])
        )
        record = dict(project=path.name, width=width, method=key, n=n, total=total, outside=outside)
        record["zones"] = "dashed" if dashed else "solid"
        record["room_wall_bound"] = by_wall
        record["room_axis_bound"] = available
        record["room_exact_bound"] = sum(
            ceiling(b, g, 0) for b, g in zip(bounds, groups, strict=True)
        )
        for tol in (150, 300):
            tp = sum(axes(b, g, tol / 1000) for b, g in pairs)
            record[f"hits{tol}"] = tp
            record[f"f{tol}"] = f1(n, tp, total)
        for metric in ("x50", "x75", "mask50", "mask75"):
            record[metric] = f1(n, sum(evaluate(b, g, metric)[1] for b, g in pairs), total)
        yield record


def twins(size, filtered=True):
    rng = random.Random(78319)  # noqa: S311
    for _ in range(size):
        while True:
            lengths = [rng.randrange(2400, 4801, 100) for _ in range(rng.randint(2, 5))]
            if lengths == lengths[::-1]:
                continue
            grid = even(0, sum(lengths), len(lengths))
            if not filtered or all(
                abs(x - sum(lengths[:i]) - w / 2) <= (w - 1200) / 2
                for i, (x, w) in enumerate(zip(grid, lengths, strict=True))
            ):
                break
        for seq in (lengths, lengths[::-1]):
            room = [sum(seq[:i]) + w / 2 for i, w in enumerate(seq)]
            half = [(a + b) / 2 for a, b in zip(room, grid, strict=True)]
            yield dict(
                room=room, count=grid, half=half, reverse=[sum(seq) - x for x in reversed(room)]
            )


def stress(size):
    for method in ("room", "count", "half", "reverse", "nearest"):
        cases = []
        for c in twins(size, False):
            a = 0.0
            errors = []
            for i, x in enumerate(c["room"]):
                b = 2 * x - a
                raw = c["count" if method == "nearest" else method][i]
                safe = max(a + 600, min(raw, b - 600))
                axis = safe if method == "nearest" else raw
                errors.append((abs(axis - safe) > 1e-8, abs(axis - x), abs(axis - c["count"][i])))
                a = b
            cases.append(errors)
        yield dict(
            method=method,
            walls=len(cases),
            bad_walls=sum(any(e[0] for e in w) for w in cases),
            bad_axes=sum(e[0] for w in cases for e in w),
            axes=sum(map(len, cases)),
            room_mm=mean(mean(e[1] for e in w) for w in cases),
            grid_mm=mean(mean(e[2] for e in w) for w in cases),
        )


def synthetic(size):
    cases = list(twins(size))
    for author in ("room", "count", "half"):
        for method in cases[0]:
            errors = [
                [abs(a - b) for a, b in zip(c[author], c[method], strict=True)] for c in cases
            ]
            record = dict(
                author=author,
                method=method,
                walls=len(errors),
                mae_mm=mean(map(mean, errors)),
                worst_mm=max(map(max, errors)),
            )
            for tol in (150, 300):
                record[f"rate{tol}"] = mean(mean(d <= tol for d in e) for e in errors)
            yield record


if __name__ == "__main__":
    export(
        [
            s
            for p in inputs()
            if p.name.split("-")[0] in ("kit", *CLEAR)
            for w in (0.9, 1.2, 1.8)
            for d in ([False] if p.name.startswith("kit") else [False, True])
            for s in diagnostics(p, w, d)
        ],
        OUT / "room-choice.tsv",
    )
    export(list(synthetic(512)), OUT / "room-twins.tsv")
    export(list(stress(512)), OUT / "room-stress.tsv")
