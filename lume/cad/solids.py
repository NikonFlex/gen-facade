"""Общие треугольники для IFC, DXF, OBJ и glTF."""

from collections.abc import Callable
from dataclasses import dataclass
from itertools import pairwise

import shapely

from lume.cad.model import Elevation, ExportInputs, Part, Point, Triangle, filling
from lume.contracts.inputs import PlanOpening
from lume.contracts.results import FacadeSheet


@dataclass(frozen=True)
class Solid:
    name: str
    kind: Part
    faces: tuple[Triangle, ...]
    parent: str = ""
    void: tuple[Triangle, ...] = ()


def _prism(
    shape, point: Callable[[float, float, float], Point], depth: float
) -> tuple[Triangle, ...]:
    """Два торца и откосы, включая внутренние кольца вырезов."""
    faces = []
    for tri in shapely.constrained_delaunay_triangles(shape).geoms:
        ring = shapely.orient_polygons(tri).exterior.coords[:3]
        a, b, c = (point(x, y, 0) for x, y in ring)
        faces.append((a, b, c))
        d, e, f = (point(x, y, depth) for x, y in ring)
        faces.append((f, e, d))
    for part in shapely.get_parts(shapely.orient_polygons(shape)):
        for edge in (part.exterior, *part.interiors):
            for start, end in pairwise(edge.coords):
                a, b = point(*start, 0), point(*end, 0)
                c, d = point(*start, depth), point(*end, depth)
                faces.extend(((a, c, d), (a, d, b)))
    return tuple(faces)


def _rectangle(hole: PlanOpening):
    x, y = hole.offset_m, hole.sill_m
    return shapely.box(x, y, x + hole.width_m, y + hole.height_m)


def _wall(view: Elevation, data: ExportInputs) -> list[Solid]:
    w = view.record
    depth = data.wall_thickness_m
    shape = shapely.Polygon([*view.traces.plinth, (w.width_m, w.height_m), (0, w.height_m)])
    parts = []

    def inset(s: float, z: float, d: float) -> Point:
        return view.point(s, z, d + depth * 0.4)

    for hole in view.holes:
        cut = _rectangle(hole)
        shape = shape.difference(cut)
        parts.append(
            Solid(
                hole.opening_id,
                filling(data, hole),
                _prism(cut, inset, depth * 0.2),
                w.wall_id,
                _prism(cut, view.point, depth),
            )
        )
    return [Solid(w.wall_id, Part.WALL, _prism(shape, view.point, depth)), *parts]


def solids(views: list[Elevation], sheet: FacadeSheet, data: ExportInputs) -> list[Solid]:
    parts = [p for view in views for p in _wall(view, data)]
    parts.append(Solid("Roof", Part.ROOF, data.roof_triangles))
    for stack in sheet.roof_stacks:
        x, y, z = data.stack_bases[stack.stack_id]
        r = data.stack_width_m / 2
        panel = shapely.box(x - r, z, x + r, z + stack.height_above_roof_m)
        faces = _prism(panel, lambda s, h, d, base=y - r: (s, base + d, h), 2 * r)
        parts.append(Solid(stack.stack_id, Part.STACK, faces))
    return parts
