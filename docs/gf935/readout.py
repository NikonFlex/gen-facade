"""Диагностика единственного прохождения владельца. Отдельно от выборки."""

import csv
import json
import sys
from pathlib import Path
from statistics import mean, median

from measure import HERE, TARGET

DECISION = {"a": 1, "b": -1, "tie": 0, "skip": None}


def complete(r):
    return r.get("pick") in DECISION and all(r.get(k) in ("yes", "no") for k in "ab")


def check(row, key, all_rows):
    if key["kind"] == "same":
        return row["pick"] == "tie" and row["a"] == row["b"]
    source = all_rows[key["source"]]
    if not complete(source) or "skip" in (row["pick"], source["pick"]):
        return None
    return (
        DECISION[row["pick"]] == -DECISION[source["pick"]]
        and row["a"] == source["b"]
        and row["b"] == source["a"]
    )


def readout(key, file):
    answers = file["answers"]
    if (
        file["version"] != key["version"]
        or file["role"] != "owner"
        or len(answers) != len(key["key"])
    ):
        raise ValueError("Чужая форма")
    times, controls, choices = [], [], {}
    for r, item in zip(answers, key["key"], strict=True):
        if not complete(r):
            continue
        times.append(r["ms"] / 1000)
        if item["kind"] != "main":
            controls.append(check(r, item, answers))
            continue
        value = DECISION[r["pick"]]
        choices[item["house"]] = value if value is None or item["left"] == TARGET else -value
    print("Только пилот. Экранов", len(times), "контроль", controls)
    if times:
        print(
            "Медиана, с",
            median(times),
            "сумма всех экранов, с",
            sum(r["ms"] for r in answers) / 1000,
        )
        print(
            "Основных при 780 с и 3 проверках", max(0, min(15, int(780 / max(mean(times), 1)) - 3))
        )
    compare(choices)


def compare(choices):
    with (HERE / "forecast.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    print(
        "Основных",
        len(choices),
        "равны",
        list(choices.values()).count(0),
        "пропуск",
        list(choices.values()).count(None),
    )
    for k in list(rows[0])[1:]:
        matches = [
            int(r[k]) == choices[r["house"]] for r in rows if choices.get(r["house"]) and int(r[k])
        ]
        print(k, "угадано", sum(matches), "из", len(matches))


if __name__ == "__main__":
    readout(*(json.loads(Path(p).read_text()) for p in sys.argv[1:]))
