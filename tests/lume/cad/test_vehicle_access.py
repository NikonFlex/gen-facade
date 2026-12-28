"""Двор и проезд от линии улицы до автомобильного спуска."""

import pytest
import shapely

from lume import contracts, data, pipeline
from lume.cad.layers import polygon
from lume.cad.model import Lighting
from lume.cad.site import features
from lume.contracts.yard import YardZoneKind
from lume.data.garden import position


def _check_drive(yard, gate):
    from lume.contracts.yard import VehicleAccess

    zones = {f.kind: polygon(f.polygon_m) for f in yard.features}
    start, end = yard.site.fence_segments[0], yard.site.fence_segments[-1]
    assert zones[YardZoneKind.WICKET].bounds[2] == start.x
    vehicles = {YardZoneKind.GATE, YardZoneKind.DRIVEWAY, YardZoneKind.PARKING_PAD}
    if yard.vehicle_access == VehicleAccess.PEDESTRIAN:
        assert vehicles.isdisjoint(zones)
        assert end.x == zones[YardZoneKind.WICKET].bounds[0]
        return
    assert zones[YardZoneKind.GATE].bounds[0] == end.x
    route = shapely.union_all([zones[k] for k in vehicles])
    pad = zones[YardZoneKind.PARKING_PAD]
    x = pad.centroid.x
    if gate:
        x, width = gate
        assert pad.centroid.x == pytest.approx(x)
        assert pad.bounds[3] == pytest.approx(-3.6)
        assert route.covers(shapely.box(x - width / 2, -10, x + width / 2, -3.6))
    assert route.covers(shapely.box(x - 1.35, -10, x + 1.35, pad.bounds[3]))


def test_access_scenarios():
    from lume.contracts.yard import VehicleAccess

    samples = {}
    for slot in pipeline.hundred_gallery_slots()[:24]:
        plan, _, _, yard, kinds = data.house_layout(
            slot.seed, contracts.make_rng(slot.seed), slot.options
        )
        gates = [
            (position(plan, o)[0], o.width_m)
            for o in plan.openings
            if kinds.get(o.opening_id) is contracts.DoorKind.GARAGE_GATE
        ]
        assert len(gates) == int(yard.vehicle_access == VehicleAccess.GARAGE)
        _check_drive(yard, gates[0] if gates else None)
        samples[yard.vehicle_access] = yard
    assert set(samples) == set(VehicleAccess)

    def pad(key):
        return next(
            polygon(f.polygon_m)
            for f in samples[key].features
            if f.kind is YardZoneKind.PARKING_PAD
        )

    assert pad(VehicleAccess.GUEST).bounds[3] < pad(VehicleAccess.OPEN).bounds[3]
    _check_carport(samples[VehicleAccess.CARPORT], pad(VehicleAccess.CARPORT))


def _check_carport(yard, surface):
    from lume.cad.solids import _ground, _yard

    assert any(
        layer.kind == "carport_roof" and layer.shape.equals(surface)
        for layer in features(yard, Lighting.DAY)
    )
    solids = list(_yard(yard, Lighting.DAY, _ground(yard, (0, 0, -0.5))))
    assert len({s.name for s in solids}) == len(solids)
    posts = next(s for s in solids if s.name.endswith(":canopy"))
    x, y, u, v = surface.bounds
    aisle = shapely.box(x + 0.35, y, u - 0.35, v - 0.25)
    for face in posts.faces:
        shape = shapely.MultiPoint([(a, b) for a, b, _ in face]).convex_hull
        assert surface.covers(shape) and shape.disjoint(aisle)
    roofs = [s for s in solids if s.category == "roof"]
    assert any(
        shapely.MultiPoint([(x, y) for tri in s.faces for x, y, z in tri]).convex_hull.equals(
            surface
        )
        for s in roofs
    )
