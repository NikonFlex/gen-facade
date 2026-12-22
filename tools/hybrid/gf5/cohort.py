"""Freeze development and transfer cohorts before any new measurements, gf#782."""

import hashlib
import json
from collections import Counter
from pathlib import Path

from tools.hybrid.fresh.arch37 import split

ROOT = Path("/root/dev")
SERIES = {
    "test": [ROOT / "gf40/outputs/final431"],
    "dev": [ROOT / "gf40/outputs/confirm"],
    "train": [
        ROOT / "gen-facade-30/tmp/gf37/ready",
        ROOT / "gf40/outputs/hold",
        ROOT / "gf40/outputs/fresh",
    ],
}
OUT = Path("outputs")


def near(a, b):
    # The 5% canonical grid also implies <=5% in this metric.
    d = split._distance(a, b)
    return d is not None and d <= split._NEAR + 1e-12


def house(folder, part, number):
    name = f"h{number:02d}"
    path = folder / "source/houses" / name
    card = json.loads((path / "card.json").read_text())
    if card["id"] != name:
        raise ValueError(f"Unexpected house in {path}")
    sources = ["card", "plan", "project", "audit", "observed"]
    sha = hashlib.sha256()
    for file in sources:
        sha.update((path / f"{file}.json").read_bytes())
    points = json.loads((path / "plan.json").read_text())["pts"]
    item = dict(id=f"{folder.name}-{name}", dir=str(path), split=part)
    info = dict(sha256=sha.hexdigest(), cell=f"{card['outline']}.{card['floors']}")
    return item, info, [(round(x * 1e6), round(y * 1e6)) for x, y in points]


def select(rows, peers, quota):
    """Cover every shape and floor count, minimize the loss of learning examples."""
    cells = sorted({r[1]["cell"] for r in rows})
    keep, excluded = set(), {}
    for cell in cells:
        pool = {r[0]["id"]: r[2] for r in rows if r[1]["cell"] == cell}
        conflicts = {
            k: {p for p, shape in peers.items() if near(ring, shape)} for k, ring in pool.items()
        }
        for _ in range(min(quota, len(pool))):
            choice = min(pool, key=lambda k: (len(conflicts[k] - excluded.keys()), k))
            keep.add(choice)
            for key in conflicts[choice]:
                excluded.setdefault(key, choice)
            del pool[choice]
    return keep, excluded


def assemble(series):
    groups = {
        part: [house(folder, part, n) for folder in folders for n in range(1, 49)]
        for part, folders in series.items()
    }
    train = {r[0]["id"]: r[2] for r in groups["train"]}
    dev = {r[0]["id"]: r[2] for r in groups["dev"]}
    strict, blocked = select(groups["test"], train | dev, 2)
    eligible = [r for r in groups["dev"] if r[0]["id"] not in blocked]
    selected, more = select(eligible, {k: v for k, v in train.items() if k not in blocked}, 1)
    included, audit = [], {}
    for part, group in groups.items():
        for item, info, _ in group:
            key = item["id"]
            peer = (blocked | more).get(key)
            if part == "dev" and key not in selected and not peer:
                peer = "quota"
            audit[key] = dict(**info, split=part, excluded_by=peer, strict=key in strict)
            if peer is None:
                included.append(item)
    return included, audit


def main():
    items, audit = assemble(SERIES)
    for part in SERIES:
        rows = [r for r in items if r["split"] == part]
        print(part, len(rows), Counter(audit[r["id"]]["cell"] for r in rows))
    for name, value in [("index", items), ("cohort", audit)]:
        (OUT / f"{name}.json").write_text(json.dumps(value, indent=2) + "\n")


if __name__ == "__main__":
    main()
