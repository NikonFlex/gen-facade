"""Sensitivity of the existing GF11.1 choices to street sampling density."""

from dataclasses import replace
from itertools import combinations

from . import diagnostic, report


def resample(original, new):
    if set(original) != set(new) or any(x not in range(202) for x in new.values()):
        raise ValueError("Invalid bedroom sample")
    return max(new.values(), default=0)


def admissible(s, n):
    return s.rays * 21 <= 5 * n and report.passes(s, "no_privacy")


def advantage(a, b, n):
    return a.living - b.living >= 10 or a.other - b.other >= 10 or (b.rays - a.rays) * 21 >= n


def evaluate(rows, n):
    valid = [s for s in rows if admissible(s, n)]
    trades = [(a, b) for a, b in combinations(report.frontier(valid), 2)
              if report.different(a, b) and advantage(a, b, n) and advantage(b, a, n)]
    return dict(
        measured=len(rows), valid=len(valid), any=bool(valid), pair=report.has_pair(valid),
        trade=bool(trades), light_privacy=any(
            abs(a.rays - b.rays) * 21 >= n and diagnostic.light_privacy(a, b) for a, b in trades
        ),
    )


def count(rows):
    return {key: sum(row[key] for row in rows) for key in rows[0]}


def house(doc):
    dense = report.read("visibility/" + doc["id"])
    slots = report.entries(doc, "design")
    if dense["id"] != doc["id"] or set(dense["rays"]) != {str(s.index) for s in slots}:
        raise ValueError("Wrong house or slots")
    updated = []
    for s in slots:
        original = doc["options"][s.index]["result"]["rays"]
        rays = resample(original, dense["rays"][str(s.index)])
        updated.append(replace(s, rays=rays))
    first, second = evaluate(slots, 21), evaluate(updated, 201)
    changes = [(admissible(a, 21), admissible(b, 201))
               for a, b in zip(slots, updated, strict=True)]
    return dict(
        original=first, dense=second,
        common={k: first[k] and second[k] for k in ("pair", "trade", "light_privacy")},
        changes={"gained": changes.count((False, True)), "lost": changes.count((True, False))},
    )


def summarize(rows):
    return {group: count([row[group] for row in rows]) for group in rows[0]}


if __name__ == "__main__":
    data, pooled = {}, []
    for split in report.SPLITS[2:]:
        rows = [house(doc) for doc in report.load(split)]
        data[split] = summarize(rows)
        expected = report.read("results")[split]["design"]
        for key in ("measured", "valid", "any", "pair", "trade"):
            if data[split]["original"][key] != expected[key]:
                raise ValueError("Failed to reproduce original counts")
        pooled.extend(rows)
    data["pooled"] = summarize(pooled)
    report.store("sampling", data)
    print(data)
