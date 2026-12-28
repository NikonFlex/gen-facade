"""Композиция синтетической уличной стены до передачи в модель."""

from itertools import pairwise

import pytest

from lume import contracts, data
from lume.geometry.terrain import WallAxis
from lume.pipeline.gallery_100 import hundred_gallery_slots


def _street(index):
    slot = next(s for s in hundred_gallery_slots() if s.index == index)
    plan = data.synthesize_house_plan(slot.seed, contracts.make_rng(slot.seed), slot.options)
    wall = plan.walls[0]
    return WallAxis.along(wall).length, [o for o in plan.openings if o.wall_id == wall.wall_id]


def _axis(o):
    return round(o.offset_m + o.width_m / 2, 3)


@pytest.mark.parametrize("index", [41, 89])
def test_colonial_street_is_mirrored(index):
    length, openings = _street(index)
    entry = next(o for o in openings if o.is_main_entrance)
    assert _axis(entry) == pytest.approx(length / 2)
    windows = {(_axis(o), o.sill_m, o.width_m, o.height_m) for o in openings if o.sill_m}
    assert windows
    assert windows == {(round(length - x, 3), s, w, h) for x, s, w, h in windows}


@pytest.mark.parametrize("index", [77, 89])
def test_shared_bays_even_with_shifted_door(index):
    length, openings = _street(index)
    if index == 77:
        door = next(o for o in openings if o.is_main_entrance)
        assert _axis(door) != pytest.approx(length / 2)
    lower = sorted(_axis(o) for o in openings if o.sill_m < 3)
    upper = sorted(_axis(o) for o in openings if o.sill_m > 3)
    assert upper == lower
    assert len(upper) >= 3
    assert all(b - a == pytest.approx(upper[1] - upper[0]) for a, b in pairwise(upper))


def test_garage_axis_preserved_under_bedrooms():
    _, openings = _street(20)
    axes = {o.opening_id: _axis(o) for o in openings}
    assert axes["entry"] - axes["garage"] == pytest.approx(2.75)
    assert axes["garage"] in [_axis(o) for o in openings if o.sill_m > 3]
