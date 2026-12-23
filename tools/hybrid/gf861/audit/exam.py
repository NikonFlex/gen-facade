"""Additional overlap audit. Never modifies the frozen selection or the engine."""

import hashlib
import json
from pathlib import Path

from tools.hybrid.gf861 import freeze


def plans(folder):
    files = sorted(folder.glob("input/work/houses/*/plan.json"))
    if len(files) != 48:
        raise ValueError(f"Exam: expected 48 plans, found {len(files)}")
    return {f.parent.name: json.loads(f.read_bytes())["pts"] for f in files}


def compare(exam, houses):
    index = freeze.Index()
    for name, points in exam.items():
        index.add(points, name)
    for h in houses:
        if index.duplicate(h["plan"]["pts"]):
            raise ValueError(f"Exam plan or shape collision for {h['id']}")
    return {
        "exam": len(exam),
        "panel": len(houses),
        "collisions": 0,
        "sha256": hashlib.sha256(json.dumps(exam, sort_keys=True).encode()).hexdigest(),
    }


if __name__ == "__main__":
    sample = plans(Path("/root/dev/gf-exam/outputs"))
    panel = json.loads((freeze.ROOT / "panel.json").read_bytes())
    print(json.dumps(compare(sample, panel["houses"])))
