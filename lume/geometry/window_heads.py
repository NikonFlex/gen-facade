"""Профиль фронтона и верхний край окна в локальных координатах стены."""

import shapely

from lume.contracts import Point2D
from lume.contracts.detailing import FRAME_WIDTH_M, HEAD_SHAPES, PANE_MIN_M
from lume.geometry.envelope import SurfaceKind


def gable_polygon(axis, scene):
    start = axis.wall.start
    for face in scene.surfaces:
        if face.kind is not SurfaceKind.GABLE or face.wing_id != axis.wall.wing_id:
            continue
        coords = [
            (x / 1000 - start.x, y / 1000 - start.y, z / 1000) for x, y, z in face.vertices_mm
        ]
        if all(abs(x * axis.dy - y * axis.dx) < 0.001 for x, y, z in coords):
            poly = shapely.Polygon([(x * axis.dx + y * axis.dy, z) for x, y, z in coords])
            return poly.intersection(shapely.box(0, 0, axis.length, poly.bounds[3]))
    return shapely.Polygon()


def head_profile(gable, opening):
    """Переносим скат вниз до верха заданного габарита, сохраняя обе стойки."""
    x, y = opening.offset_m, opening.sill_m
    u, top = x + opening.width_m, y + opening.height_m
    if not gable.covers(shapely.box(x, y, u, top)):
        return ()
    strip = gable.intersection(shapely.box(x, y, u, gable.bounds[3]))
    if strip.geom_type != "Polygon":
        return ()
    points = sorted({(s, z) for s, z in strip.exterior.coords if z >= top - 1e-8})
    if len(points) not in HEAD_SHAPES or points[0][0] != x or points[-1][0] != u:
        return ()
    highest = max(z for _, z in points)
    drop = highest - min(z for _, z in points)
    if drop < 0.02 or opening.height_m - drop < PANE_MIN_M + 2 * FRAME_WIDTH_M:
        return ()
    return tuple(Point2D(x=s, y=top - (highest - z)) for s, z in points)
