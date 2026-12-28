"""Пределы отделки, соседних балконов и верха проёма."""

import pytest


@pytest.fixture(scope="module")
def context():
    from lume import contracts, data
    from lume.data.cottages import Dimensions, flat_site, house_spec, plan_for_size
    from lume.pipeline.study import compile_plan

    recipe = data.Recipe(full_storeys=2, style_profile_id=1)
    plan = plan_for_size(recipe, Dimensions(10, 8, 3))
    spec = house_spec(recipe, contracts.make_rng(13))
    return compile_plan(plan, spec, flat_site()).context


def _wall(ctx, offsets, *, sill=0, entrance=False):
    from lume import contracts
    from lume.compiler.joinery import joinery
    from lume.compiler.layout import Recipe, SheetOptions, Wall
    from lume.geometry.terrain import WallAxis

    axis = WallAxis.along(ctx.plan.walls[0])
    openings = tuple(
        contracts.PlanOpening(
            opening_id=f"opening-{i}",
            wall_id=axis.wall.wall_id,
            offset_m=x,
            width_m=1,
            height_m=2.1 if not sill % 3 else 1.2,
            sill_m=sill,
            is_main_entrance=entrance,
        )
        for i, x in enumerate(offsets)
    )
    kinds = {o.opening_id: contracts.DoorKind.TERRACE_GLASS for o in openings if sill == 3}
    wall = Wall(Recipe(ctx.spec, SheetOptions(door_kinds=kinds)), ctx, axis, openings)
    joinery(wall, {o.opening_id: contracts.OpeningShape.RECTANGULAR for o in openings})
    return wall


@pytest.mark.parametrize("edge", [0, 9])
def test_corner_door_does_not_wrap_accent_around_wall(context, edge):
    from lume.compiler.layout import finish
    from lume.contracts import WallZoneRole

    corner = _wall(context, [edge], entrance=True)
    interior = _wall(context, [4], entrance=True)
    finish(corner)
    finish(interior)
    assert {z.role for z in corner.zones} == {
        WallZoneRole.PLINTH,
        WallZoneRole.GROUND_STOREY,
        WallZoneRole.UPPER_STOREY,
    }
    assert WallZoneRole.ACCENT_BAND in {z.role for z in interior.zones}


def test_adjacent_balcony_doors_keep_separate_railings(context):
    from lume.compiler.volumes import balconies
    from lume.geometry.joinery import RAIL_CLEARANCE_M

    wall = _wall(context, [3, 5], sill=3)
    balconies([wall])
    left, right = wall.volumes
    assert right.offset_m - left.offset_m - left.width_m == pytest.approx(RAIL_CLEARANCE_M)
    for door, volume in zip(wall.openings, wall.volumes, strict=True):
        assert volume.anchor_opening_id == door.opening_id
        assert volume.offset_m + volume.width_m / 2 == pytest.approx(door.offset_m + 0.5)
    tight = _wall(context, [3, 4.15], sill=3)
    balconies([tight])
    assert not tight.volumes


def test_window_head_matches_shape_and_runs_left_to_right(context):
    from lume.contracts import OpeningDetail, OpeningShape, Point2D

    window = _wall(context, [2], sill=0.9).details[0].model_dump()
    profile = (Point2D(x=2, y=2.1), Point2D(x=3, y=1.8))
    with pytest.raises(ValueError, match="форме окна"):
        OpeningDetail.model_validate(dict(window, head_profile_m=profile))
    window["shape"] = OpeningShape.TRAPEZOID
    assert (
        OpeningDetail.model_validate(dict(window, head_profile_m=profile)).head_profile_m == profile
    )
    with pytest.raises(ValueError, match="возрастанию"):
        OpeningDetail.model_validate(dict(window, head_profile_m=profile[::-1]))
