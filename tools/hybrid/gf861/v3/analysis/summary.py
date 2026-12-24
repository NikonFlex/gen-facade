"""Recompute all outcomes under the v0.2 scoring functions and paired sampling plan."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy

from tools.hybrid.gf861.analysis import report

ROOT = Path("outputs/gf861-v3")
BASE = Path("outputs/gf861-v2")
NEW = ("a", "b", "c", "full", "oracle")
METHODS = report.METHODS + NEW
CONTRASTS = [("full", m) for m in METHODS if m != "full"] + [
    ("b", "a"),
    ("c", "a"),
    ("oracle", "full"),
]
USES = {"living", "kitchen", "bedroom"}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def niche(zones, result):
    c = result["project"]["input"]
    groups = Counter(
        (o["room"], o["floor"], o["wall"]) for o in result["windows"] if zones[o["room"]] in USES
    )
    return c["roof"], c.get("gableForm"), tuple(sorted(groups.items()))


def diversity(house, tasks):
    zones = {z["id"]: z["use"] for z in house["plan"]["zones"]}
    return len(
        {
            niche(zones, t["result"])
            for task in tasks.values()
            for t in task["trials"]
            if t["result"]["ok"]
        }
    )


def estimate(rows):
    if len(rows) != 12:
        raise ValueError("Incomplete panel")
    draws = report.indices(len(rows))
    table = {
        m: {k: numpy.array([r[m][k] for r in rows], dtype=float) for k in rows[0][m]}
        for m in METHODS
    }
    for left, right in CONTRASTS:
        table[f"{left}-{right}"] = {k: x - table[right][k] for k, x in table[left].items()}
    return {
        m: {k: report.interval(x, draws) for k, x in fields.items()} for m, fields in table.items()
    }


def house_result(house, tasks, change, counter):
    if set(tasks) != set(report.BRIEFS):
        raise ValueError("Missing or repeated brief")
    for task in tasks.values():
        report.validate_task(task, counter)
    v = [report.measures(t) for t in tasks.values()]
    averages = {k: sum(r[k] for r in v) / 4 for k in v[0]}
    return dict(averages, **report.switches(tasks, change), diversity=diversity(house, tasks))


def verify_new(task):
    t = task["trials"]
    if task["first"] != [a["index"] for a in t if a["round"] == 1]:
        raise ValueError("Invalid origin")
    for x in t:
        if x["round"] > 1 and x["program"]:
            p = x["patch"]
            parent = t[p["base"] - 1]
            if parent["round"] >= x["round"] or not 1 <= len(p["changes"]) <= 4:
                raise ValueError("Invalid parent")
            if x["dsl"] != {**parent["dsl"], **p["changes"]}:
                raise ValueError("Non-local patch")


def cost(tasks):
    out = Counter()
    for task in tasks.values():
        verify_new(task)
        out.update(task["times"])
        for t in task["trials"]:
            out["studio"] += t["studioMs"]
            out["actualStudio"] += 0 if t["replay"] else t["studioMs"]
            out["syntax"] += int(t["program"] is None)
            out["replay"] += int(t["replay"])
    out["torch"] = sum(out[k] for k in ("intent", "policy", "rank", "patch"))
    out["total"] = out["torch"] + out["studio"]
    return out


def compute(houses):
    versions = ((BASE, report.METHODS), (ROOT, NEW))
    changes = {r: read(r / "changes.json") for r, _ in versions}
    old = read(BASE / "summary.json")
    rows, sha = {}, {}
    counts = {m: Counter() for m in METHODS}
    times = {m: Counter() for m in NEW}
    for h in houses:
        key = h["id"]
        rows[key] = {}
        for path, methods in versions:
            raw = path / "raw" / f"{key}.json"
            if path == BASE and digest(raw) != old["sha256"][key]:
                raise ValueError("Changed baseline")
            doc = read(raw)
            if doc["id"] != key or len(doc["tasks"]) != 4 * len(methods):
                raise ValueError("Invalid task count")
            for m in methods:
                tasks = {t["brief"]: t for t in doc["tasks"] if t["method"] == m}
                rows[key][m] = house_result(h, tasks, changes[path][key][m], counts[m])
                if m in NEW:
                    times[m].update(cost(tasks))
            sha[key] = digest(raw)
    return dict(
        houses=rows,
        sha256=sha,
        counts=counts,
        totals=times,
        estimates=estimate(list(rows.values())),
    )


def main():
    for name, value in read(ROOT / "freeze.json").items():
        if digest(Path(name)) != value:
            raise ValueError(f"Freeze mismatch: {name}")
    table = compute(read(ROOT / "panel.json")["houses"])
    (ROOT / "summary.json").write_text(json.dumps(table, indent=2, allow_nan=False))
    for m in METHODS:
        print(m, table["estimates"][m]["joint"], table["counts"][m])


if __name__ == "__main__":
    main()
