"""Пристройки по осям дверей, локальные проекции кровли и стояки."""

from dataclasses import dataclass
from math import ceil

import shapely

from lume.compiler.ornament import place
from lume.contracts import (
    AttachedKind,
    AttachedVolume,
    ColumnKind,
    DecorElementKind,
    DoorKind,
    Point2D,
    RailingKind,
    RoofKind,
    RoofStackKind,
    StackPlacement3D,
)
from lume.geometry import SurfaceKind, joinery
from lume.geometry.joinery import FRAME_PROJECTION_M, RAIL_CLEARANCE_M, SILL_EXTENSION_M
from lume.geometry.terrain import TERRACE_RUN_M, TREAD_M


@dataclass(frozen=True)
class Span:
    center: float
    width: float
    floor: float
    height: float


def _supports(w, kind, span):
    column = (
        w.rule.porch_column_kind
        if kind in (AttachedKind.PORCH, AttachedKind.VERANDA)
        else ColumnKind.NONE
    )
    railing = (
        w.rule.porch_railing_kind
        if kind
        in (
            AttachedKind.PORCH,
            AttachedKind.VERANDA,
            AttachedKind.TERRACE_DECK,
            AttachedKind.BALCONY,
        )
        else RailingKind.NONE
    )
    if kind is AttachedKind.BALCONY:
        railing = RailingKind.GLASS_PARAPET if railing is RailingKind.NONE else railing
    steps = 0
    if kind in (AttachedKind.PORCH, AttachedKind.TERRACE_DECK, AttachedKind.VERANDA):
        steps = min(20, ceil((w.zero - w.profile.at(span.center)) / 0.18))
    return dict(
        column_kind=column,
        column_count=2 * int(column is not ColumnKind.NONE),
        railing_kind=railing,
        railing_height_m=float(railing is not RailingKind.NONE),
        step_count=steps,
    )


def _volume(w, anchor, span: Span | None, design):
    if span is None:
        return
    kind, n, roof, depth = design
    width = min(span.width, 2 * span.center, 2 * (w.width - span.center))
    supports = _supports(w, kind, span)
    if kind in (AttachedKind.TERRACE_DECK, AttachedKind.VERANDA):
        # В габарит террасы входят и ступени спуска к дорожке.
        depth = max(1.2, depth - TREAD_M * supports["step_count"])
    w.volumes.append(
        AttachedVolume(
            volume_id=f"{w.id}:{kind}:{len(w.volumes)}",
            catalog_item_id=n,
            wall_id=w.id,
            anchor_opening_id=anchor,
            kind=kind,
            offset_m=span.center - width / 2,
            width_m=width,
            depth_m=depth,
            floor_z_m=span.floor,
            top_z_m=span.floor + span.height,
            roof_kind=roof,
            primary_color=w.rule.palette.primary_color,
            trim_color=w.rule.trim_color,
            **supports,
        )
    )
    if n:
        w.recipe.used.add(n)


def _entrance(w):
    posts = w.rule.porch_column_kind
    if posts is ColumnKind.STEEL_POST:
        return RoofKind.FLAT, 1.30
    if w.roof.kind is RoofKind.HIP:
        return RoofKind.HIP, 1.65
    if w.roof.kind is RoofKind.GABLE and posts in (
        ColumnKind.ROUND_LOG,
        ColumnKind.CLASSICAL_ORDER,
    ):
        return RoofKind.GABLE, 1.75
    if posts is ColumnKind.TAPERED_PIER:
        return RoofKind.SHED, 1.8
    return RoofKind.SHED, 1.55


