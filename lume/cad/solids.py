"""Общие треугольники для IFC, DXF, OBJ и glTF."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import pairwise

import shapely

from lume.cad import architecture, roof, site
from lume.cad.layers import polygon
from lume.cad.model import Elevation, ExportInputs, Part, Point, Triangle, eave_z, filling
from lume.cad.palette import WOOD, lit
from lume.contracts.enums import FoliageKind
from lume.contracts.results import FacadeSheet


@dataclass(frozen=True)
class Solid:
    name: str
    kind: Part
    faces: tuple[Triangle, ...]
    color: str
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
    for part in filter(lambda g: g.area, shapely.get_parts(shapely.orient_polygons(shape))):
        for edge in (part.exterior, *part.interiors):
            for start, end in pairwise(edge.coords):
                a, b = point(*start, 0), point(*end, 0)
                c, d = point(*start, depth), point(*end, depth)
                faces.extend(((a, c, d), (a, d, b)))
    return tuple(faces)


def _extrude(layer, point, data):
    def local(s, z, d):
        return point(s, z, d - layer.front)

    faces = _prism(layer.shape, local, layer.depth)
    return Solid(layer.name, Part.DETAIL, faces, lit(layer.color, data.lighting_mode))


def _wall(view: Elevation, data: ExportInputs):
    w = view.record
    rich = data.details or data.yard
    name = "wall:" + w.wall_id if rich else w.wall_id
    cuts = list(architecture.cuts(view, data))
    voids = shapely.union_all([cut for _, cut, _ in cuts])
    h = eave_z(w.wall_id, w.height_m, data.plan)
    base_wall = shapely.Polygon([*view.traces.plinth, (w.width_m, h), (0, h)])
    shape = (base_wall | roof.gable(view, data)) - voids
    wall, *layers = architecture.finishes(view, data)
    color = lit(wall.color, data.lighting_mode)
    yield Solid(name, Part.WALL, _prism(shape, view.point, data.wall_thickness_m), color)
    openings = {"opening:" + hole.opening_id: (hole, cut) for hole, cut, _ in cuts}
    for layer in layers:
        surface = layer.shape - voids
        if rich and surface.area > 1e-8:
            yield _extrude(replace(layer, shape=surface), view.point, data)
    for layer in architecture.facade(view, data):
        if layer.name in openings:
            h, cut = openings[layer.name]
            fill = _extrude(layer, view.point, data)
            void = _prism(cut, view.point, data.wall_thickness_m)
            yield Solid(
                layer.name if rich else h.opening_id,
                filling(data, h),
                fill.faces,
                fill.color,
                name,
                void,
            )
        elif rich and layer.shape.area > 1e-8:
            yield _extrude(layer, view.point, data)


def _tree(tree, ground, mode):
    pos = tree.position
    base = ground(pos.x, pos.y)
    top = tree.height_m
    _, crown, trunk = site.planting(tree)

    def upright(x, y, d):
        return x, y, base + top * 0.55 - d

    yield Solid(trunk.name, Part.DETAIL, _prism(trunk.shape, upright, top * 0.55), lit(WOOD, mode))
    conifer = tree.foliage_kind is FoliageKind.CONIFER
    apex = pos.x, pos.y, base + top
    foot = pos.x, pos.y, base + top * 0.33
    ring = [
        (x, y, base + top * (0.39 if conifer else 0.68)) for x, y in crown.shape.exterior.coords
    ]
    faces = []
    for a, b in pairwise(ring):
        faces.extend(((a, b, apex), (b, a, foot)))
    yield Solid(crown.name, Part.DETAIL, tuple(faces), lit(crown.color, mode))


def _yard(yard, mode, level):
    a, b = site.gradient(yard)
    cx, cy = polygon(yard.house_footprint_m).centroid.coords[0]

    def ground(x, y):
        return level + a * (x - cx) + b * (y - cy)

    def grade(x, y, d):
        return x, y, ground(x, y) - d

    terrain = _prism(polygon(yard.site.parcel_polygon), grade, 0.35)
    yield Solid("yard:terrain", Part.DETAIL, terrain, lit("#b2c88a", mode))
    for f in site.features(yard, mode):

        def surface(x, y, d, layer=f):
            offset = layer.front - level if layer.kind != "fence" else 0
            return x, y, ground(x, y) + offset + layer.depth - d

        if f.shape.area:
            yield Solid(f.name, Part.DETAIL, _prism(f.shape, surface, f.depth), lit(f.color, mode))
    for tree in yard.site.trees:
        yield from _tree(tree, ground, mode)


def _stack(stack, data):
    p = stack.center_xy_m

    def point(x, z, d):
        return x, p.y + d, z

    for layer in architecture.chimney(stack, p.x, stack.width_m):
        solid = _extrude(layer, point, data)
        name = layer.name if data.details or data.yard else layer.name.removeprefix("stack:")
        yield replace(solid, name=name, kind=Part.STACK)


def solids(views: list[Elevation], sheet: FacadeSheet, data: ExportInputs) -> list[Solid]:
    parts = [p for view in views for p in _wall(view, data)]
    for i, (normal, faces) in enumerate(roof.groups(data.roof_triangles)):
        color = lit(roof.surface(data.details, normal), data.lighting_mode)
        parts.append(Solid(f"roof:main:{i}", Part.ROOF, tuple(faces), color))
    for stack in architecture.stacks(sheet, data):
        parts.extend(_stack(stack, data))
    if data.yard:
        level = views[0].traces.plinth[0][1]
        parts.extend(_yard(data.yard, data.lighting_mode, level))
    return parts
