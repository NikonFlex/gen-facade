import numpy
import pytest

from tools.hybrid.gf861.analysis import report


def test_paired_resampling_constant_difference():
    x = numpy.arange(24, dtype=float)
    delta = report.interval(x + 2 - x, report.indices(24))
    assert delta == [2.0, 2.0, 2.0]
    with pytest.raises(ValueError):
        report.indices(0)


def test_no_success_is_charged_and_not_recommended():
    task = dict(
        portfolio=[],
        front=[],
        trials=[dict(slot=1, score=1, full=False, result=dict(ok=True, calls=1))],
    )
    values = report.measures(task)
    assert values["first"] == values["pareto"] == 10
    assert values["valid"] == 1
    assert values["brief"] == values["pair"] == values["full"] == 0


def test_both_switches_require_two_portfolios():
    row = dict(portfolio=[1], trials=[dict(slot=1, light=150, privacy=4, full=True)])
    changed = dict(portfolio=[1, 2], trials=[dict(slot=1, light=250, privacy=44, full=True)])
    tasks = {"private": row, "light": changed, "modern": changed, "classic": row}
    assert not report.switches(tasks, {"physical": True, "style": True})["joint"]
    row["portfolio"].append(2)
    assert report.switches(tasks, {"physical": True, "style": True})["both"]