def _porch(w, o, pipes):
    center = o.offset_m + o.width_m / 2
    width = o.width_m + 1
    n = w.choose(78, 89, 90, 91, 92, 93, 87)
    roof_id = w.choose(75, 79, 80, 74, 76, 77)
    # top_z_m — верх балки, над которой CAD строит подъём 0,40 м.
    rise = 0.4
    top = min(o.height_m + 0.34, w.pitch - rise)
    pitched = top >= o.height_m + 0.13
    roof, depth = _entrance(w)
    if not pitched:
        roof, top = RoofKind.FLAT, min(w.pitch, o.height_m + 0.14)
    elif roof_id is not None:
        roof = RoofKind.FLAT
        kind = {75: RoofKind.GABLE, 80: RoofKind.HIP}
        cover = kind[roof_id] if roof_id in kind else RoofKind.SHED
        canopy = Span(center, width, top - 0.13, 0.13)
        _volume(w, o.opening_id, canopy, (AttachedKind.CANOPY, roof_id, cover, depth + 0.1))
        top -= canopy.height
    _volume(w, o.opening_id, Span(center, width, 0, top), (AttachedKind.PORCH, n, roof, depth))
    cross = entrance_gable(w, pipes, center)
    _volume(w, o.opening_id, cross, (AttachedKind.DORMER_GABLE, None, RoofKind.GABLE, 0.8))


def _terrace(w, o):
    n = w.choose(107, 98, 99, 100, 81)
    kind = AttachedKind.VERANDA if n == 107 else AttachedKind.TERRACE_DECK
    roof = RoofKind.FLAT
    if kind is AttachedKind.VERANDA and w.roof.rise_mm > 0:
        roof = RoofKind.SHED
        if 81 in w.ids:
            w.recipe.used.add(81)
    rise = 0.4 if roof is RoofKind.SHED else 0
    center = o.offset_m + o.width_m / 2 if o else w.width / 2
    span = Span(center, o.width_m + 2 if o else w.width * 0.7, 0, min(w.pitch - rise, 2.7))
    _volume(w, o.opening_id if o else None, span, (kind, n, roof, TERRACE_RUN_M))


def _corner_clearance(w, other, depth):
    """Место под отлив и раму у внутреннего прямого угла."""
    axis = other.axis
    if abs(w.axis.dx * axis.dx + w.axis.dy * axis.dy) > 1e-8:
        return 0
    reach = 0
    for hole, detail in zip(other.openings, other.details, strict=True):
        if (
            hole.sill_m - detail.sill_thickness_m > w.pitch + 1
            or hole.sill_m + hole.height_m < w.pitch
        ):
            continue
        _, inward = _project(w, *axis.xy(hole.offset_m + hole.width_m / 2))
        edge = -inward - hole.width_m / 2 - detail.casing_width_m - SILL_EXTENSION_M
        if inward < 0 and edge < depth:
            reach = max(reach, detail.sill_projection_m, FRAME_PROJECTION_M)
    return reach + RAIL_CLEARANCE_M if reach else 0


def _balcony(w, walls, upper, exits=()):
    center = upper.offset_m + upper.width_m / 2
    depth = 1.2 if exits else 0.32
    half = upper.width_m / 2 + 0.25
    if exits:
        half = max(1.5, half)
        for door in exits:
            if door != upper:
                gap = abs(center - door.offset_m - door.width_m / 2)
                pier = gap - (door.width_m + upper.width_m) / 2
                half = min(half, (upper.width_m + pier - RAIL_CLEARANCE_M) / 2)
    for other in walls:
        if w.axis.wall.start == other.axis.wall.end:
            half = min(half, center - _corner_clearance(w, other, depth))
        if w.axis.wall.end == other.axis.wall.start:
            half = min(half, w.width - center - _corner_clearance(w, other, depth))
    if half < upper.width_m / 2 + 0.1:
        return
    span = Span(center, 2 * half, w.pitch, 1.05)
    n = w.choose(106, 101, 105, 94)
    _volume(w, upper.opening_id, span, (AttachedKind.BALCONY, n, RoofKind.FLAT, depth))


def attachments(w, pipes):
    for o, d in zip(w.openings, w.details, strict=True):
        if o.is_main_entrance:
            _porch(w, o, pipes)
        elif d.door_kind is DoorKind.TERRACE_GLASS and o.sill_m == 0:
            _terrace(w, o)


def _upper_exits(w):
    return [
        o
        for o, d in zip(w.openings, w.details, strict=True)
        if d.door_kind in (DoorKind.TERRACE_GLASS, DoorKind.SERVICE_SIDE)
        and abs(o.sill_m - w.pitch) < 1e-6
    ]


