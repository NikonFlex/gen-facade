"""Дистанция до DEV только после генерации. Результаты не участвуют в отборе."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from audit import BASE, sides
from series_check import published


def geometry(plan):
    lengths = []
    for wall in plan["walls"]:
        a, b = wall["start"], wall["end"]
        lengths.append(np.hypot(a["x"] - b["x"], a["y"] - b["y"]))
    return np.array(lengths)


def run(folder, root):
    reference = {}
    for row in csv.DictReader(open(BASE / "families.csv")):
        if row["excluded"] or row["split"] != "val":
            continue
        record = json.loads((root / (row["id"] + ".json")).read_text())
        if record["split"] != "val" or record["id"] != row["id"]:
            raise ValueError("VAL mismatch")
        reference[row["id"]] = sides(record["plan"])
    if len(reference) != 15:
        raise ValueError("Missing VAL")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["mode", "index", "seed", "nearest_val", "distance_m"])
    for mode, rows in published(folder):
        for index, line in enumerate(rows):
            entry = json.loads(line)
            d = geometry(entry["plan"])
            pairs = [
                (np.abs(v - d).max(axis=1).min(), k)
                for k, v in reference.items()
                if v.shape[1] == len(d)
            ]
            best, name = min(pairs, default=(None, ""))
            writer.writerow(
                [mode, index, entry["seed"], name, round(best, 5) if name else ""]
            )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
