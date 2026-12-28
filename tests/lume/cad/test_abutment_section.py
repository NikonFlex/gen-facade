"""Два плоских покрытия с разностью высот 3 м над общим проходом."""

import pytest


def _panel(x, y, width, length, z):
    a, b = (x, y, z), (x + width, y, z)
    c, d = (x + width, y + length, z), (x, y + length, z)
    return (a, b, c), (c, d, a)


@pytest.fixture
def junction(extension_plan):
    from lume.cad import abutment

    plan = extension_plan
    (joint,) = abutment.junctions(plan)
    # Верхний свес на 40 см заходит на пристройку.
    upper = _panel(-7, 0, 14, 10.4, 6)
    lower = _panel(-7, 10, 6, 4, 3)
    return plan, joint, upper, lower


def test_overhang_cannot_replace_missing_lower_roof(junction):
    _, joint, upper, lower = junction
    assert not any(map(joint.outside, upper))
    assert all(map(joint.outside, lower))
    with pytest.raises(ValueError, match="Нет сечения кровли крыла"):
        joint.surface(upper)


def _inputs(plan, joint, triangles, clad):
    from test_architecture import details

    from lume.cad.model import ExportInputs
    from lume.contracts.detailing import WallZoneRole

    finish = None
    if clad:
        base = details(plan, 5, False)
        zone = next(z for z in base.finish_zones if z.wall_id == joint.neighbour)
        skin = zone.model_copy(update={"role": WallZoneRole.UPPER_STOREY})
        finish = base.model_copy(update={"finish_zones": (zone, skin), "attached_volumes": ()})
    return ExportInputs(
        plan=plan,
        roof_triangles=triangles,
        details=finish,
        terrain_profiles={},
        stack_bases={},
        wall_thickness_m=0.25,
        font_bytes=b"",
        door_opening_ids=frozenset(),
    )


def _limits(part):
    heights = [z for face in part.faces for _, _, z in face]
    return min(heights), max(heights)


@pytest.mark.parametrize("clad", [False, True])
def test_shell_keeps_passage_and_aligns_upper_cladding(junction, clad):
    from lume.cad import model, roof, solids
    from lume.contracts.detailing import WallZoneRole
    from lume.contracts.results import Wall2DRecord

    plan, joint, upper, lower = junction
    data = _inputs(plan, joint, upper + lower, clad)
    side = next(w for w in plan.walls if w.wing_id == joint.branch)
    record = Wall2DRecord(wall_id=side.wall_id, width_m=4, height_m=3)
    trace = model.Traces(((0, -0.5), (4, -0.5)), ((0.2, 0),), ())
    view = model.Elevation(record, side, (), trace)
    parts = {p.name: p for p in solids._shell([view], data, None)}
    key = joint.view.record.wall_id
    wall = parts["wall:" + key]
    assert _limits(wall) == pytest.approx((3 - roof.DEPTH_M / 2, 6))
    assert _limits(parts["wall:" + side.wall_id if clad else side.wall_id]) == (-0.5, 3)
    assert ("finish:" + key in parts) == clad
    if clad:
        skin = parts["finish:" + key]
        assert skin.category is WallZoneRole.UPPER_STOREY
        assert _limits(skin) == _limits(wall)
        assert skin.color == wall.color
