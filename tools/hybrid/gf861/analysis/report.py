"""Paired house-level estimates. Never treat the four texts as independent houses."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy

ROOT = Path("outputs/gf861")
METHODS = ("b0", "random", "once", "agent")
BRIEFS = ("light", "private", "modern", "classic")
K = 9


def indices(n):
    if n < 1:
        raise ValueError("Empty panel")
    return numpy.random.default_rng(861).integers(0, n, (10_000, n))


def interval(x, draws):
    low, high = numpy.quantile(x[draws].mean(axis=1), [0.025, 0.975])
    return [float(x.mean()), float(low), float(high)]


def recommended(task):
    return task["trials"][task["portfolio"][0] - 1] if task["portfolio"] else None


def measures(task):
    recommendation = recommended(task)
    trials = task["trials"]
    sizes = len(task["portfolio"])
    return {
        "valid": sum(t["result"]["ok"] for t in trials) / len(trials),
        "brief": recommendation["score"] if recommendation else 0,
        "pair": int(sizes >= 2),
        "triple": int(sizes >= 3),
        "first": min((t["slot"] for t in trials if t["full"]), default=K + 1),
        "pareto": min(task["front"], default=K + 1),
        "full": int(any(t["full"] for t in trials)),
        "any": int(sizes > 0),
    }


def switches(tasks, change):
    light, private, modern, classic = (recommended(tasks[b]) for b in BRIEFS)
    physical = bool(
        change["physical"]
        and light
        and private
        and light["light"] - private["light"] >= 10
        and light["privacy"] - private["privacy"] >= 10
    )
    style = bool(change["style"] and modern and classic and modern["full"] and classic["full"])
    pairs = [len(tasks[b]["portfolio"]) >= 2 for b in BRIEFS]
    a, b = physical and all(pairs[:2]), style and all(pairs[2:])
    return {
        "physical": physical,
        "style": style,
        "jointLight": a,
        "jointStyle": b,
        "joint": a or b,
        "both": a and b,
    }


def validate_task(task, counts):
    trials = task["trials"]
    n = len(trials)
    if not 7 <= n <= K or (n < K and task["method"] != METHODS[0]):
        raise ValueError("Invalid budget")
    if [t["slot"] for t in trials] != list(range(1, n + 1)):
        raise ValueError("Missing or repeated slot")
    for t in trials:
        r = t["result"]
        if not 0 <= r["calls"] <= 2:
            raise ValueError("Hidden engine calls")
        counts.update(
            slots=1,
            valid=int(r["ok"]),
            eligible=int(t["eligible"]),
            calls=r["calls"],
            physicalCalls=0 if t.get("replay", False) else r["calls"],
        )
    counts.update(
        tasks=1,
        pair=int(len(task["portfolio"]) >= 2),
        triple=int(len(task["portfolio"]) >= 3),
        full=int(any(t["full"] for t in trials)),
        any=int(bool(task["portfolio"])),
    )


def by_house(doc, changes, counts):
    result = {}
    if len(doc["tasks"]) != len(METHODS) * len(BRIEFS):
        raise ValueError("Missing task")
    for method in METHODS:
        tasks = {t["brief"]: t for t in doc["tasks"] if t["method"] == method}
        if tasks.keys() != set(BRIEFS):
            raise ValueError("Missing brief")
        for task in tasks.values():
            validate_task(task, counts[method])
        values = [measures(t) for t in tasks.values()]
        avg = {k: sum(row[k] for row in values) / len(values) for k in values[0]}
        result[method] = dict(avg, **switches(tasks, changes[method]))
    return result


def estimate(rows):
    draws = indices(len(rows))
    by_method = {}
    for method in METHODS:
        by_method[method] = {
            k: numpy.array([r[method][k] for r in rows], dtype=float) for k in rows[0][method]
        }
    for method in METHODS[:-1]:
        by_method[f"agent-{method}"] = {
            k: x - by_method[method][k] for k, x in by_method["agent"].items()
        }
    return {m: {k: interval(x, draws) for k, x in v.items()} for m, v in by_method.items()}


def traces(doc, house, briefs):
    for task in doc["tasks"]:
        if task["method"] != METHODS[-1]:
            continue
        for t in task["trials"]:
            if not t["full"]:
                continue
            step = int(t["slot"] > 3)
            yield {
                "split": "test_only",
                "house": house["id"],
                "brief": briefs[task["brief"]],
                "plan": house["plan"],
                "context": house["project"],
                "doors": house["doors"],
                "history": task["history"][:step],
                "prompt": task["choices"][step]["prompt"],
                "program": t["program"],
                "svg_sha256": t["result"]["hash"],
            }


def main():
    panel = json.loads((ROOT / "panel.json").read_bytes())
    briefs = {b["id"]: b["text"] for b in panel["briefs"]}
    changes = json.loads((ROOT / "changes.json").read_bytes())
    rows, hashes, counts = {}, {}, {k: Counter() for k in METHODS}
    with (ROOT / "valid-test.jsonl").open("w") as log:
        for h in panel["houses"]:
            key = h["id"]
            raw = (ROOT / "raw" / (key + ".json")).read_bytes()
            hashes[key] = hashlib.sha256(raw).hexdigest()
            doc = json.loads(raw)
            if doc["id"] != key or key in rows:
                raise ValueError("Wrong house")
            rows[key] = by_house(doc, changes[key], counts)
            for line in traces(doc, h, briefs):
                print(json.dumps(line, ensure_ascii=False), file=log)
    summary = {
        "counts": counts,
        "estimates": estimate(list(rows.values())),
        "houses": rows,
        "sha256": hashes,
    }
    (ROOT / "summary.json").write_text(json.dumps(summary, allow_nan=False, indent=2) + "\n")
    print(json.dumps(counts))


if __name__ == "__main__":
    main()
