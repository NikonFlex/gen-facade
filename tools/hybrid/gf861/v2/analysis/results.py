"""Recompute paired statistics, patch outcomes, and successful text-only traces."""

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from tools.hybrid.gf861.analysis import report

ROOT = Path("outputs/gf861-v2")
TEST = "test_only"
TRAIN = "train"
AGENT = report.METHODS[-1]
ONCE = report.METHODS[-2]


def read(path):
    return json.loads(path.read_bytes())


def write(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, allow_nan=False, indent=2) + "\n")


def rank(t):
    return (t["eligible"], t["result"]["ok"], t["score"])


def traces(root, doc, briefs, split):
    key = doc["id"]
    if split not in (TEST, TRAIN) or not key.startswith("q" if split == TEST else "u"):
        raise ValueError(f"Forbidden split: {key}")
    for task in doc["tasks"]:
        method = task["method"]
        if method not in (ONCE, AGENT):
            continue
        b = task["brief"]
        for t in task["trials"]:
            if not t["full"]:
                continue
            r = t["round"]
            pred = read(root / "predictions" / f"{key}-{b}-{r}.json")
            previous = task["trials"][: 3 * (r - 1)]
            yield {
                "split": split,
                "house": key,
                "method": method,
                "slot": t["slot"],
                "round": r,
                "brief": briefs[b],
                "graph": doc["graph"],
                "history": [{"dsl": x["dsl"], "passport": x["passport"]} for x in previous],
                "prompt": pred["prompt"],
                "patch": t["patch"],
                "dsl": t["dsl"],
                "program": t["program"],
                "svg_sha256": t["result"]["hash"],
                "passport": t["passport"],
            }


def patch_stats(task, totals):
    trials = task["trials"]
    for end in (3, 6, 9):
        totals[f"fullBy{end}"] += int(any(t["full"] for t in trials[:end]))
        totals[f"eligibleBy{end}"] += int(any(t["eligible"] for t in trials[:end]))
    for t in trials[3:]:
        if not t["program"]:
            totals["invalidPatch"] += 1
            continue
        parent = trials[t["patch"]["base"] - 1]
        if parent["round"] >= t["round"]:
            raise ValueError("Invalid parent")
        direction = "equal"
        if rank(t) > rank(parent):
            direction = "better"
        if rank(t) < rank(parent):
            direction = "worse"
        totals[direction] += 1
        totals["noChange"] += int(t["dsl"] == parent["dsl"])
        totals["gainFull"] += int(t["full"] and not parent["full"])
        totals["loseFull"] += int(not t["full"] and parent["full"])
        totals["gainEligible"] += int(t["eligible"] and not parent["eligible"])
        totals["loseEligible"] += int(not t["eligible"] and parent["eligible"])


def diagnose(doc, stats):
    for task in doc["tasks"]:
        method = task["method"]
        if method == AGENT:
            patch_stats(task, stats["patches"])
        seen = set()
        for t in task["trials"]:
            r = t["result"]
            if not r["ok"]:
                stats["refused"][method][r["reason"]] += 1
            if t["program"]:
                key = json.dumps([t["program"], t.get("refinement")], sort_keys=True)
                stats["duplicates"][method] += int(key in seen)
                seen.add(key)
            for gate, passed in (t.get("gates") or {}).items():
                stats["gates"][method][gate] += int(not passed)
            if t.get("dsl"):
                stats["styles"][method][t["dsl"]["style"]] += 1
                stats["ops"][method].update(op["op"] for op in t["dsl"]["ops"])
            if t["eligible"]:
                stats["applied"][method].update(set(r["applied"]))


def requests(root):
    records = [read(f) for f in sorted((root / "predictions").glob("*.json"))]
    return {
        "requests": len(records),
        "seconds": sum(r["seconds"] for r in records),
        "usage": sum((Counter(r["usage"]) for r in records), Counter()),
    }


def render(root, split):
    panel = read(root / "panel.json")
    briefs = {b["id"]: b["text"] for b in panel["briefs"]}
    changes = read(root / "changes.json")
    rows, hashes, counts = {}, {}, {k: Counter() for k in report.METHODS}
    stats = {
        label: {m: Counter() for m in report.METHODS}
        for label in ("refused", "gates", "styles", "ops", "applied")
    }
    stats.update(patches=Counter(), duplicates=Counter(), **requests(root))
    with (root / f"valid-{split}.jsonl").open("w") as log:
        for house in panel["houses"]:
            key = house["id"]
            raw = (root / "raw" / (key + ".json")).read_bytes()
            hashes[key] = hashlib.sha256(raw).hexdigest()
            doc = json.loads(raw)
            if doc["id"] != key or key in rows:
                raise ValueError("Unexpected house")
            rows[key] = report.by_house(doc, changes[key], counts)
            diagnose(doc, stats)
            for line in traces(root, doc, briefs, split):
                print(json.dumps(line, ensure_ascii=False, allow_nan=False), file=log)
    summary = dict(
        counts=counts, estimates=report.estimate(list(rows.values())), houses=rows, sha256=hashes
    )
    write(root / "summary.json", summary)
    write(root / "diagnostic.json", stats)
    print(json.dumps(counts), stats["patches"])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        render(ROOT / "distill", TRAIN)
    else:
        render(ROOT, TEST)
