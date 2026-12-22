"""Verify paired summaries, rollback display and tamper checks."""

import pytest

from tools.hybrid.gf6 import report


def test_paired_difference_by_house():
    stats = report.paired([8, 10, 4], [4, 10, 5])
    assert stats["diff"] == pytest.approx(1)
    assert [stats[k] for k in ("wins", "ties", "losses")] == [1, 1, 1]
    assert stats["interval"][0] < 0 < stats["interval"][1]


def test_rejected_frame_does_not_show_failed_trial_as_kept():
    best = dict(living=321, privateRays=4)
    bad = dict(action=4, score=2, ok=False, reason="corner", accepted=False)
    menu = [dict(label=str(i), room="1-4") for i in range(10)]
    frame = report.frame(bad, best, menu)
    assert frame["project"] is None
    assert frame["lux"] == 321 and frame["rays"] == 4 and frame["score"] == 2
    assert "corner" in frame["feedback"]


def test_cannot_invent_a_stronger_winner():
    from tools.hybrid.gf6 import pilot

    initial = dict(ok=True, result=dict(living=250, privateRays=3))
    run = pilot.Run(initial)
    for i in range(3):
        run.observe(i, dict(ok=False, reason="corner"))
    run.history[2]["score"] = 1
    with pytest.raises(ValueError):
        report.audit(initial, run.history, "net", [0, 1, 2])
