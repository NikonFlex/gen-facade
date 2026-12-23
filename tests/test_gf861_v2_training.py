"""Tests for gf#861 v0.2 strict distill training set selection (4 houses)."""

import json
from pathlib import Path

import pytest

from tools.hybrid.gf861 import freeze
from tools.hybrid.gf861.v2.training import select


def rect_pts(width: float, depth: float) -> list[list[float]]:
    return [[0.0, 0.0], [width, 0.0], [width, depth], [0.0, depth]]


def make_candidate(house_id: str, seed: int, pts: list[list[float]], outline: str = "bar") -> dict:
    return {
        "id": house_id,
        "outline": outline,
        "style": 1,
        "seed": seed,
        "project": {"input": {"points": pts}},
        "plan": {"pts": pts},
        "doors": [[], [], [], []],
    }


def write_jsonl(path: Path, header: dict, rows: list[dict]) -> None:
    lines = [json.dumps(header)] + [json.dumps(r) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_strict_check_rejects_near_and_coarse_and_accepts_far():
    strict_idx = freeze.Index()
    ref_pts = rect_pts(10.0, 8.0)
    strict_idx.add(ref_pts, "v2/q01")

    # Near (very close aspect ratio) -> rejected
    near_pts = rect_pts(10.2, 8.0)
    reason_near = select.strict_rejection(near_pts, strict_idx)
    assert reason_near is not None
    assert "near" in reason_near or "coarse" in reason_near or "plan/shape" in reason_near

    # Very different aspect ratio -> should not trigger near or duplicate
    far_pts = rect_pts(20.0, 5.0)
    prox = strict_idx.proximity(far_pts)
    assert prox["near"] is False
    if not prox["coarse"]:
        assert select.strict_rejection(far_pts, strict_idx) is None


def test_select_training_filters_history_strict_tests_and_between_selected(tmp_path: Path):
    history_idx = freeze.Index()
    strict_idx = freeze.Index()

    hist_pts = rect_pts(10.0, 8.0)
    history_idx.add(hist_pts, "archive/h01")

    test_pts = rect_pts(12.0, 7.0)
    strict_idx.add(test_pts, "v2/q01")
    history_idx.add(test_pts, "v2/q01")

    # Two clearly separated aspect ratios so neither near nor coarse collides
    far_a = rect_pts(20.0, 5.0)
    far_b = [[0.0, 0.0], [10.0, 0.0], [10.0, 6.0], [4.0, 6.0], [4.0, 11.0], [0.0, 11.0]]
    proposals = tmp_path / "proposals.jsonl"
    write_jsonl(
        proposals,
        {"briefs": [{"id": "light", "text": "test"}]},
        [
            make_candidate("u01", 2861000, hist_pts),  # duplicate history
            make_candidate("u01", 2861001, rect_pts(12.1, 7.0)),  # near/coarse vs test
            make_candidate("u01", 2861002, far_a),  # accepted
            make_candidate("u02", 2861801, far_a, outline="bar"),  # collides with taken u01
            make_candidate("u02", 2861802, far_b, outline="wing"),  # accepted
        ],
    )

    panel, details = select.select_training(
        proposals,
        history_idx=history_idx,
        strict_idx=strict_idx,
        expected_ids=["u01", "u02"],
    )
    assert [h["id"] for h in panel["houses"]] == ["u01", "u02"]
    assert panel["houses"][0]["seed"] == 2861002
    assert panel["houses"][1]["seed"] == 2861802
    assert len(details["rejected"]) == 3
    assert details["audit"]["u01"]["strict_vs_tests"]["near"] is False
    assert details["audit"]["u01"]["strict_vs_tests"]["coarse"] is False


def test_select_training_raises_when_missing_expected_id(tmp_path: Path):
    history_idx = freeze.Index()
    strict_idx = freeze.Index()
    proposals = tmp_path / "proposals.jsonl"
    write_jsonl(proposals, {"briefs": []}, [make_candidate("u01", 2861000, rect_pts(14.0, 7.0))])
    with pytest.raises(ValueError, match="Missing"):
        select.select_training(
            proposals,
            history_idx=history_idx,
            strict_idx=strict_idx,
            expected_ids=["u01", "u02"],
        )
