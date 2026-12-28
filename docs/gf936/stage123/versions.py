"""Два снимка разметки DEV, координаты каждого сверяются со своим карнизом."""

import csv
import json
import sys
from pathlib import Path

from audit import BASE, openings


def load(root, key, split):
    record = json.loads((root / (key + ".json")).read_bytes())
    if record["split"] != split or record["id"] != key:
        raise ValueError(key)
    return record


def run(original, replay):
    out = csv.writer(sys.stdout, lineterminator="\n")
    dims = ["x_m", "y_m", "w_m", "h_m"]
    out.writerow(["id", "split", "side", "item", "dimension", "archive_m", "dev_m"])
    for row in csv.DictReader(open(BASE / "families.csv")):
        if row["excluded"] or row["split"] not in {"train", "val"}:
            continue
        k, split = row["id"], row["split"]
        a, b = [load(p, k, split) for p in (original, replay)]
        if a["plan"] != b["plan"]:
            raise ValueError(k)
        for field in ("eaves_m", "plinth_m"):
            u, v = [r["sheet"]["spec"][field] for r in (a, b)]
            if abs(u - v) > 1e-6:
                out.writerow([k, split, "", "", field, round(u, 5), round(v, 5)])
        x, y = openings(a), openings(b)
        for side, item in sorted(x.keys() | y.keys()):
            left, right = x.get((side, item)), y.get((side, item))
            if left is None or right is None:
                out.writerow(
                    [
                        k,
                        split,
                        side,
                        item,
                        "absent_dev" if right is None else "absent_archive",
                        "",
                        "",
                    ]
                )
                continue
            for field in dims:
                u, v = left[field], right[field]
                if abs(u - v) > 1e-6:
                    out.writerow([k, split, side, item, field, round(u, 5), round(v, 5)])


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