def _window_rank(pair):
    wall, hole = pair
    return hole.width_m, -abs(2 * hole.offset_m + hole.width_m - wall.width)


def balconies(walls):
    upper = [w for w in walls if w.wing.full_storeys == 2]
    exits = [(w, _upper_exits(w)) for w in upper]
    if any(doors for _, doors in exits):
        for w, doors in exits:
            for door in doors:
                _balcony(w, walls, door, doors)
        return
    # Один акцент на дом, предпочтительно перед широким окном по оси фасада.
    windows = [
        (w, o)
        for w in upper
        if not w.main and w.rule.profile_id in (8, 10, 12, 21, 24)
        for o, d in zip(w.openings, w.details, strict=True)
        if not d.is_door and w.pitch <= o.sill_m < w.pitch + 1
    ]
    if windows:
        w, o = max(windows, key=_window_rank)
        _balcony(w, walls, o)


def _ridge(ctx):
    main = ctx.scene.roofs[0]
    points = [
        p
        for f in ctx.scene.surfaces
        if f.kind is SurfaceKind.ROOF and f.wing_id == main.wing_id
        for p in f.vertices_mm
    ]
    top = max(p[2] for p in points)
    ridge = [(x / 1000, y / 1000) for x, y, z in points if z == top]
    a, b = min(ridge), max(ridge)
    return a, b, top


def stacks(ctx, recipe):
    a, b, top = _ridge(ctx)
    bases = recipe.options.stack_bases
    result = []
    for j, s in enumerate(recipe.options.roof_stacks, 1):
        f = j / (len(recipe.options.roof_stacks) + 1)
        x, y = (u + (v - u) * f for u, v in zip(a, b, strict=True))
        z = top / 1000
        if s.stack_id in bases:
            x, y, z = bases[s.stack_id]
        result.append(
            StackPlacement3D(
                material=recipe.rule.plinth_material,
                color=recipe.rule.plinth_color,
                width_m=0.44,
                depth_m=0.44,
                height_above_roof_m=s.height_above_roof_m,
                base_z_m=z,
                center_xy_m=Point2D(x=x, y=y),
                kind=s.kind,
                stack_id=s.stack_id,
            )
        )
    stack_items = {
        114: any(s.kind is RoofStackKind.CHIMNEY for s in result),
        115: any(s.has_cap for s in result),
        128: any(s.kind is RoofStackKind.VENT_SHAFT for s in result),
    }
    recipe.used.update(n for n, placed in stack_items.items() if placed and n in recipe.evidence)
    return tuple(result)


def _project(w, x, y):
    dx = x - w.axis.wall.start.x
    dy = y - w.axis.wall.start.y
    return dx * w.axis.dx + dy * w.axis.dy, dy * w.axis.dx - dx * w.axis.dy


def _panels(w, pipes):
    blocked = shapely.union_all(
        [shapely.Point(*_project(w, s.center_xy_m.x, s.center_xy_m.y)).buffer(0.35) for s in pipes]
    )
    wing = (f for f in w.ctx.scene.surfaces if f.wing_id == w.wing.wing_id)
    for face in (f for f in wing if f.kind is SurfaceKind.ROOF):
        coords = [(*_project(w, x / 1000, y / 1000), z / 1000) for x, y, z in face.vertices_mm]
        _, d0, z0 = min(coords, key=lambda p: p[1])
        _, d1, z1 = max(coords, key=lambda p: p[1])
        grade = (z1 - z0) / (d1 - d0)
        eave = z0 - grade * d0
        # У торца высота меняется вдоль стены. С обратного ската вода уходит от неё.
        facing = grade > 0 or w.roof.kind is RoofKind.FLAT
        if not facing or any(abs(z - eave - grade * d) > 0.001 for _, d, z in coords):
            continue
        plane = shapely.Polygon([(s, d) for s, d, _ in coords])
        yield plane.buffer(-0.1).difference(blocked), eave, grade


