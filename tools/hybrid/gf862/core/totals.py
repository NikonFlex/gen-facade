"""Plan-level estimates using all eight slots. Frozen main tests and descriptive cuts."""

import json
import math
from itertools import combinations

import numpy

from . import inputs, net, repair, study, verifier

RNG = 862
FIELDS = (
    "geo structure valid brief full head axis corner axisPairs "
    "more3 shaped incompatible beyond wide offGrid"
).split()


def paired(a, b):
    d = numpy.array(a, dtype=float) - numpy.array(b, dtype=float)
    boot = numpy.random.default_rng(RNG).integers(0, len(a), size=(10000, len(a)))
    left, right = numpy.quantile(d[boot].mean(1), [0.025, 0.975])
    w, lost = int(sum(d > 0)), int(sum(d < 0))
    n = w + lost
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(w, lost) + 1)) / 2**n)
    return dict(mean=float(d.mean()), lo=left, hi=right, wins=w, losses=lost, ties=len(a) - n, p=p)


def diversity(samples, field):
    options = [s["walls"] for s in samples if s["metrics"][field]]
    edges = {
        (i, j)
        for i, j in combinations(range(len(options)), 2)
        if verifier.different(options[i], options[j])
    }
    for size in range(len(options), 0, -1):
        for group in combinations(range(len(options)), size):
            if all(pair in edges for pair in combinations(group, 2)):
                return size
    return 0


def measures(r):
    s = r["samples"]
    m = [t["metrics"] for t in s]
    v = {k: sum(t[k] for t in m) / 8 for k in FIELDS}
    size = diversity(s, "full")
    if len(r["portfolio"]) != min(3, size):
        raise ValueError("diversity inconsistency")
    v.update(
        first=float(m[0]["full"]),
        firstValid=float(m[0]["valid"]),
        any=float(size >= 1),
        pair=float(size >= 2),
        triple=float(size >= 3),
        types=size,
        validTypes=diversity(s, "valid"),
    )
    for key in ("beyond", "wide", "shaped", "more3", "incompatible"):
        v[f"full_{key}"] = sum(t["full"] and t[key] for t in m) / 8
    return v


def summarize(rows):
    return {k: sum(r[k] for r in rows) / len(rows) for k in rows[0]}


def diff(a, b, fields):
    return {k: paired([r[k] for r in a], [r[k] for r in b]) for k in fields}


def read(name, n=48):
    return [json.loads((study.RAW / name / f"{i:03}.json").read_text()) for i in range(n)]


def responses(name, records):
    cuts = {}
    if name == study.MULTI:
        for field in ("height", "distance"):
            cuts[field] = dict(
                rows=sum(t["stress"][field]["rows"] > 0 for t in records),
                changed=sum(sum(t["stress"][field]["changed"]) for t in records),
            )
    return cuts


def generate():
    data = {}
    for name in (*net.METHODS, "adapt", "before", study.REST):
        rec = read(name, 96 if name == "adapt" else 48)
        rows = [measures(r) for r in rec]
        data[name] = dict(
            rows=rows,
            means=summarize(rows),
            stress=responses(name, rec),
            seconds=sum(r["seconds"] for r in rec),
        )
    effects = {}
    for key in (*net.METHODS[1:], study.REST):
        a, b = (study.REST, "before") if key == study.REST else (study.MULTI, key)
        effects[f"{a}-{b}"] = diff(data[a]["rows"], data[b]["rows"], data[a]["means"])
    return dict(data=data, effects=effects)


def repair_rows(records, method):
    rows = []
    for r in records:
        a = r["arms"].get(method)
        edits = a["edits"] if a else []
        ids = a["portfolio"] if a else r["portfolio"]
        n = sum(s["metrics"]["full"] for s in r["parents"])
        entry = dict(
            full=(a["full"] if a else n) / 8,
            pair=int(len(ids) >= 2),
            triple=int(len(ids) == 3),
            attempts=len(r["ids"]),
            duplicates=sum(e["duplicate"] for e in edits),
            recovered=(a["full"] - n if a else 0),
            raw=sum(e["child"]["metrics"]["full"] for e in edits),
        )
        for key in ("changedWalls", "otherWalls", "changedAxes", "otherAxes"):
            entry[key] = sum(e[key] for e in edits)
        entry["budget"] = sum(len(e["mask"]) for e in edits)
        rows.append(entry)
    return rows


def intervention(branch):
    data = {}
    records = read(branch)
    for k in ("none", *repair.STRATEGIES):
        rows = repair_rows(records, k)
        data[k] = dict(
            rows=rows,
            means=summarize(rows),
            counts={key: sum(x[key] for x in rows) for key in rows[0]},
        )
    effects = {
        k: diff(data[repair.CAUSE]["rows"], v["rows"], ["full", "pair", "triple"])
        for k, v in data.items()
        if k != repair.CAUSE
    }
    return dict(data=data, effects=effects)


if __name__ == "__main__":
    report = generate()
    for branch in ("natural", "injected"):
        report[branch] = intervention(branch)
    report["raw"] = {str(p): inputs.digest(p) for p in sorted(study.RAW.glob("*/*.json"))}
    inputs.store(inputs.ROOT / "summary.json", report)
