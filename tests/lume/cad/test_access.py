"""Спуск у служебной двери и гаража, gf#936."""

from types import SimpleNamespace

import numpy
import pytest
import shapely

from lume.cad import joinery, model
from lume.contracts.detailing import DoorKind, PedimentKind, ShutterKind, TrimKind
from lume.contracts.inputs import OklchColor
from lume.contracts.yard import YardZoneKind


def _ground(parts):
    terrain = next(p for p in parts if p.name == "yard:terrain")

    def ground(x, y):
        levels = []
        for face in terrain.faces:
            a, b, c = numpy.asarray(face)
            matrix = numpy.asarray([b - a, c - a])[:, :2]
            if abs(numpy.linalg.det(matrix)) < 1e-8:
                continue
            u, v = numpy.linalg.solve(matrix.T, numpy.array([x, y]) - a[:2])
            if min(u, v, 1 - u - v) >= -1e-8:
                levels.append((a + u * (b - a) + v * (c - a))[2])
        return max(levels)

    return ground


def _vertices(part):
    return {p for face in part.faces for p in face}


@pytest.mark.slow
@pytest.mark.parametrize("index", [65, 83])
def test_side_landing_and_steps(index, gallery_parts):
    from lume.cad import access

    parts = gallery_parts(index)
    ground = _ground(parts)
    steps = [p for p in parts if p.category is access.AccessKind.STEP]
    assert len(steps) >= 3
    levels = sorted({max(z for _, _, z in _vertices(p)) for p in steps}, reverse=True)
    assert levels[0] == 0
    assert max(a - b for a, b in zip(levels, levels[1:], strict=False)) <= 0.18
    for part in steps:
        pts = _vertices(part)
        assert len({(x, y) for x, y, z in pts if abs(ground(x, y) - z) < 1e-6}) == 4
    if index == 65:
        assert len(steps) == 3
        assert min(z for p in steps for _, _, z in _vertices(p)) == pytest.approx(-0.45)


@pytest.mark.slow
@pytest.mark.parametrize("index", [9, 88, 52])
def test_garage_meets_parking(index, gallery_parts):
    from lume.cad import access
    from lume.cad.layers import PAVING_DEPTH

    parts = gallery_parts(index)
    ground = _ground(parts)
    (ramp,) = [p for p in parts if p.category is access.AccessKind.RAMP]
    pts = _vertices(ramp)
    assert max(z for _, _, z in pts) == 0
    end = min(y for _, y, _ in pts)
    far = [(x, y, z) for x, y, z in pts if y == end and z > ground(x, y) + 1e-5]
    assert len(far) == 2
    for x, y, z in far:
        assert z == pytest.approx(ground(x, y) + PAVING_DEPTH)
        if index == 88:
            assert z == pytest.approx(-0.405)
    footprint = shapely.MultiPoint([(x, y) for x, y, z in pts]).convex_hull
    for p in parts:
        if (
            p.category in (YardZoneKind.APRON, YardZoneKind.PARKING_PAD, "porch", "step", "support")
            and min(z for x, y, z in _vertices(p)) < 0
        ):
            assert all((shapely.Polygon(f) & footprint).area < 1e-8 for f in p.faces)


@pytest.mark.parametrize("kind", [DoorKind.GARAGE_GATE, DoorKind.SERVICE_SIDE])
def test_floor_door_no_crossbar(kind):
    hole = SimpleNamespace(opening_id="exit", sill_m=0, width_m=1.0, height_m=2.0)
    data = SimpleNamespace(door_opening_ids={"exit"}, lighting_mode=model.Lighting.DAY)
    detail = SimpleNamespace(
        door_kind=kind,
        frame_color=OklchColor(lightness=0.7, chroma=0.03, hue_deg=50),
        frame_width_m=0.065,
        has_transom=False,
        has_sidelights=False,
        trim_kind=TrimKind.NONE,
        trim_color=OklchColor(lightness=0.7, chroma=0.03, hue_deg=50),
        casing_width_m=0.1,
        sill_thickness_m=0,
        shutter_kind=ShutterKind.NONE,
        pediment_kind=PedimentKind.NONE,
    )
    layers = list(joinery.components(hole, shapely.box(0, 0, 1, 2), detail, data))
    for layer in layers:
        if layer.kind in ("threshold", "frame"):
            assert not layer.shape.covers(shapely.Point(0.5, 0.03))
    assert next(layer for layer in layers if layer.kind == "door").shape.bounds[1] == 0
