"""Регрессии по пилоту, без подбора порогов по TEST."""

import csv
import sys
from pathlib import Path


def check(path):
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    if [int(r["slot"]) for r in rows] != list(range(1, 101)):
        raise ValueError("Нужна полная сотня по порядку")
    with Path(__file__).with_name("before.csv").open() as stream:
        before = list(csv.DictReader(stream))

    def ratio(series, metric, denominator):
        return sum(int(r[metric]) for r in series) / sum(int(r[denominator]) for r in series)

    checks = {
        "нижний ряд": ratio(rows, "lower10", "lower") > ratio(before, "lower10", "lower"),
        "верхний ряд": ratio(rows, "upper10", "upper") > ratio(before, "upper10", "upper"),
        "№89": rows[88]["upper10"] == rows[88]["upper"]
        and float(rows[88]["entry_error_m"]) < 0.001,
        "№75": rows[74]["mixed"] == "0",
        "фронтоны": sum(int(r["same"]) for r in rows) > sum(int(r["same"]) for r in before),
        "система": all(r["system_colors"] == "1" for r in rows if r["pipes"]),
        "скат": any(int(r["slope"]) for r in rows),
        "водостоки": len({r["pipes"] for r in rows if r["pipes"]}) > 1,
        "дворы": {r["gate"] for r in rows} == {"0", "1"},
        "въезды": all(r["gate"] == "1" for r in rows if r["ramp"] == "1"),
        **{key: any(row[key] == "1" for row in rows) for key in ("mail", "bell", "sconce")},
    }
    for key in (
        "lower10",
        "upper10",
        "vertical",
        "same",
        "contrast",
        "mixed",
        "mail",
        "bell",
        "sconce",
        "ramp",
        "gate",
        "pad",
        "trapezoid",
        "triangle",
        "lower",
        "upper",
    ):
        print(key, sum(int(r[key]) for r in rows))
    print("drain colors", len({r["pipes"] for r in rows if r["pipes"]}))
    if failures := [key for key, ok in checks.items() if not ok]:
        raise SystemExit(", ".join(failures))


if __name__ == "__main__":
    check(Path(sys.argv[1]))
