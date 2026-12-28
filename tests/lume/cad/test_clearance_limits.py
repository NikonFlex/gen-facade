"""Отказ от деталей, для которых на поверхности нет места."""

import pytest
import shapely


def test_balcony_leaves_out_only_the_blocked_return():
    from test_architecture import attachments, get_style_rule

    from lume.cad import ornament
    from lume.cad.layers import Layer

    porch = next(attachments(get_style_rule(5))).model_copy(update={"depth_m": 0.32})
    ledge = Layer("sill", "sill", shapely.box(2.2, 0.5, 2.5, 0.6), "#cccccc", 0.27, 0.06)
    sides = list(ornament._returns(porch, "rail", "#cccccc", (ledge,)))
    assert sides
    assert all(s.name.startswith("rail:side:1:") for s in sides)
    assert all(s.faces for s in sides)


def test_no_wicket_means_no_pair_of_entrance_pots():
    from test_architecture import garden

    from lume.cad import planters
    from lume.contracts import YardZoneKind

    yard = garden(0)
    assert len(list(planters.places(yard, None, 13, ()))) == 2
    remaining = tuple(f for f in yard.features if f.kind is not YardZoneKind.WICKET)
    closed = yard.model_copy(update={"features": remaining})
    assert not list(planters.places(closed, None, 13, ()))


def test_full_path_clearance_removes_walkway_mesh_only():
    from test_architecture import garden

    from lume.cad import access, model, solids
    from lume.cad.layers import polygon
    from lume.contracts import YardZoneKind

    yard = garden(0)
    walk = next(f for f in yard.features if f.kind is YardZoneKind.WALKWAY)
    clear = access.Clearance(paths=(polygon(walk.polygon_m),))
    parts = list(solids._yard(yard, model.Lighting.DAY, lambda x, y: -0.5, clearance=clear))
    assert not any(p.category is YardZoneKind.WALKWAY for p in parts)
    assert any(p.category is YardZoneKind.APRON and p.faces for p in parts)


@pytest.mark.parametrize(
    ("elevation", "width", "placed"), [(3, 5, True), (4, 5, False), (3, 1.5, False)]
)
def test_lantern_needs_full_support_at_design_elevation(elevation, width, placed):
    from test_architecture import get_style_rule, ornaments, rect

    from lume.cad import roof, roof_dormers
    from lume.contracts import WallSegment
    from lume.geometry.joinery import LANTERN_RISE_M
    from lume.geometry.terrain import WallAxis

    a, b, c, d = [(p.x, p.y, elevation) for p in rect(0, 0, width, 5)]
    groups = roof.groups(((a, b, c), (c, d, a)))
    start, end = rect(0, 0, 5, 5)[:2]
    segment = WallSegment(wall_id="W0", wing_id="main", start=start, end=end)
    axis = WallAxis.along(segment)
    base = next(ornaments(get_style_rule(3)))
    item = base.model_copy(
        update={"catalog_item_id": 132, "polygon_m": rect(1, 3, 1, LANTERN_RISE_M)}
    )
    holes = {normal: [] for normal, _ in groups}
    parts = list(roof_dormers._lantern(item, axis, (groups, holes), "#cccccc"))
    assert len(parts) == (2 if placed else 0)
    assert sum(map(len, holes.values())) == int(placed)
    if placed:
        assert parts[1][1].kind == "glass"
        assert parts[1][2]
