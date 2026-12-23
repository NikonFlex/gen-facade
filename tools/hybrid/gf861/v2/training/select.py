"""Select 4 strictly independent training houses (u01..u04) for gf#861 v0.2 distillation.

Filters plan/shape against all archive history (same as v0.2 freeze.py) and
additionally rejects near (<= 0.05) and coarse matches against v0.2 test
(q01..q12), v0.1 test (p01..p24), and already selected training houses.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tools.hybrid.gf861 import freeze
from tools.hybrid.gf861.v2.freeze import ROOT, V1_PANEL, add_exam_and_v1, add_houses

DISTILL_ROOT = Path("outputs/gf861-v2/distill")
EXPECTED_IDS = ["u01", "u02", "u03", "u04"]


def _safe_proximity(index: freeze.Index, points: list[list[float]]) -> dict | None:
    if len(index.rings.get(len(points), [])) == 0:
        return None
    return index.proximity(points)


def strict_rejection(points: list[list[float]], index: freeze.Index) -> str | None:
    if index.duplicate(points):
        return "plan/shape"
    prox = _safe_proximity(index, points)
    if prox is None:
        return None
    if prox["near"]:
        return f"near({prox['nearest']}:{prox['distance']:.4f})"
    if prox["coarse"]:
        return f"coarse({prox['nearest']})"
    return None


def select_training(
    proposals_path: Path,
    *,
    history_idx: freeze.Index,
    strict_idx: freeze.Index,
    expected_ids: list[str] | None = None,
) -> tuple[dict, dict]:
    wanted = list(expected_ids if expected_ids is not None else EXPECTED_IDS)
    wanted_set = set(wanted)
    taken = freeze.Index()
    rejected: list[dict] = []
    rows: dict[str, dict] = {}
    audit: dict[str, dict] = {}

    with proposals_path.open(encoding="utf-8") as stream:
        header = json.loads(next(stream))
        for line in stream:
            house = json.loads(line)
            key = house["id"]
            if key not in wanted_set or key in rows:
                continue
            if "reason" in house:
                rejected.append(house)
                continue
            points = house["plan"]["pts"]
            if history_idx.duplicate(points):
                rejected.append({"id": key, "seed": house["seed"], "reason": "history:plan/shape"})
                continue
            bad_strict = strict_rejection(points, strict_idx)
            if bad_strict is not None:
                rejected.append({"id": key, "seed": house["seed"], "reason": f"test:{bad_strict}"})
                continue
            bad_taken = strict_rejection(points, taken)
            if bad_taken is not None:
                rejected.append({"id": key, "seed": house["seed"], "reason": f"taken:{bad_taken}"})
                continue

            hist_prox = _safe_proximity(history_idx, points)
            test_prox = _safe_proximity(strict_idx, points)
            rows[key] = house
            audit[key] = {
                **freeze.keys(points),
                "history_proximity": hist_prox,
                "strict_vs_tests": test_prox,
            }
            taken.add(points, key)

    missing = [hid for hid in wanted if hid not in rows]
    if missing:
        raise ValueError(f"Missing strictly valid training houses: {missing}")

    ordered_houses = [rows[hid] for hid in wanted]
    return dict(header, houses=ordered_houses), {"audit": audit, "rejected": rejected}


def build_indices() -> tuple[freeze.Index, freeze.Index, dict]:
    history_idx, manifest = freeze.archive_index()
    manifest["panels"] = freeze.historical_panels(history_idx)
    manifest["v2_extra"] = add_exam_and_v1(history_idx)

    test_v2 = json.loads((ROOT / "panel.json").read_bytes())["houses"]
    manifest["excluded_test_v2"] = add_houses(history_idx, test_v2, "gf861-v2-test")

    v1_houses = json.loads(V1_PANEL.read_bytes())["houses"]
    strict_idx = freeze.Index()
    add_houses(strict_idx, test_v2, "v2")
    add_houses(strict_idx, v1_houses, "v1")
    manifest["strict_test_counts"] = {"v2": len(test_v2), "v1": len(v1_houses)}
    return history_idx, strict_idx, manifest


def main(argv: list[str]) -> int:
    proposals_path = Path(argv[0]) if argv else DISTILL_ROOT / "proposals.jsonl"
    out_dir = proposals_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    history_idx, strict_idx, manifest = build_indices()
    panel, details = select_training(
        proposals_path,
        history_idx=history_idx,
        strict_idx=strict_idx,
        expected_ids=EXPECTED_IDS,
    )
    print("distill", manifest, "rejected=", len(details["rejected"]))
    freeze.save(out_dir / "panel.json", panel)
    freeze.save(out_dir / "contours.json", dict(manifest, **details))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
