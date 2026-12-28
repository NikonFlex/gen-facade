"""Пилот по габаритам TRAIN. Используются только обмеры до обучения."""

import csv
import json
import sys
from pathlib import Path

import numpy as np


def train(root):
    for r in csv.DictReader(open("docs/gf934/results/eave-audit.csv")):
        if r["split"] != "train" or r["used"] != "1":
            continue
        data = json.loads((root / (r["id"] + ".json")).read_text())
        if not (data["split"] == "train" and r["id"] == data["id"]):
            raise ValueError("TRAIN split or identifier mismatch")
        points = data["plan"]["outline"]
        yield len(points) == 4, sorted(np.ptp(points, axis=0))


def pick(pool, real):
    # Сначала малые планы, чтобы не отнять у них редкие компактные примеры.
    for rect, target in sorted(real, key=lambda r: sum(r[1])):
        feasible = [k for k in pool if pool[k][0] == rect]
        best = min(
            feasible,
            key=lambda k: (sum((a - b) ** 2 for a, b in zip(target, pool[k][1], strict=True)), k),
        )
        _, size, row = pool.pop(best)
        yield row, size, target


def main(root, results):
    slots = {
        r["slot"]: r["template"] for r in csv.DictReader(open("docs/gf936/visual-results.csv"))
    }
    source = list(csv.DictReader(open(results)))[100:]
    if not (len(source) == 2300 and len(slots) == 100):
        raise ValueError("Unexpected candidate population")
    pool = {}
    for row in source:
        if row["result"] == "ok":
            size = [float(row["short"]), float(row["long"])]
            pool.setdefault(row["sha256"], (slots[row["slot"]] == "rectangle", size, row))
    real = list(train(root))
    if not (len(real) == 59 and sum(r[0] for r in real) == 48):
        raise ValueError("Unexpected training population")
    output = csv.writer(sys.stdout, lineterminator="\n")
    output.writerow(
        ["slot", "seed", "shape", "short", "long", "target_short", "target_long", "sha256"]
    )
    for row, size, target in pick(pool, real):
        output.writerow(
            [
                row["slot"],
                row["seed"],
                slots[row["slot"]],
                *size,
                *np.round(target, 4),
                row["sha256"],
            ]
        )


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
