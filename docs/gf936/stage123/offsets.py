"""Окна с большим смещением для просмотра в галерее."""

import csv
import json
import sys


def offsets(case):
    windows = [o for o in case["plan"]["openings"] if o["opening_id"] not in case["doors"]]
    for top in windows:
        below = [
            (abs(center(bottom) - center(top)), bottom["opening_id"])
            for bottom in windows
            if top["wall_id"] == bottom["wall_id"]
            and bottom["sill_m"] + bottom["height_m"] <= top["sill_m"]
        ]
        if below:
            delta, lower = min(below)
            yield top["wall_id"], top["opening_id"], lower, round(delta, 6)


def center(o):
    return o["offset_m"] + o["width_m"] / 2


if __name__ == "__main__":
    data = json.load(sys.stdin)
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["slot", "wall", "upper", "lower", "offset_m"])
    for i in range(1, 101):
        for row in offsets(data[str(i)]):
            writer.writerow([i, *row])
