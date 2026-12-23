"""Freeze gf#861 v0.2 test panel (12 houses) and independent train set (2 houses).

Reuses archive/deduplication helpers from tools.hybrid.gf861.freeze and adds
Exam 48 (corrected path) plus gf#861 v0.1 24 houses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tools.hybrid.gf861 import freeze

ROOT = Path("outputs/gf861-v2")
TRAIN_ROOT = ROOT / "train"
EXAM_DIR = Path("/root/dev/gf-exam/outputs/input/work/houses")
V1_PANEL = Path("outputs/gf861/panel.json")
TEST_COUNT = 12
TRAIN_COUNT = 2


def add_houses(index: freeze.Index, houses: list[dict], source_prefix: str) -> int:
    added = 0
    for house in houses:
        points = house["plan"]["pts"]
        if not index.duplicate(points):
            index.add(points, f"{source_prefix}/{house['id']}")
        added += 1
    return added


def add_exam_and_v1(index: freeze.Index) -> dict[str, int]:
    exam_paths = sorted(EXAM_DIR.glob("*/plan.json"))
    if len(exam_paths) != 48:
        raise ValueError(f"Expected 48 Exam plans at {EXAM_DIR}, found {len(exam_paths)}")
    for path in exam_paths:
        points = json.loads(path.read_bytes())["pts"]
        if not index.duplicate(points):
            index.add(points, str(path))

    v1_panel = json.loads(V1_PANEL.read_bytes())
    v1_houses = v1_panel["houses"]
    if len(v1_houses) != 24:
        raise ValueError(f"Expected 24 gf861 v1 houses at {V1_PANEL}, found {len(v1_houses)}")
    add_houses(index, v1_houses, "gf861-v1")
    return {"exam48": len(exam_paths), "gf861_v1": len(v1_houses)}


def freeze_subset(
    path: Path,
    index: freeze.Index,
    expected_count: int,
) -> tuple[dict, dict]:
    taken = freeze.Index()
    rejected: list[dict] = []
    rows: dict[str, dict] = {}
    audit: dict[str, dict] = {}
    with path.open(encoding="utf-8") as stream:
        header = json.loads(next(stream))
        for line in stream:
            house = json.loads(line)
            key = house["id"]
            if key in rows:
                continue
            if "reason" in house:
                rejected.append(house)
                continue
            points = house["plan"]["pts"]
            if index.duplicate(points) or taken.duplicate(points):
                rejected.append({"id": key, "seed": house["seed"], "reason": "plan/shape"})
                continue
            rows[key] = house
            audit[key] = {**freeze.keys(points), **index.proximity(points)}
            taken.add(points, key)
    if len(rows) != expected_count:
        raise ValueError(
            f"Unexpected frozen house count: got {len(rows)}, expected {expected_count}"
        )
    return dict(header, houses=list(rows.values())), {"audit": audit, "rejected": rejected}


def main(argv: list[str]) -> int:
    is_train = "--train" in argv
    archive, manifest = freeze.archive_index()
    manifest["panels"] = freeze.historical_panels(archive)
    manifest["v2_extra"] = add_exam_and_v1(archive)

    if is_train:
        test_panel = json.loads((ROOT / "panel.json").read_bytes())
        manifest["excluded_test_v2"] = add_houses(archive, test_panel["houses"], "gf861-v2-test")
        TRAIN_ROOT.mkdir(parents=True, exist_ok=True)
        panel, details = freeze_subset(
            TRAIN_ROOT / "proposals.jsonl", archive, expected_count=TRAIN_COUNT
        )
        print("train", manifest, len(details["rejected"]))
        freeze.save(TRAIN_ROOT / "panel.json", panel)
        freeze.save(TRAIN_ROOT / "contours.json", dict(manifest, **details))
    else:
        ROOT.mkdir(parents=True, exist_ok=True)
        panel, details = freeze_subset(ROOT / "proposals.jsonl", archive, expected_count=TEST_COUNT)
        print("test", manifest, len(details["rejected"]))
        freeze.save(ROOT / "panel.json", panel)
        freeze.save(ROOT / "contours.json", dict(manifest, **details))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
