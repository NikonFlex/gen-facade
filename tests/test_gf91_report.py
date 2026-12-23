import pytest

from tools.hybrid.gf91 import orders, report

JOB = orders.JOBS[0]
OPTIONS = orders.catalogue(JOB)
ACTIONS = [OPTIONS[i] for i in [2, 4, 8, 12]]


def result(lux=100, outside=()):
    return dict(ok=True, lux=lux, finish=dict(plaster=100), a=90, outside=list(outside),
                windows=1, hash="mock", material="plaster", mainShare=.72, contrast=.4,
                privateRays=0, flags=[True] * 12)


def document():
    return dict(base=result(), walls=[4, 0], groups=[dict(alias=i) for i in range(20)])


def test_refusals_cost_attempts_and_joint_success_stops_immediately():
    denied = dict(ok=False, reason="bad spacing")
    choice = report.pick(document(), JOB, ACTIONS, [denied, result(105)])
    assert choice["s"] == 100
    assert len(choice["attempts"]) == 2
    assert "стена 5" in choice["attempts"][0]
    assert not choice["first"]
    with pytest.raises(ValueError):
        report.pick(document(), JOB, ACTIONS, [denied] * 3)
    with pytest.raises(ValueError):
        report.pick(document(), JOB, ACTIONS, [result(105), denied])


def test_upper_bounds_distinguish_local_only_and_consent_only():
    rows = [dict(ok=False, reason="bad geometry") for _ in OPTIONS]
    rows[2] = result(105)
    assert report.attainable(result(), JOB, rows) == (True, False, True)
    rows[2], rows[1] = rows[1], result(105, ["office"])
    assert report.attainable(result(), JOB, rows) == (True, True, False)
    assert report.attainable(result(), dict(JOB, locked=True), rows) == (False, False, False)


def test_partial_results_never_win_by_compensation_and_guards_are_rechecked():
    partial = dict(result(120), finish=dict(plaster=90))
    choice = report.pick(document(), JOB, ACTIONS, [partial] * 4)
    assert choice["s"] == 95 and not choice["first"]
    for bad in [dict(result(120), flags=[False] * 12), dict(result(120), privateRays=1)]:
        with pytest.raises(ValueError):
            report.pick(document(), JOB, ACTIONS, [bad])
