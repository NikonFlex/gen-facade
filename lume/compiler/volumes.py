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
from lume.geometry import SurfaceKind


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
    if kind is AttachedKind.PORCH:
        steps = min(20, ceil((w.zero - w.profile.at(span.center)) / 0.18))
    return dict(
        column_kind=column,
        column_count=2 * int(column is not ColumnKind.NONE),
        railing_kind=railing,
        railing_height_m=float(railing is not RailingKind.NONE),
        step_count=steps,
    )


def _volume(w, anchor, span, design):
    kind, n, roof, depth = design
    width = min(span.width, 2 * span.center, 2 * (w.width - span.center))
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
            **_supports(w, kind, span),
        )
    )
    if n:
        w.recipe.used.add(n)


def _porch(w, o, pipes):
    center = o.offset_m + o.width_m / 2
    width = o.width_m + 1
    top = o.height_m + 0.34
    n = w.choose(78, 89, 90, 91, 92, 93, 87)
    _volume(
        w, o.opening_id, Span(center, width, 0, top), (AttachedKind.PORCH, n, RoofKind.FLAT, 1.55)
    )
    cross = entrance_gable(w, pipes, center)
    if top <= w.pitch - 0.1:
        roof_id = w.choose(75, 79, 80, 74, 76, 77)
        roof = RoofKind.GABLE if roof_id == 75 else RoofKind.HIP if roof_id == 80 else RoofKind.SHED
        rise = min(0.54, w.pitch - top) if roof is RoofKind.GABLE else 0
        canopy = Span(center, width, top - 0.12, 0.12 + rise)
        design = (AttachedKind.CANOPY, roof_id, roof, 1.65)
        cross_design = (AttachedKind.DORMER_GABLE, None, RoofKind.GABLE, 0.8)
        for span, form in ((canopy, design), (cross, cross_design)):
            if span is not None:
                _volume(w, o.opening_id, span, form)


def _terrace(w, o):
    n = w.choose(107, 98, 99, 100, 81)
    kind = AttachedKind.VERANDA if n == 107 else AttachedKind.TERRACE_DECK
    roof = RoofKind.FLAT
    if 81 in w.ids and w.roof.kind is not RoofKind.FLAT:
        roof = RoofKind.SHED
        w.recipe.used.add(81)
    center = o.offset_m + o.width_m / 2 if o else w.width / 2
    span = Span(center, o.width_m + 2 if o else w.width * 0.7, 0, min(w.pitch, 2.7))
    _volume(w, o.opening_id if o else None, span, (kind, n, roof, 2.4))


def attachments(w, pipes):
    for o, d in zip(w.openings, w.details, strict=True):
        if o.is_main_entrance:
            _porch(w, o, pipes)
        elif d.door_kind is DoorKind.TERRACE_GLASS:
            _terrace(w, o)
    if w.wing.full_storeys == 2 and w.rule.profile_id in (8, 10, 12, 21, 24):
        upper = next((o for o in w.openings if o.sill_m >= w.pitch), None)
        if upper and not w.main:
            span = Span(upper.offset_m + upper.width_m / 2, 3, w.pitch, 1.05)
            n = w.choose(106, 101, 105, 94)
            _volume(w, upper.opening_id, span, (AttachedKind.BALCONY, n, RoofKind.FLAT, 1.2))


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
    from shapely.affinity import scale

    blocked = shapely.union_all(
        [shapely.Point(*_project(w, s.center_xy_m.x, s.center_xy_m.y)).buffer(0.35) for s in pipes]
    )
    for face in w.ctx.scene.surfaces:
        if face.kind is SurfaceKind.ROOF and face.wing_id == w.wing.wing_id:
            plane = shapely.Polygon(
                [_project(w, x / 1000, y / 1000) for x, y, z in face.vertices_mm]
            )
            sign = 1 if plane.centroid.y >= 0 else -1
            yield scale(plane.buffer(-0.1).difference(blocked), yfact=sign, origin=(0, 0))


def _roof_slot(w, planes, occupied, n):
    width = 1.2 if n in (125, 126) else 0.72
    for j in range(1, int(w.width * 4)):
        x = j / 4
        a, b = x - width / 2, x + width / 2
        footprint = shapely.box(a, 0.45, b, 1.25)
        if a < 0.1 or b > w.width - 0.1 or footprint.intersects(occupied):
            continue
        if any(p.covers(footprint) for p in planes):
            return footprint
    return None


def _roof_feature(w, n, foot):
    a, _, b, _ = foot.bounds
    height = w.height
    if n in (125, 126):
        kind = AttachedKind.DORMER_GABLE if n == 125 else AttachedKind.DORMER_SHED
        roof = RoofKind.GABLE if n == 125 else RoofKind.SHED
        span = Span((a + b) / 2, b - a, height + 0.25, min(1.25, w.roof.rise_mm / 1300))
        _volume(w, None, span, (kind, n, roof, 0.8))
    else:
        panel = shapely.box(a, height + 0.16, b, height + 0.65)
        place(w, n, DecorElementKind.FRIEZE_PANEL, panel)


def rooftop(w, pipes):
    flat = w.roof.kind is RoofKind.FLAT
    if flat:
        place(
            w,
            127,
            DecorElementKind.EAVE_CORNICE,
            shapely.box(0, w.height, w.width, w.height + 0.15),
        )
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
            occupied = occupied.union(slot)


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
        free = w.gable.area == 0 and any(p.covers(footprint) for p in _panels(w, pipes))
        return span if free else None
    return None
