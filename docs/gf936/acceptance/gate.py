"""Проверка согласованности четырёх отчётов перед публикацией результатов."""

import csv
import json
import sys
from pathlib import Path

from lume import pipeline


def records(folder, name, key, expected):
    with (folder / f"{name}.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    indexed = {tuple(row[k] for k in key): row for row in rows}
    if len(rows) != expected or len(indexed) != expected:
        raise ValueError(f"{name}: неполный отчёт или дубли идентификаторов")
    return indexed


def verify(folder):
    both = ["slot", "seed"]
    plans = records(folder, "plans", both, 2400)
    sample = records(folder, "sample", both, 59)
    confirmed = records(folder, "confirmed", both, 59)
    meshes = records(folder, "meshes", ["slot"], 100)
    if any(row["result"] != "ok" for row in plans.values()):
        raise ValueError("Проверка планов не пройдена")
    if set(sample) != set(confirmed) or len({r["sha256"] for r in sample.values()}) != 59:
        raise ValueError("Нарушена уникальность или состав пилота")
    for key, row in sample.items():
        if plans[key]["sha256"] != row["sha256"] or confirmed[key]["same_plan"] != "True":
            raise ValueError(f"{key}: синтез изменил план")
    gallery = {(str(s.index), str(s.seed)) for s in pipeline.hundred_gallery_slots()}
    if len(gallery) != 100 or not gallery.issubset(plans) or gallery.intersection(sample):
        raise ValueError("Нарушен состав витрины или разделение выборок")
    for key in gallery:
        check_mesh(plans[key], meshes[(key[0],)])


def check_mesh(row, model):
    expected = sorted(float(row[k]) for k in ["short", "long"])
    actual = sorted(float(model[k]) for k in ["w", "d"])
    if expected != actual:
        raise ValueError(f"{row['slot']}: расхождение размеров стен и плана")
    required = {
        "wall",
        "roof",
        "door",
        "handle",
        "threshold",
        "step",
        "support",
        "drain",
        "gutter",
    }
    counts = json.loads(model["categories"])
    if not required.issubset(counts) or any(type(n) is not int or n <= 0 for n in counts.values()):
        raise ValueError(f"{row['slot']}: неполный набор деталей")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
