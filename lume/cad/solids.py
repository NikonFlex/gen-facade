"""Общие треугольники для IFC, DXF, OBJ и glTF."""

from dataclasses import dataclass, replace
from itertools import pairwise

import shapely

from lume.cad import architecture, roof, roof_dormers, site
from lume.cad.layers import polygon
from lume.cad.model import Elevation, ExportInputs, Part, Triangle, eave_z, filling
from lume.cad.palette import WOOD, lit
from lume.contracts.detailing import WallZoneRole
from lume.contracts.enums import FoliageKind, MaterialKind
from lume.contracts.results import FacadeSheet
from lume.contracts.yard import TerrainMode, YardZoneKind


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


def _turn(first, second):
    # Смещение торца до биссектрисы при выносе на один метр.
    x, y = first.direction()
    u, v = second.direction()
    denom = 1 + x * u + y * v
    return (x * v - y * u) / denom if denom > 1e-8 else 0


def _joint(view, views):
    a, b = view.segment.start, view.segment.end
    left = next((_turn(w, view) for w in views if w.segment.end == a), 0)
    right = next((_turn(view, w) for w in views if w.segment.start == b), 0)
    width = view.record.width_m

    def point(s, z, depth):
        if abs(s) < 1e-8:
            s = depth * left
        elif abs(s - width) < 1e-8:
            s = width - depth * right
        return view.point(s, z, depth)

    return point


def _footing(point, layer, ground):
    if ground is None or layer.kind not in ("support", "step"):
        return point
    bottom = layer.shape.bounds[1]

    def seated(s, z, depth):
        x, y, h = point(s, z, depth)
        return x, y, ground(x, y) if z == bottom else h

    return seated


def _wall(view: Elevation, data: ExportInputs, point, ground):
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
    faces = roof_dormers.prism(shape, point, data.wall_thickness_m)
    yield Solid(name, Part.WALL, faces, color, material=wall.material)
    openings = {"opening:" + hole.opening_id: (hole, cut) for hole, cut, _ in cuts}
    for layer in layers:
        # Фронтон уже в теле стены, цоколь имеет собственную облицовку.
        if layer.kind in ("gable", "shadow") or layer.kind is WallZoneRole.PLINTH:
            continue
        surface = layer.shape - voids
        if rich and surface.area > 1e-8:
            yield _extrude(replace(layer, shape=surface), point, data)
    for layer in architecture.facade(view, data):
        if layer.name in openings:
            h, cut = openings[layer.name]
            fill = _extrude(layer, view.point, data)
            void = roof_dormers.prism(cut, view.point, data.wall_thickness_m)
            key = layer.name if rich else h.opening_id
            yield replace(fill, name=key, kind=filling(data, h), parent=name, void=void)
        elif rich and layer.shape.area > 1e-8:
            yield _extrude(layer, _footing(view.point, layer, ground), data)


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


def _bank(yard):
    # Две горизонтальные площадки генератора, граница между ближайшими пробами.
    if yard.terrain_mode is not TerrainMode.TERRACED_SLOPE:
        return None
    samples = yard.site.terrain_samples
    heights = sorted({p.z for p in samples})
    if len(heights) != 2:
        return None
    upper = max(p.y for p in samples if p.z == heights[1])
    lower = min(p.y for p in samples if p.z == heights[0])
    return (upper + lower) / 2 if upper < lower else None


def _graded(shape, ground, bank, depth, offset):
    if bank is None:

        def surface(x, y, d):
            return x, y, ground(x, y) + offset - d

        return roof_dormers.prism(shape, surface, depth)
    x, y, u, v = shape.bounds
    faces = []
    for lo, hi in ((y, min(v, bank)), (max(y, bank), v)):
        if lo >= hi:
            continue
        part = shape & shapely.box(x, lo, u, hi)
        z = ground(x, (lo + hi) / 2) + offset
        if part.area:
            faces.extend(roof_dormers.prism(part, lambda x, y, d, z=z: (x, y, z - d), depth))
    return tuple(faces)


def _ground(yard, anchor):
    a, b = site.gradient(yard)
    bank = _bank(yard)
    cx, cy, level = anchor

    def ground(x, y):
        if bank is not None:
            return level + yard.slope_drop_m * (int(cy > bank) - int(y > bank))
        return level + a * (x - cx) + b * (y - cy)

    return ground


def _yard(yard, mode, ground):
    bank = _bank(yard)
    terrain = _graded(polygon(yard.site.parcel_polygon), ground, bank, 0.35, 0)
    yield Solid("yard:terrain", Part.DETAIL, terrain, lit("#b2c88a", mode), material="terrain")
    for f in site.features(yard, mode):
        if not f.shape.area:
            continue
        if bank is not None and f.kind is YardZoneKind.RETAINING_WALL:
            level = ground(0, bank)
            faces = roof_dormers.prism(f.shape, lambda x, y, d, z=level: (x, y, z - d), f.depth)
        else:
            faces = _graded(f.shape, ground, bank, f.depth, f.depth)
        yield Solid(
            f.name,
            Part.DETAIL,
            faces,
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
    ground = None
    if data.yard:
        anchor = views[0].point(*views[0].traces.plinth[0])
        ground = _ground(data.yard, anchor)
    parts = [p for view in views for p in _wall(view, data, _joint(view, views), ground)]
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
    if data.yard and ground is not None:
        parts.extend(_yard(data.yard, data.lighting_mode, ground))
    return parts
