"""Tests for gf#861 v0.2 panel freezing (Exam 48 + v0.1 24 + test 12 + train 2)."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf861.freeze import Index
from tools.hybrid.gf861.v2 import freeze


def rect_pts(width: float, depth: float) -> list[list[float]]:
    return [[0.0, 0.0], [width, 0.0], [width, depth], [0.0, depth]]


def make_candidate(house_id: str, seed: int, pts: list[list[float]]) -> dict:
    return {
        "id": house_id,
        "outline": "bar",
        "style": 1,
        "seed": seed,
        "project": {"input": {"points": pts}},
        "plan": {"pts": pts},
        "doors": [[], [], [], []],
    }


def write_jsonl(path: Path, header: dict, rows: list[dict]) -> None:
    lines = [json.dumps(header)] + [json.dumps(r) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_add_exam_and_v1_indexes_48_exam_and_24_v1():
    idx = Index()
    counts = freeze.add_exam_and_v1(idx)
    assert counts["exam48"] == 48
    assert counts["gf861_v1"] == 24

    v1_panel = json.loads(Path("outputs/gf861/panel.json").read_text(encoding="utf-8"))
    for house in v1_panel["houses"]:
        assert idx.duplicate(house["plan"]["pts"]), f"Missing v1 house {house['id']}"

    exam_first = next(Path("/root/dev/gf-exam/outputs/input/work/houses").glob("*/plan.json"))
    exam_pts = json.loads(exam_first.read_text(encoding="utf-8"))["pts"]
    assert idx.duplicate(exam_pts)


def test_freeze_subset_rejects_duplicates_and_bad_count(tmp_path: Path):
    base = Index()
    taken_pts = rect_pts(10.0, 8.0)
    base.add(taken_pts, "archive/taken")
    # Seed a distinct reference polygon for proximity check
    base.add(rect_pts(11.0, 7.0), "archive/ref")

    proposals = tmp_path / "proposals.jsonl"
    write_jsonl(
        proposals,
        {"briefs": [{"id": "light", "text": "test"}]},
        [
            {"id": "q01", "seed": 1861000, "reason": "bad geometry"},
            make_candidate("q01", 1861001, taken_pts),  # duplicate of archive
            make_candidate("q01", 1861002, rect_pts(12.0, 9.0)),  # accepted
            make_candidate("q01", 1861003, rect_pts(13.0, 9.0)),  # skipped (id already filled)
            make_candidate("q02", 1861100, rect_pts(12.0, 9.0)),  # duplicate within batch
            make_candidate("q02", 1861101, rect_pts(14.0, 7.5)),  # accepted
        ],
    )

    panel, details = freeze.freeze_subset(proposals, base, expected_count=2)
    assert [h["id"] for h in panel["houses"]] == ["q01", "q02"]
    assert panel["houses"][0]["seed"] == 1861002
    assert panel["houses"][1]["seed"] == 1861101
    assert len(details["rejected"]) == 3
    assert set(details["audit"]) == {"q01", "q02"}
    assert "distance" in details["audit"]["q01"]

    with pytest.raises(ValueError, match="count"):
        freeze.freeze_subset(proposals, base, expected_count=3)


def test_freeze_train_excludes_test_panel_houses(tmp_path: Path):
    base = Index()
    test_pts = rect_pts(15.0, 10.0)
    unique_pts = rect_pts(16.0, 11.0)
    base.add(rect_pts(9.0, 6.0), "archive/other")

    test_panel_houses = [make_candidate("q01", 1861000, test_pts)]
    freeze.add_houses(base, test_panel_houses, "test_v2")

    train_proposals = tmp_path / "train.jsonl"
    write_jsonl(
        train_proposals,
        {"briefs": [{"id": "light", "text": "test"}]},
        [
            make_candidate("u01", 2861000, test_pts),  # collides with test q01
            make_candidate("u01", 2861001, unique_pts),  # accepted
        ],
    )
    panel, details = freeze.freeze_subset(train_proposals, base, expected_count=1)
    assert panel["houses"][0]["seed"] == 2861001
    assert details["rejected"][0]["reason"] == "plan/shape"
