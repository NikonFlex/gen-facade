"""Geometry-only filter for ArchStudio-v0.3-mini."""

import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from tools.hybrid.gf861 import freeze

ROOT = Path("outputs/gf861-v3")
SOURCE = Path("outputs/gf861-v2/distill/proposals.jsonl")
QUOTAS = {"u01": 16, "u02": 49, "u03": 31, "u04": 48}


def controls():
    index = freeze.Index()
    for path in [Path("outputs/gf861/panel.json"), ROOT / "panel.json"]:
        for h in json.loads(path.read_bytes())["houses"]:
            index.add(h["plan"]["pts"], h["id"])
    if sum(map(len, index.sources.values())) != 36:
        raise ValueError("Missing controls")
    return index


def isolated(points, index):
    info = index.proximity(points)
    return not (info["near"] or info["coarse"] or index.duplicate(points))


def choose():
    index, taken = controls(), freeze.Index()
    counts, records = Counter(), []
    for line in SOURCE.read_bytes().splitlines()[1:]:
        h = json.loads(line)
        if "reason" in h or counts[h["id"]] >= QUOTAS[h["id"]]:
            continue
        pts = h["plan"]["pts"]
        if not isolated(pts, index) or taken.duplicate(pts):
            continue
        counts[h["id"]] += 1
        tag = f"m{len(records) + 1:03}"
        taken.add(pts, tag)
        info = dict(
            source=h["id"], seed=h["seed"], proximity=index.proximity(pts), **freeze.keys(pts)
        )
        records.append((dict(h, id=tag), info))
    if counts != QUOTAS:
        raise ValueError(counts)
    random.seed(86103)
    random.shuffle(records)
    return records


def main():
    records = choose()
    audit = {h["id"]: info for h, info in records}
    digest = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
    freeze.save(ROOT / "contours.json", dict(audit=audit, source=digest))
    freeze.save(ROOT / "training.json", dict(houses=[h for h, _ in records]))
    print(len(audit), min(r["proximity"]["distance"] for r in audit.values()))


if __name__ == "__main__":
    main()
