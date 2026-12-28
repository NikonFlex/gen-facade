"""Общие треугольники для IFC, DXF, OBJ и glTF."""

from dataclasses import dataclass, replace
from math import ceil

import shapely

from lume.cad import (
    abutment,
    access,
    architecture,
    landscape,
    planters,
    roof,
    roof_contact,
    roof_dormers,
    shelter,
    site,
)
from lume.cad.layers import PAVING_DEPTH, polygon
from lume.cad.model import Elevation, ExportInputs, Part, Triangle, eave_z, filling
from lume.cad.palette import METAL, WOOD, lit
from lume.contracts.detailing import DecorElementKind, WallZoneRole
from lume.contracts.enums import MaterialKind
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
    layer: str = "decor"
    category: str = ""
    catalog_item_id: int | None = None


def _extrude(layer, point, data, group):
    faces = roof_dormers.place(layer, point)
    return Solid(
        layer.name,
        Part.DETAIL,
        faces,
        lit(layer.color, data.lighting_mode),
        material=layer.material,
        layer=group,
        category="shine" if layer.kind == "reflection" else layer.kind,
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
    yield Solid(name, Part.WALL, faces, color, material=wall.material, layer="wall")
    openings = {"opening:" + hole.opening_id: (hole, cut) for hole, cut, _ in cuts}
    for layer in layers:
        # Фронтон уже в теле стены, цоколь имеет собственную облицовку.
        if layer.kind in ("gable", "shadow") or layer.kind is WallZoneRole.PLINTH:
            continue
        surface = layer.shape - voids
        if rich and surface.area > 1e-8:
            yield _extrude(replace(layer, shape=surface), point, data, "wall")
    for group, layer in architecture.facade_layers(view, data, ground):
        if layer.name in openings:
            h, cut = openings[layer.name]
            fill = _extrude(layer, view.point, data, group)
            void = roof_dormers.prism(cut, view.point, data.wall_thickness_m)
            key = layer.name if rich else h.opening_id
            yield replace(fill, name=key, kind=filling(data, h), parent=name, void=void)
        elif rich and layer.shape.area > 1e-8:
            yield _extrude(layer, _footing(view.point, layer, ground), data, group)


def _tree(tree, ground, mode):
    _, crown, trunk = site.planting(tree)
    stem, leaves = landscape.tree_faces(tree, ground)
    yield Solid(trunk.name, Part.DETAIL, stem, lit(WOOD, mode), material="wood")
    yield Solid(crown.name, Part.DETAIL, leaves, lit(crown.color, mode), material="foliage")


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


def _fence(f, segment, ground, bank, mode):
    count = max(1, ceil(segment.length / 2.5))
    posts = []
    for j in range(count + 1):
        p = segment.interpolate(j / count, normalized=True)
        if f.shape.covers(p):
            posts.extend(_graded(p.buffer(0.075, cap_style="square"), ground, bank, 1.15, 1.15))
    wood = lit("#795c43", mode)
    if posts:
        yield Solid(f.name + ":posts", Part.DETAIL, tuple(posts), wood, material="wood")
    rails = tuple(
        tri for height in (0.48, 1.02) for tri in _graded(f.shape, ground, bank, 0.10, height)
    )
    yield Solid(f.name, Part.DETAIL, rails, wood, material="wood")


def _shelter(f, yard, ground, mode, style):
    """Открытый хозяйственный навес, задняя стенка из реек."""
    x, y, u, v = f.shape.bounds
    cover = shelter.design(f, yard, ground, style)
    depth = PAVING_DEPTH
    if f.kind is YardZoneKind.OUTBUILDING:
        depth = 0.055
        slab = _graded(f.shape, ground, None, depth, depth)
        yield Solid(f.name + ":slab", Part.DETAIL, slab, lit("#b9b1a1", mode), material="concrete")

    def column(a, b, d):
        return a, b, ground(a, b) + depth if d else cover.level(a, b) - 0.09

    posts = []
    for a in (x + 0.20, u - 0.20):
        for b in (y + 0.20, (y + v) / 2, v - 0.20):
            post = shapely.box(a - 0.075, b - 0.075, a + 0.075, b + 0.075)
            posts.extend(roof_dormers.prism(post, column, 1))
    screen = shapely.box(x + 0.12, v - 0.13, u - 0.12, v - 0.075)
    if style in landscape.SOUTHERN:
        # Открытый задний пролёт и две боковые решётки.
        screen = shapely.union_all(
            [shapely.box(a - 0.035, (y + v) / 2, a + 0.035, v - 0.18) for a in (x + 0.2, u - 0.2)]
        )
    count = 9 if style in landscape.WOODLAND else 5
    for j in range(count):
        posts.extend(_graded(screen, ground, None, 0.12, 0.33 + 1.24 * j / (count - 1)))
    steel = style in landscape.MODERN_PROFILES
    yield Solid(
        f.name,
        Part.DETAIL,
        tuple(posts),
        lit(METAL if steel else WOOD, mode),
        material="metal_panel" if steel else "wood",
    )
    yield Solid(
        f.name + ":roof",
        Part.DETAIL,
        cover.mesh(),
        lit(cover.color, mode),
        material=cover.material,
        category="roof",
    )


def _can_shelter(f, bank):
    x, y, u, v = f.shape.bounds
    return (
        f.kind is YardZoneKind.OUTBUILDING
        and f.depth >= 2.4
        and min(u - x, v - y) > 1
        and f.shape.equals(f.shape.envelope)
        and (bank is None or not y < bank < v)
    )


def _steps(f, ground):
    x, y, u, v = f.shape.bounds
    count = f.step_count
    upper, lower = ground(x, y), ground(x, v)
    base = lower - 0.35
    faces = []
    for i in range(count):
        a, b = y + (v - y) * i / count, y + (v - y) * (i + 1) / count
        step = f.shape & shapely.box(x, a, u, b)
        top = upper + (lower - upper) * i / count + PAVING_DEPTH
        if step.area:
            faces.extend(roof_dormers.prism(step, lambda x, y, d, z=top: (x, y, z - d), top - base))
    return tuple(faces)


def _terrain(yard, ground, bank):
    field = polygon(yard.site.parcel_polygon)
    if bank is not None:
        for zone in yard.features:
            if zone.kind is YardZoneKind.GARDEN_STEPS and zone.step_count:
                field -= polygon(zone.polygon_m)
    return _graded(field, ground, bank, 0.35, 0)


def _approaches(views, data, ground):
    for entry in access.entries(views, data):
        flight = (
            entry.ramp(ground, data.yard)
            if entry.kind is access.AccessKind.RAMP
            else entry.steps(ground)
        )
        for i, (shape, faces) in enumerate(flight):
            name = f"access:{entry.hole.opening_id}:{i}"
            yield (
                shape,
                Solid(
                    name,
                    Part.DETAIL,
                    faces,
                    lit("#b9b1a1", data.lighting_mode),
                    material=MaterialKind.CONCRETE,
                    category=entry.kind,
                ),
            )


def _site(views, data, ground):
    style = data.details.style_profile_id if data.details else None
    decks = tuple(landscape.deck_areas(data)) if data.details else ()
    approaches = list(_approaches(views, data, ground))
    for _, item in approaches:
        yield item
    clearance = access.Clearance(decks, tuple(shape for shape, _ in approaches))
    yield from _yard(data.yard, data.lighting_mode, ground, style, clearance)


def _paved(f, ground, bank):
    if bank is not None and f.kind is YardZoneKind.GARDEN_STEPS and f.step_count:
        return _steps(f, ground)
    if bank is not None and f.kind is YardZoneKind.RETAINING_WALL:
        level = ground(0, bank)
        return roof_dormers.prism(f.shape, lambda x, y, d, z=level: (x, y, z - d), f.depth)
    depth = 0.003 if f.kind is YardZoneKind.LAWN else f.depth
    return _graded(f.shape, ground, bank, depth, depth)


_EMPTY_CLEARANCE = access.Clearance()


def _yard(yard, mode, ground, style=None, clearance=_EMPTY_CLEARANCE):
    bank = _bank(yard)
    terrain = _terrain(yard, ground, bank)
    yield Solid("yard:terrain", Part.DETAIL, terrain, lit("#b2c88a", mode), material="terrain")
    for f in clearance.paving(site.paving(yard, mode)):
        if not f.shape.area:
            continue
        if cover := site.carport(f, yard):
            yield from _shelter(cover, yard, ground, mode, style)
        if _can_shelter(f, bank):
            yield from _shelter(f, yard, ground, mode, style)
            continue
        yield Solid(
            f.name,
            Part.DETAIL,
            _paved(f, ground, bank),
            lit(f.color, mode),
            material=f.kind if f.kind == "light" else f.material,
            category=f.kind,
        )
    for segment, f in site.fences(yard):
        if f.shape.area:
            yield from _fence(f, segment, ground, bank, mode)
    for tree in yard.site.trees:
        yield from _tree(tree, ground, mode)
    reserved = tuple(clearance.reserved())
    pads = tuple(planters.places(yard, bank, style, reserved))
    yield from _planters(pads, ground, style, mode)
    for name, material, color, faces in landscape.planting(
        yard, ground, bank, style, (*reserved, *pads)
    ):
        yield Solid(name, Part.DETAIL, faces, lit(color, mode), material=material)


def _planters(pads, ground, style, mode):
    for i, pad in enumerate(pads):
        for kind, material, color, faces in planters.bodies(pad, ground, style):
            yield Solid(
                f"yard:planter:{i}:{kind}",
                Part.DETAIL,
                faces,
                lit(color, mode),
                material=material,
                category=DecorElementKind.EQUIPMENT,
                catalog_item_id=173,
            )


def _stack(stack, data):
    p = stack.center_xy_m

    planes = [
        (normal, shapely.Polygon(tri))
        for normal, faces in roof.groups(data.roof_triangles)
        for tri in faces
    ]
    for layer in architecture.chimney(stack, p.x, stack.width_m):

        def point(x, z, d, kind=layer.kind):
            y = p.y + d
            if kind in ("stack", "flashing"):
                levels = [
                    (k - nx * x - ny * y) / nz
                    for (nx, ny, nz, k), shape in planes
                    if nz and shapely.intersects_xy(shape, x, y)
                ]
                if levels:
                    base = max(levels)
                    if kind == "flashing":
                        z = base + (-0.035 if z < stack.base_z_m else 0.13)
                    elif z == stack.base_z_m:
                        z = min(z, base) - 0.02
            return x, y, z

        solid = _extrude(layer, point, data, "roof")
        name = layer.name if data.details or data.yard else layer.name.removeprefix("stack:")
        yield replace(solid, name=name, kind=Part.STACK)


def _shell(views, data, ground):
    joints = {j.branch: j for j in abutment.junctions(data.plan)}
    for view in views:
        local = data
        if view.segment.wing_id in joints:
            joint = joints[view.segment.wing_id]
            panels = tuple(t for t in data.roof_triangles if joint.outside(t))
            local = data.model_copy(update={"roof_triangles": panels})
        yield from _wall(view, local, _joint(view, views), ground)
    for joint in joints.values():
        view = joint.view
        shape = joint.surface(data.roof_triangles)
        key = view.record.wall_id
        main = [v for v in views if v.segment.wing_id == view.segment.wing_id]
        point = _joint(view, main)
        skin = joint.skin(data)
        color = skin.color if skin else next(architecture.finishes(view, data)).color
        faces = roof_dormers.prism(shape, point, data.wall_thickness_m)
        yield Solid(
            "wall:" + key,
            Part.WALL,
            faces,
            lit(color, data.lighting_mode),
            material=MaterialKind.PLASTER,
            layer="wall",
        )
        if skin:
            finish = replace(skin, name="finish:" + key, shape=shape)
            yield _extrude(finish, point, data, "wall")


def solids(views: list[Elevation], sheet: FacadeSheet, data: ExportInputs) -> list[Solid]:
    ground = None
    if data.yard:
        anchor = views[0].point(*views[0].traces.plinth[0])
        ground = _ground(data.yard, anchor)
    walls = _shell(views, data, ground)
    parts = list(roof_contact.fitted(walls, data))
    panels, features = roof.assembly(data)
    for _, layer, faces in features:
        color = lit(layer.color, data.lighting_mode)
        parts.append(
            Solid(
                layer.name,
                Part.DETAIL,
                faces,
                color,
                material=layer.material,
                layer="roof",
                category=layer.kind,
            )
        )
    material = data.details.roof_material if data.details else MaterialKind.STANDING_SEAM
    for i, (normal, faces) in enumerate(panels):
        color = lit(roof.surface(data.details, normal), data.lighting_mode)
        parts.append(
            Solid(f"roof:main:{i}", Part.ROOF, tuple(faces), color, material=material, layer="roof")
        )
    edge = roof.edging(data.roof_triangles, panels)
    if edge:
        parts.append(
            Solid(
                "roof:edge:0",
                Part.DETAIL,
                edge,
                lit(METAL, data.lighting_mode),
                material=MaterialKind.METAL_PANEL,
                layer="roof",
            )
        )
    for stack in architecture.stacks(sheet, data):
        parts.extend(_stack(stack, data))
    if data.yard and ground is not None:
        yard_parts = _site(views, data, ground)
        parts.extend(replace(p, layer="yard") for p in yard_parts)
    return parts
