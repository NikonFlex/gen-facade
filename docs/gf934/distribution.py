"""Среднее расстояние между эмпирическими квантилями по отдельным признакам."""

from collections import defaultdict
from itertools import pairwise
from statistics import mean, median

from archive import write_csv
from axes import walls
from train import cases

from lume import data
from lume.data.study import calibrate


def stats(items):
    values = defaultdict(list)
    for x in items:
        perimeter = 0
        area = 0
        for key, level, length, pitch, _ in walls(x.plan):
            perimeter += length if not level else 0
            area += length * pitch
            row = sorted(
                (o for o in x.windows if o.wall_id == key and int(o.sill_m / pitch) == level),
                key=lambda o: o.offset_m,
            )
            values["blank_row"].append(int(not row))
            values["gap_m"].extend(b.offset_m - a.offset_m - a.width_m for a, b in pairwise(row))
        values["perimeter_m"].append(perimeter)
        values["count"].append(len(x.windows))
        values["window_wall_ratio"].append(sum(o.width_m * o.height_m for o in x.windows) / area)
        values["floors"].append(x.spec.full_storeys)
        for o in x.windows:
            values["width_m"].append(o.width_m)
            values["height_m"].append(o.height_m)
            values["aspect"].append(o.width_m / o.height_m)
    return {k: sorted(v) for k, v in values.items()}


def distance(a, b):
    return mean(abs(a[i * len(a) // 1000] - b[i * len(b) // 1000]) for i in range(1000))


def main():
    train = cases()
    gen = calibrate(x.record(data.Split.TRAIN) for x in train)
    base = stats(train)
    old = stats([gen.generate(1000 + i) for i in range(len(train))])
    new = stats(gen.balanced(2000))
    write_csv(
        "distribution.csv",
        [
            dict(
                feature=k,
                real_mean=mean(v),
                old_mean=mean(old[k]),
                new_mean=mean(new[k]),
                real_median=median(v),
                old_median=median(old[k]),
                new_median=median(new[k]),
                old_distance=distance(v, old[k]),
                new_distance=distance(v, new[k]),
            )
            for k, v in base.items()
        ],
    )


if __name__ == "__main__":
    main()
