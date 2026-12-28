"""Совместный синтез плана, освещения и участка gf#907."""

from itertools import combinations

import shapely

from lume import data, geometry
from lume.contracts import RoofKind, RoomRole, SiteProvenance, make_rng
from lume.contracts.detailing import DoorKind
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.yard import (
    ParcelShapeKind,
    TerrainMode,
    YardPriority,
    YardZoneKind,
)
from lume.metrics_core import total_flux_ulx


def _sample(i, roof, template, terrain):
    assert hasattr(data, "synthesize_rich_house"), "missing rich synthesis"
    recipe = data.Recipe(
        template=template,
        roof=roof,
        full_storeys=1 + i % 2 if template != data.Template.EXTENSION else 2,
        has_attic=roof != RoofKind.FLAT,
        style_profile_id=i + 1,
    )
    options = data.RichHouseOptions(
        recipe=recipe,
        parcel_shape=list(ParcelShapeKind)[i % 5],
        terrain_mode=terrain,
        priority=list(YardPriority)[i % 5],
    )
    return data.synthesize_rich_house(i, make_rng(i), total_flux_ulx, options)


def _polygon(points):
    return shapely.Polygon([(p.x, p.y) for p in points])


def _check_yard(yard):
    from lume.contracts.yard import VehicleAccess

    site = yard.site
    assert site.provenance is SiteProvenance.GEOJSON_EXPLICIT
    assert len(site.trees) >= 2 and site.neighbors and len(site.view_zones) == 3
    assert len(site.fence_segments) > 4 and len(yard.candidates) >= 2
    assert (yard.slope_drop_m == 0) == (yard.terrain_mode is TerrainMode.FLAT)
    required = set(YardZoneKind)
    if yard.vehicle_access is VehicleAccess.PEDESTRIAN:
        required -= {YardZoneKind.GATE, YardZoneKind.DRIVEWAY, YardZoneKind.PARKING_PAD}
    if yard.terrain_mode is not TerrainMode.TERRACED_SLOPE:
        required -= {YardZoneKind.GARDEN_STEPS, YardZoneKind.RETAINING_WALL}
    assert required <= {f.kind for f in yard.features}
    shapes = [_polygon(yard.house_footprint_m), *(_polygon(f.polygon_m) for f in yard.features)]
    assert all(p.is_valid and _polygon(site.parcel_polygon).covers(p) for p in shapes)
    assert all(a.intersection(b).area < 1e-8 for a, b in combinations(shapes, 2))
    if yard.priority is YardPriority.SUN:
        best = max(o.direct_sun_pct for o in yard.candidates)
        assert any(
            o.option_id == yard.chosen_option_id and o.direct_sun_pct == best
            for o in yard.candidates
        )


def _check_house(rich):
    case = rich.case
    plan = case.inputs.plan
    rule = get_style_rule(case.recipe.style_profile_id)
    assert case.inputs.spec.palette == rule.palette and case.inputs.spec.texture == rule.texture
    assert case.inputs.site == rich.yard.site and case.windows and case.total_flux_ulx > 0
    assert {room.role for room in rich.rooms.rooms} == set(RoomRole)
    assert len(rich.rooms.adjacencies) >= len(rich.rooms.rooms) - 1
    assert len({o.wall_id for o in plan.openings}) >= 4
    assert DoorKind.TERRACE_GLASS in rich.door_kinds.values()
    assert rule.main_door_kind in rich.door_kinds.values()
    assert geometry.decode_openings(case.grid, case.grid.fixed_openings) == plan.openings
    assert len(rich.stack_bases) == len(rich.roof_stacks) == 2
    for stack in rich.roof_stacks:
        assert rich.stack_bases[stack.stack_id][2] >= 3
    roofs = [
        shapely.Polygon([(x, y) for x, y, z in face.vertices_mm])
        for face in case.shell.surfaces
        if face.kind is geometry.SurfaceKind.ROOF
    ]
    if case.recipe.template is not data.Template.EXTENSION:
        assert sum(p.area for p in roofs) - shapely.union_all(roofs).area < 1


def test_profiles_and_yards():
    for i in range(24):
        sample = _sample(
            i, list(RoofKind)[i % 6], list(data.Template)[i // 4], list(TerrainMode)[i % 3]
        )
        _check_yard(sample.yard)
        _check_house(sample)


def test_repeat_and_valleys():
    for roof in RoofKind:
        args = (6, roof, data.Template.T, TerrainMode.TERRACED_SLOPE)
        sample = _sample(*args)
        assert sample == _sample(*args)
        _check_house(sample)
    _check_house(_sample(2, RoofKind.MANSARD, data.Template.T, TerrainMode.FLAT))


def test_public_yard_defaults():
    assert hasattr(data, "synthesize_yard"), "missing yard synthesis"
    from lume.data.cottages import cottage_plan, house_spec

    rng = make_rng(9)
    recipe = data.Recipe()
    yard = data.synthesize_yard(9, rng, cottage_plan(recipe, rng), house_spec(recipe, rng))
    _check_yard(yard)