def _roof_slot(w, planes, occupied, n):
    width = 1.2 if n in (125, 126) else 0.72
    # Сначала оси у середины стены, затем сдвиги в обе стороны.
    axes = sorted(range(1, int(w.width * 4)), key=lambda j: abs(j / 4 - w.width / 2))
    for plane, eave, grade in planes:
        front = joinery.LANTERN_INSET_M if n == 132 else max(0.25, plane.bounds[1] + 0.12)
        back = min(plane.bounds[3] - 0.05, front + (2.6 if n in (125, 126) else 0.95))
        if n == 132:
            back = front + joinery.LANTERN_DEPTH_M
        clearance = (back - front) * grade
        required = 0.9 if n in (125, 126) else 0.15 if n == 124 else 0
        for j in axes:
            a = j / 4 - width / 2
            foot = shapely.box(a, front, a + width, back)
            if a < 0.1 or a + width > w.width - 0.1 or foot.buffer(0.55).intersects(occupied):
                continue
            if clearance >= required and plane.covers(foot):
                return foot, eave + grade * front, eave + grade * back
    return None


def _roof_feature(w, n, slot):
    foot, bottom, top = slot
    a, front, b, back = foot.bounds
    if n in (125, 126):
        kind = AttachedKind.DORMER_GABLE if n == 125 else AttachedKind.DORMER_SHED
        roof = RoofKind.GABLE if n == 125 else RoofKind.SHED
        rise = 0.28 * (b - a) if n == 125 else 0.2
        span = Span((a + b) / 2, b - a, bottom, min(1.25, top - bottom - rise))
        _volume(w, None, span, (kind, n, roof, back - front))
    else:
        if n == 132:
            top = bottom + joinery.LANTERN_RISE_M
            # На развёртке низ короба за парапетом скрыт. В CAD короб опирается на кровлю.
            if 127 in w.ids:
                bottom += 0.15
        place(w, n, DecorElementKind.ROOF_WINDOW, shapely.box(a, bottom, b, top))


def rooftop(w, pipes):
    flat = w.roof.kind is RoofKind.FLAT
    if flat:
        place(
            w,
            127,
            DecorElementKind.EAVE_CORNICE,
            shapely.box(0, w.height, w.width, w.height + 0.15),
        )
    if w.wing.has_attic:
        w.structural(124)
        w.structural(126 if w.rule.profile_id in (8, 12) else 125)
    planes = list(_panels(w, pipes))
    occupied = shapely.union_all(
        [
            shapely.box(v.offset_m, 0, v.offset_m + v.width_m, v.depth_m + 0.15)
            for v in w.volumes
            if v.kind is AttachedKind.DORMER_GABLE
        ]
    )
    for n in (132,) if flat else (125, 126, 124):
        if n not in w.ids:
            continue
        slot = _roof_slot(w, planes, occupied, n)
        if slot is None:
            w.reject(n, w.id, "Нет свободной плоскости между свесом, коньком и трубами")
        else:
            _roof_feature(w, n, slot)
            occupied = occupied.union(slot[0])


def garden(walls):
    if any(
        v.kind in (AttachedKind.VERANDA, AttachedKind.TERRACE_DECK)
        for w in walls
        for v in w.volumes
    ):
        return
    candidates = [w for w in walls if not w.main and w.choose(98, 99, 100, 107, 81)]
    if candidates:
        front = next((w for w in walls if w.main), None)

        def rank(w):
            dot = w.axis.dx * front.axis.dx + w.axis.dy * front.axis.dy if front else 0
            return -dot, w.width

        _terrace(max(candidates, key=rank), None)


def entrance_gable(w, pipes, center):
    if w.rule.profile_id == 18 and w.roof.kind is not RoofKind.FLAT:
        half = min(center, w.width - center, 1.05)
        footprint = shapely.box(center - half, 0.15, center + half, 0.95)
        span = Span(center, 2 * half, w.height, min(1, w.roof.rise_mm / 1200))
        # На торце щипец уже задан поверхностью GABLE, №75 повторяет его над крыльцом.
        free = w.gable.area == 0 and any(p.covers(footprint) for p, _, _ in _panels(w, pipes))
        return span if free else None
    return None
