"""Exploratory comparison with GF10.draw after the same head-height change."""

import json
from itertools import zip_longest

from . import report


def switch(valid, other=False):
    """Both priorities force different placements even in the event of exact ties."""
    if not valid:
        return False

    def light(s):
        return s.other if other else s.living

    def key(s):
        return light(s), -s.rays, s.living if other else s.other

    bright = max(map(key, valid))
    private = max(map(key, valid), key=lambda x: (x[1], x[0], x[2]))
    if bright[0] - private[0] < 10 or private[1] - bright[1] < 1:
        return False
    return all(report.different(a, b) for a in valid if key(a) == bright
               for b in valid if key(b) == private)


def checked(doc, group):
    totals = report.totals(doc, group)
    valid = [s for s in report.entries(doc, group) if report.passes(s)]
    totals["switch_living"] = switch(valid)
    totals["switch_other"] = switch(valid, other=True)
    totals["switch_either"] = totals["switch_living"] or totals["switch_other"]
    tests = {
        "covered": lambda r: r["covered"],
        "heads": lambda r: r["heads"] is not False,
        "glazing": lambda r: r["glazing"] is not False,
        "mirror": lambda r: r["quality"]["mirror"] is None or r["quality"]["mirror"] >= .50,
    }
    for name, test in tests.items():
        subset = [s for s in valid if test(doc["options"][s.index]["result"])]
        totals[name + "_pair"] = report.has_pair(subset)
        totals[name + "_trade"] = bool(report.trade_pairs(subset))
    return totals


def alternating(left, right):
    chosen = {}
    for pair in zip_longest(left, right):
        for option in pair:
            if option is None:
                continue
            key = json.dumps(option["fixed"], sort_keys=True)
            if chosen.setdefault(key, option)["result"] != option["result"]:
                raise ValueError("Inconsistent measurements of the same layout")
    return list(chosen.values())


def mixed(scene, options):
    doc = dict(scene=scene, options=options)
    slots = [report.slot(doc, i) for i, o in enumerate(options) if o["result"]["ok"]]
    result = report.stats(slots)
    result["offered"] = len(options)
    return result


def pair(doc, extra):
    if doc["id"] != extra["id"]:
        raise ValueError("Wrong house")
    if not len(extra["groups"]["control"]) <= extra["offered"] <= 12:
        raise ValueError("Invalid budget")
    normalized = dict(extra, scene=doc["scene"])
    options = alternating(
        [doc["options"][i] for i in doc["groups"]["design"]],
        [extra["options"][i] for i in extra["groups"]["control"]],
    )
    return dict(
        control=checked(normalized, "control"),
        base=report.totals(normalized, "base"),
        design=checked(doc, "design"),
        interleaved=mixed(doc["scene"], options[:12]),
        union=mixed(doc["scene"], options),
        proposed=extra["offered"], reused=extra["reused"],
    )


def combine(rows):
    results = dict(n=len(rows), delta=report.compare(rows))
    for group in ("design", "control", "base", "interleaved", "union"):
        results[group] = {key: sum(row[group][key] for row in rows) for key in rows[0][group]}
    for key in ("pair", "trade", "switch_either"):
        if key in rows[0]["control"]:
            results[key + "_both"] = sum(row["design"][key] and row["control"][key]
                                         for row in rows)
    for key in ("proposed", "reused"):
        results[key] = sum(row[key] for row in rows)
    return results


if __name__ == "__main__":
    data = {}
    pooled = []
    for split in report.SPLITS[2:]:
        rows = [pair(doc, report.read("control/" + doc["id"])) for doc in report.load(split)]
        data[split] = combine(rows)
        pooled.extend(rows)
    data["pooled"] = combine(pooled)
    report.store("comparison", data)
    for name, result in data.items():
        print(name, result["delta"], "GF10", result["control"], "base", result["base"]["any"])
