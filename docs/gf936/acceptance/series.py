"""Приёмка публичной выдачи планов LUME. Запуск из корня с PYTHONPATH=."""

import csv
import hashlib
import math
import sys
from itertools import combinations

from lume import contracts, data, pipeline


def dimensions(points):
    sizes = [round(max(axis) - min(axis), 4) for axis in zip(*points, strict=True)]
    return sorted(sizes)


def overlaps(a, b):
    for start, span in [("offset_m", "width_m"), ("sill_m", "height_m")]:
        if max(a[start], b[start]) + 0.001 >= min(a[start] + a[span], b[start] + b[span]):
            return False
    return True


def issues(plan):
    result = set()
    length = {
        w["wall_id"]: math.dist(tuple(w["start"].values()), tuple(w["end"].values()))
        for w in plan["walls"]
    }
    openings = plan["openings"]
    if sum(o["is_main_entrance"] for o in openings) != 1:
        result.add("entry")
    for o in openings:
        if o["width_m"] <= 0 or o["height_m"] <= 0:
            result.add("size")
        if o["offset_m"] < -0.001 or o["offset_m"] + o["width_m"] > length[o["wall_id"]] + 0.001:
            result.add("bounds")
    for a, b in combinations(openings, 2):
        if a["wall_id"] == b["wall_id"] and overlaps(a, b):
            result.add("overlap")
    return sorted(result)


def check(slot, seed):
    plan = data.synthesize_house_plan(seed, contracts.make_rng(seed), slot.options)
    d = plan.model_dump(mode="json")
    points = [(w[k]["x"], w[k]["y"]) for w in d["walls"] for k in ("start", "end")]
    digest = hashlib.sha256(plan.model_dump_json().encode()).hexdigest()
    return [*dimensions(points), len(d["openings"]), digest, "|".join(issues(d)) or "ok"]


def main(count):
    slots = pipeline.hundred_gallery_slots()
    report = csv.writer(sys.stdout, lineterminator="\n")
    report.writerow(["slot", "seed", "short", "long", "openings", "sha256", "result"])
    for i in range(count):
        slot = slots[i % len(slots)]
        seed = slot.seed if i < len(slots) else 30000 + i - len(slots)
        try:
            values = check(slot, seed)
        except Exception as exc:
            values = ["", "", "", "", type(exc).__name__]
        report.writerow([slot.index, seed, *values])
        sys.stdout.flush()


if __name__ == "__main__":
    main(int(sys.argv[1]))
