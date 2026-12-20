import numpy
import pytest

from tools.hybrid.fresh.joint_rooms import balanced, features, plans, strategies


def test_each_side():
    x = plans(50, 1)
    assert x.shape == (50, 4, 2, 2)
    for i in range(4):
        numpy.testing.assert_allclose(x[:, i, 0, 0] + x[:, (i + 1) % 4, 1, 0], x[:, i, 0, 1])
    assert numpy.min(x[..., 0]) >= 2.1
    assert numpy.array_equal(features(x, "local")[..., 2], numpy.zeros((50, 4, 2)))


def test_balance():
    wall = numpy.array([0, 3, 1, 0, 2, 1, 3, 2])
    lengths = numpy.array([5, 2, 2, 5, 5, 2, 2, 5])
    kept = balanced(lengths, wall, numpy.repeat(numpy.arange(4), 2))
    assert set(wall[kept]) == set(range(4))
    assert kept.sum() == 6
    assert numpy.all(kept[lengths == 5])


def test_policies():
    x = plans(24, 2)
    choices = strategies(x, numpy.zeros((24, 4, 2)))
    assert choices["protected"].sum() == 96
    assert numpy.all(choices["long"] != choices["short"])
    with pytest.raises(ValueError):
        features(x, "truth")


def test_segments():
    from tools.hybrid.fresh.joint_scores import project, slots

    row = dict(side="E", length=10, windows=[], doors=[dict(offset=4, width=1)], edge=3, peak=3)
    seg = slots(row, 0, [(0, 10, "hall")])
    assert len(seg) == 2
    assert len(project([row], seg, [True, True], (4, 0, 1))) == 1
    with pytest.raises(ValueError):
        slots(dict(row, windows=[{}]), 0, [])


def test_hint_omission():
    from tools.hybrid.fresh.joint_scores import omit

    seg = [(0, 0, 1, "a"), (1, 1, 2, "b"), (0, 4, 6, "c")]
    assert omit(seg, 0, 1.8) == 0
    assert omit(seg, 2, 1.8) is None


def test_given_mode():
    from tools.hybrid.fresh.joint_transfer import given

    row = dict(side="E", length=8, edge=3, peak=3, doors=[], windows=[dict(offset=2, width=0.85)])
    assert given([row], (2, 0.5, 2))[0]["width"] == 0.85
    assert given([row], (2, 0.5, 3)) == []


def test_two_hints():
    from tools.hybrid.fresh.two_hints import trial

    side = numpy.array([0, 1, 2])
    y = numpy.array([[0.9, 2.1], [0.9, 2.1], [0.3, 2.5]])
    r = trial(side, y, 3)
    assert r["fixed"]["pairs"] == 6
    assert r["agree100"]["mae"] == pytest.approx(500 / 3)
    assert r["agree100"]["applied"] == pytest.approx(1 / 3)
    assert r["first"]["mae"] > r["agree100"]["mae"]
    assert trial(numpy.array([0, 1, 1]), y, 3) == {}


def test_side_weights():
    from tools.hybrid.fresh.two_hints import trial

    y = numpy.array([[0.9, 2.1], [0.9, 2.1], [0.3, 2.5]])
    side = numpy.array([0, 1, 2])
    r = trial(side, y, 3)
    p = trial(side[[0, 0, 1, 2]], y[[0, 0, 1, 2]], 3, by_side=True)
    assert r["first"]["mae"] == pytest.approx(p["first"]["mae"])
    assert r["agree100"]["applied"] == pytest.approx(p["agree100"]["applied"])
