"""Общие треугольники для IFC, DXF, OBJ и glTF."""

from dataclasses import dataclass, replace
from itertools import pairwise

import shapely

from lume.cad import architecture, roof, roof_dormers, site
from lume.cad.layers import polygon
from lume.cad.model import Elevation, ExportInputs, Part, Triangle, eave_z, filling
from lume.cad.palette import WOOD, lit
from lume.contracts.enums import FoliageKind, MaterialKind
from lume.contracts.results import FacadeSheet


@dataclass(frozen=True)
class Solid:
    name: str
    kind: Part
    faces: tuple[Triangle, ...]
    color: str
    parent: str = ""
    void: tuple[Triangle, ...] = ()
    material: str = ""


def _extrude(layer, point, data):
    faces = roof_dormers.place(layer, point)
    return Solid(
        layer.name,
        Part.DETAIL,
        faces,
        lit(layer.color, data.lighting_mode),
        material=layer.material,
    )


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
    faces = roof_dormers.prism(shape, view.point, data.wall_thickness_m)
    yield Solid(name, Part.WALL, faces, color, material=wall.material)
    openings = {"opening:" + hole.opening_id: (hole, cut) for hole, cut, _ in cuts}
    for layer in layers:
        surface = layer.shape - voids
        if rich and surface.area > 1e-8:
            yield _extrude(replace(layer, shape=surface), view.point, data)
    for layer in architecture.facade(view, data):
        if layer.name in openings:
            h, cut = openings[layer.name]
            fill = _extrude(layer, view.point, data)
            void = roof_dormers.prism(cut, view.point, data.wall_thickness_m)
            key = layer.name if rich else h.opening_id
            yield replace(fill, name=key, kind=filling(data, h), parent=name, void=void)
        elif rich and layer.shape.area > 1e-8:
            yield _extrude(layer, view.point, data)


def _tree(tree, ground, mode):
    pos = tree.position
    base = ground(pos.x, pos.y)
    top = tree.height_m
    _, crown, trunk = site.planting(tree)

    def upright(x, y, d):
        return x, y, base + top * 0.55 - d

    yield Solid(
        trunk.name,
        Part.DETAIL,
        roof_dormers.prism(trunk.shape, upright, top * 0.55),
        lit(WOOD, mode),
        material="wood",
    )
    conifer = tree.foliage_kind is FoliageKind.CONIFER
    apex = pos.x, pos.y, base + top
    foot = pos.x, pos.y, base + top * 0.33
    ring = [
        (x, y, base + top * (0.39 if conifer else 0.68)) for x, y in crown.shape.exterior.coords
    ]
    faces = []
    for a, b in pairwise(ring):
        faces.extend(((a, b, apex), (b, a, foot)))
    yield Solid(crown.name, Part.DETAIL, tuple(faces), lit(crown.color, mode), material="foliage")


def _yard(yard, mode, level):
    a, b = site.gradient(yard)
    cx, cy = polygon(yard.house_footprint_m).centroid.coords[0]

    def ground(x, y):
        return level + a * (x - cx) + b * (y - cy)

    def grade(x, y, d):
        return x, y, ground(x, y) - d

    terrain = roof_dormers.prism(polygon(yard.site.parcel_polygon), grade, 0.35)
    yield Solid("yard:terrain", Part.DETAIL, terrain, lit("#b2c88a", mode), material="terrain")
    for f in site.features(yard, mode):

        def surface(x, y, d, layer=f):
            offset = layer.front - level if layer.kind != "fence" else 0
            return x, y, ground(x, y) + offset + layer.depth - d

        if f.shape.area:
            yield Solid(
                f.name,
                Part.DETAIL,
                roof_dormers.prism(f.shape, surface, f.depth),
                lit(f.color, mode),
                material=f.kind if f.kind == "light" else f.material,
            )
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
    panels, features = roof.assembly(data)
    for _, layer, faces in features:
        color = lit(layer.color, data.lighting_mode)
        parts.append(Solid(layer.name, Part.DETAIL, faces, color, material=layer.material))
    material = data.details.roof_material if data.details else MaterialKind.STANDING_SEAM
    for i, (normal, faces) in enumerate(panels):
        color = lit(roof.surface(data.details, normal), data.lighting_mode)
        parts.append(Solid(f"roof:main:{i}", Part.ROOF, tuple(faces), color, material=material))
    for stack in architecture.stacks(sheet, data):
        parts.extend(_stack(stack, data))
    if data.yard:
        level = views[0].traces.plinth[0][1]
        parts.extend(_yard(data.yard, data.lighting_mode, level))
    return parts
