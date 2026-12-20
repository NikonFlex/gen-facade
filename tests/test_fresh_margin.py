import numpy
import pytest

from tools.hybrid.fresh.margin import decisions, summarize


def test_decision_is_blind():
    x = numpy.ones((2, 4, 3, 3), dtype=int)
    # Первая сторона и остальные требуют противоположных решений.
    x[..., 1] = [[1, 0, 0], *([[0, 1, 1]] * 3)]
    assert list(decisions(x, 0, 1)) == [(1.0, 1.0, 0.0)]
    x[:, 1:, 0, 1] = 1
    assert list(decisions(x, 0, 1)) == [(1.0, 1.0, 1.0)]
    x[:, 0, 1, 1] = 1
    assert list(decisions(x, 0, 1)) == [(0.0, 1.0, 1.0), None]


def test_balanced_control():
    r = summarize([[(1.0, 0.0, 1.0), None], [(0.1, 1.0, 0.0)]], 0.5)
    assert r["changed"] == 0.25 and r["eligible"] == 0.75
    assert r["gain"] == 0.25 and r["loss"] == 0
    assert r["delta"] == 0.25
    assert r["random_delta"] == pytest.approx(-1 / 12)
    assert r["within_plan"] == 0.25
