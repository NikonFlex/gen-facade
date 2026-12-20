"""Guard against counting reversed pairs twice and averaging hidden views."""

import pytest

from tools.hybrid.fresh.d36_angles import coverage


def test_a_direction_and_its_opposite_are_one_observation():
    angles = {
        (a, 0): dict(px8=0, px24=0, px48=0, width=100, height=100)
        for a in range(0, 360, 15)
    }
    for a in [0, 180, 90, 15]:
        angles[a, 0].update(px8=10, px24=10, px48=10)
    angles[45, 0].update(px8=1, px24=1)
    assert coverage(angles, 0, 1)["n"] == 24
    two = coverage(angles, 0, 2)
    assert (two["n"], two["zero24"], two["small"]) == (12, 8, 9)
    four = coverage(angles, 0, 4)
    assert (four["n"], four["zero24"], four["zero48"]) == (6, 3, 4)
    with pytest.raises(KeyError):
        coverage(angles, 30, 2)


def test_coarse_grid_never_uses_an_incomplete_second_pass():
    angles = {
        (a, 15): dict(px8=0, px24=0, px48=0, width=100, height=100)
        for a in range(0, 360, 30)
    }
    angles[15, 15] = dict(px8=500, px24=500, px48=500, width=100, height=100)
    stats = coverage(angles, 15, 4, 30)
    assert stats["n"] == stats["zero24"] == 3
