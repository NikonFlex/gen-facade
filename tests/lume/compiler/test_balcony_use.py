"""gf#936. Назначение выступа определяет проём на верхнем этаже."""

import pytest
from test_details import _house, _styled

from lume import compiler, contracts


def _upper(level, kind=None, profile=21):
    changes = {1: dict(sill_m=level, height_m=2.1), 3: dict(sill_m=3.8)}
    house = _styled(_house(compiler, contracts.RoofKind.HIP, 2, changes), profile)
    anchor = house.context.plan.openings[1]
    options = compiler.SheetOptions(door_kinds={anchor.opening_id: kind} if kind else {})
    path = dict.fromkeys(house.domains, 0)
    details = compiler.compile_facade_details(house, path, options)
    return [v for v in details.attached_volumes if v.kind is contracts.AttachedKind.BALCONY], [
        v for v in details.attached_volumes if v.anchor_opening_id == anchor.opening_id
    ]


def test_single_decorative_guard():
    guards, _ = _upper(3.8)
    assert len(guards) == 1
    assert guards[0].depth_m == pytest.approx(0.32)


@pytest.mark.parametrize(
    "kind", [contracts.DoorKind.TERRACE_GLASS, contracts.DoorKind.SERVICE_SIDE]
)
def test_access_from_upper_door(kind):
    balconies, at_door = _upper(3, kind, profile=4)
    assert len(at_door) == 1
    assert balconies == at_door
    assert balconies[0].depth_m == pytest.approx(1.2)
    assert balconies[0].floor_z_m == 3
    assert balconies[0].step_count == 0


def test_floor_to_ceiling_window_is_not_a_door():
    guards, _ = _upper(3)
    assert all(v.depth_m < 1.2 for v in guards)


def test_real_balcony_at_inside_corner():
    from dataclasses import replace

    from test_trajectory_sheet import _trajectory_context, _trajectory_plan

    plan = _trajectory_plan(fixed=True, shape=contracts.ContourShape.L_SHAPE)
    door = plan.openings[1].model_copy(
        update=dict(wall_id="wall-2", offset_m=5.3, width_m=1, sill_m=3, height_m=2.1)
    )
    window = plan.openings[2].model_copy(update=dict(wall_id="wall-3", offset_m=0.4, sill_m=3.8))
    wing = plan.wings[0].model_copy(update=dict(full_storeys=2, eave_height_m=6))
    changes = dict(wings=(wing,), openings=(plan.openings[0], door, window))
    ctx = _trajectory_context(compiler, plan.model_copy(update=changes))
    ctx = replace(ctx, spec=ctx.spec.model_copy(update=dict(full_storeys=2)))
    house = _styled(compiler.compile_constraints(ctx), 21)
    options = compiler.SheetOptions(door_kinds={door.opening_id: contracts.DoorKind.TERRACE_GLASS})
    details = compiler.compile_facade_details(house, dict.fromkeys(house.domains, 0), options)
    (balcony,) = [v for v in details.attached_volumes if v.kind is contracts.AttachedKind.BALCONY]
    sill = next(d for d in details.opening_details if d.opening_id == window.opening_id)
    assert balcony.depth_m == 1.2
    assert sill.sill_projection_m > 0
    assert 7 - balcony.offset_m - balcony.width_m >= sill.sill_projection_m + 0.02 - 1e-8
