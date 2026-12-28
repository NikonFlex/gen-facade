"""Оси лестницы и спален, компоновка до расчёта освещения."""

import pytest

from lume import contracts, data


def _plan(compact=None, **kwargs):
    recipe = data.Recipe(full_storeys=2, **kwargs)
    options = data.RichHouseOptions(recipe=recipe, compact=compact)
    return data.synthesize_house_plan(7, contracts.make_rng(7), options)


def _center(o):
    return o.offset_m + o.width_m / 2


def test_compact_stairs_above_entrance():
    plan = _plan(data.CompactSize(width_m=9, depth_m=8))
    by_name = {o.opening_id: o for o in plan.openings}
    assert _center(by_name["stairs"]) == pytest.approx(_center(by_name["entry"]))
    assert _center(by_name["bedroom-garden"]) == pytest.approx(_center(by_name["living"]))


def test_side_axes_stack():
    plan = _plan()
    for side in (plan.walls[1], plan.walls[-1]):
        windows = [o for o in plan.openings if o.wall_id == side.wall_id and o.sill_m > 0]
        lower = sorted(_center(o) for o in windows if o.sill_m < 3)
        upper = sorted(_center(o) for o in windows if o.sill_m > 3)
        assert len(lower) == 2
        assert upper == pytest.approx(lower)


def test_alignment_respects_rear_corners():
    from lume.contracts.detailing import CORNER_MARGIN_M
    from lume.geometry.terrain import WallAxis

    plan = _plan(template=data.Template.L, style_profile_id=12)
    wall = next(w for w in plan.walls if w.wing_id != plan.walls[0].wing_id and w.end.x < w.start.x)
    windows = sorted(
        (o for o in plan.openings if o.wall_id == wall.wall_id and o.sill_m > 3), key=_center
    )
    length = WallAxis.along(wall).length
    assert windows[0].offset_m == pytest.approx(CORNER_MARGIN_M)
    assert length - windows[-1].offset_m - windows[-1].width_m == pytest.approx(CORNER_MARGIN_M)
