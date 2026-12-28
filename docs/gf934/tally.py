"""Подсчёт анонимных форм, идентификаторы участников в отчёт не попадают."""

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from archive import OUT

MIN_VOTES = 5


def answers(folder, size, forms):
    seen = set()
    for path in sorted(folder.glob("*.json")):
        data = json.loads(path.read_bytes())
        person = data["participant"].upper()
        if not re.fullmatch("[A-Z0-9]{3,16}", person) or person in seen:
            raise ValueError(f"Повтор или ошибка кода в {path.name}")
        seen.add(person)
        choices = data["answers"]
        if len(choices) != size or set(choices) - {"a", "b", "tie", "skip"}:
            raise ValueError(f"Неполная форма {path.name}")
        if data["form"] not in forms or data["experience"] not in {
            "professional",
            "student",
            "other",
        }:
            raise ValueError(f"Чужая панель или неизвестный профиль {path.name}")
        yield data["form"], choices


def decode(row, answer, mirrored):
    if answer in {"skip", "tie"}:
        return answer
    side = {"a": "b", "b": "a"}[answer] if mirrored else answer
    return row[side]


def comparison(rows, votes, target):
    support, passed = [], []
    coverage = Counter()
    for row in rows:
        ratings = votes[row["pair"]]
        coverage[len(ratings)] += 1
        if len(ratings) < MIN_VOTES:
            continue
        value = mean(0.5 if x == "tie" else float(x == target) for x in ratings)
        support.append(value)
        if row.get("a_status") != row.get("b_status"):
            winner = row["a"] if row["a_status"] == "PASS" else row["b"]
            passed.append(value if target == winner else 1 - value)
    result = {"coverage_histogram": dict(coverage)}
    if len(rows) == len(support):
        result.update(
            support=mean(support),
            pass_contrasts=len(passed),
            support_pass=mean(passed) if passed else None,
        )
    return result


def gather(rows, folder, forms):
    votes, repeats, counts = defaultdict(list), [], Counter()
    for form, choices in answers(folder, len(rows), forms):
        decoded = {}
        for row, choice in zip(rows, choices, strict=True):
            result = decode(row, choice, form == forms[1])
            decoded[row["pair"]] = result
            if row["repeat"] != "0":
                first = decoded[row["repeat"]]
                if "skip" not in (result, first):
                    repeats.append(first == result)
            else:
                counts[choice] += 1
                if result != "skip":
                    votes[row["pair"]].append(result)
    return votes, repeats, counts


def report(folder, forms):
    if not folder.is_dir() or forms not in {"AB", "CD", "EF", "GH"}:
        raise ValueError("Нужны каталог ответов и AB, CD, EF или GH")
    key, target = {
        "AB": ("key", "gpt"),
        "CD": ("style", "full"),
        "EF": ("search", "rest"),
        "GH": ("adaptive", "mlp-mask"),
    }[forms]
    with (OUT / f"private-{key}.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    votes, repeats, counts = gather(rows, folder, forms)
    groups = defaultdict(list)
    for row in rows:
        if row["repeat"] == "0":
            rival = row["b"] if row["a"] == target else row["a"]
            groups[rival].append(row)
    summary = {k: comparison(group, votes, target) for k, group in groups.items()}
    result = dict(
        panel=forms,
        participants=counts.total() // sum(map(len, groups.values())),
        skips=counts["skip"],
        comparisons=summary,
    )
    if all("support" in s for s in summary.values()):
        decisive = counts["a"] + counts["b"]
        result.update(
            repeated=len(repeats),
            consistency=mean(repeats) if repeats else None,
            left=counts["a"] / decisive if decisive else None,
            ties=counts["tie"],
        )
    return result


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[2]), sys.argv[1]), indent=2))
