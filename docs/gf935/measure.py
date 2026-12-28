"""Два контраста VAL gf934 v2. Сравнение проекций в метрах."""

# ruff: noqa: S101
import csv
import json
import math
import statistics
import sys
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).parent
TARGET = "mlp-mask"
BASE = "knn-prior"
SEEDS = (934, 935, 936)


def walls(plan):
    h = plan["wings"][0]["eave_height_m"]
    for wall in plan["walls"]:
        w = math.hypot(*(wall["start"][k] - wall["end"][k] for k in "xy"))
        yield wall["wall_id"], w, h


def rects(plan):
    for o in plan["openings"]:
        x, y = o["offset_m"], o["sill_m"]
        yield o["wall_id"], x, y, x + o["width_m"], y + o["height_m"], o["is_main_entrance"]


def overlap(a, b):
    if a[0] != b[0]:
        return 0
    return math.prod(max(0, min(a[i + 2], b[i + 2]) - max(a[i], b[i])) for i in (1, 2))


def diff(a, b):
    assert list(walls(a)) == list(walls(b))
    x, y = list(rects(a)), list(rects(b))
    assert [r for r in x if r[-1]] == [r for r in y if r[-1]]
    for group in (x, y):
        assert all(overlap(i, j) < 1e-8 for i, j in combinations(group, 2))
    xor = sum(overlap(i, i) for i in x + y) - 2 * sum(overlap(i, j) for i in x for j in y)
    return round(100 * xor / sum(w * h for _, w, h in walls(a)), 6)


def trials(root, seed, base):
    folder = root / f"v2-{seed}"
    with (folder / "control.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    data = {(r["id"], r["axes"] + "-" + r["method"]): r for r in rows}
    keys = sorted({r["id"] for r in rows})
    assert len(keys) == 15 and len(rows) == len(data) == 75
    for k in keys:
        pair = [data[k, m] for m in (base, TARGET)]
        assert all(int(r["seed"]) == seed for r in pair)
        plans = [
            json.loads((folder / f"{k}-{m}.json").read_text()) if r["sheet"] == "1" else None
            for m, r in zip((base, TARGET), pair, strict=True)
        ]
        yield k, pair, plans


def attributes(r, plan):
    n = len(plan["openings"])
    assert int(r["predicted"]) == n - 1
    errors = n * (1 / float(r["rules"]) - 1)
    assert abs(errors - round(errors)) < 1e-7
    f1 = 2 * int(r["hits"]) / (n - 1 + int(r["reference"]))
    return dict(
        windows=n - 1,
        errors=round(errors),
        rules=float(r["rules"]),
        f1=f1,
        consistency=float(r["consistency"]),
    )


def records(root):
    for base in (BASE, "mlp-prior"):
        for seed in SEEDS:
            for k, pair, plans in trials(root, seed, base):
                item = dict(base=base, seed=seed, house=k, status="".join(r["sheet"] for r in pair))
                if all(plans):
                    a, b = [attributes(r, p) for r, p in zip(pair, plans, strict=True)]
                    item.update(xor=diff(*plans), **{f"d_{i}": round(b[i] - a[i], 8) for i in a})
                yield item


def report(rows):
    for base in (BASE, "mlp-prior"):
        ok = [r for r in rows if r["base"] == base and r["status"] == "11"]
        print(base, len(ok))
        for key in ("xor", "d_windows", "d_errors", "d_rules", "d_f1", "d_consistency"):
            x = [r[key] for r in ok]
            print(
                key,
                sum(i < 0 for i in x),
                x.count(0),
                sum(i > 0 for i in x),
                statistics.median(x),
                max(x),
            )
        print(
            "same errors, rules differ", sum(r["d_errors"] == 0 and r["d_rules"] != 0 for r in ok)
        )
        for key in ("d_rules", "d_f1"):
            signs = [
                {(r[key] > 0) - (r[key] < 0) for r in ok if r["house"] == k}
                for k in {r["house"] for r in ok}
            ]
            print(key, "flip", sum({-1, 1} <= s for s in signs))


if __name__ == "__main__":
    rows = list(records(Path(sys.argv[1])))
    with (HERE / "pairs.csv").open("w") as stream:
        writer = csv.DictWriter(stream, fieldnames=max(rows, key=len), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report(rows)
