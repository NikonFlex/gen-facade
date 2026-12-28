"""Сопряжение стены со скатом на готовых треугольниках."""

import numpy
import pytest
import shapely

from lume.cad import model
from lume.pipeline import gallery_100, showcase


def _clearance(triangles, vertices):
    x, y, z = numpy.array(list(vertices)).T
    heights = numpy.full(x.shape, -numpy.inf)
    for face in triangles:
        area = shapely.Polygon(face).buffer(1e-7)
        covered = shapely.intersects_xy(area, x, y)
        a, b, c = numpy.array(face)
        normal = numpy.cross(b - a, c - a)
        u, v, w = normal
        h = (normal @ a - u * x[covered] - v * y[covered]) / w
        heights[covered] = numpy.maximum(heights[covered], h)
    return heights[numpy.isfinite(heights)] - z[numpy.isfinite(heights)]


def _samples(parts, top):
    for part in parts:
        if part.layer != "wall" and part.category not in ("fascia", "eave_cornice", "gutter"):
            continue
        vertices = {p for tri in part.faces for p in tri}
        # На плоской кровле предусмотрен парапет над скатом.
        if min(z for x, y, z in vertices) >= top:
            continue
        yield from vertices
        # У П-образного дома ендова заходит между концами длинного карниза.
        for a, b, c in part.faces:
            for start, end in ((a, b), (b, c), (c, a)):
                yield tuple((p + q) / 2 for p, q in zip(start, end, strict=True))


@pytest.mark.slow
@pytest.mark.parametrize("index", [501, 45, 14])
def test_facade_stays_under_cover(index):
    slots = gallery_100.hundred_gallery_slots() + gallery_100.compact_gallery_slots()
    house = next(s for s in slots if s.index == index).solve()
    inputs, _, parts = showcase._scene(house.rich, house.solution, model.Lighting.DAY)
    roof = [face for part in parts if part.kind is model.Part.ROOF for face in part.faces]
    assert set(p for f in roof for p in f) == {p for f in inputs.roof_triangles for p in f}
    samples = set(_samples(parts, max(z for f in roof for x, y, z in f)))
    assert _clearance(roof, samples).min() >= 0.01
