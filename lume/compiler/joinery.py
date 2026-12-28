"""Размеры коробок и свободные места вокруг них."""

from math import ceil, floor

import shapely

from lume import contracts
from lume.compiler.layout import opening_box
from lume.contracts import DoorKind, PedimentKind, ShutterKind, TrimKind
from lume.contracts.detailing import FRAME_WIDTH_M, HEAD_SHAPES, PANE_MIN_M, head_shape
from lume.contracts.style_registry import SlotGeometryProbe
from lume.geometry.window_heads import head_profile

SHUTTERS = {
    45: ShutterKind.PANELED,
    46: ShutterKind.LOUVERED,
    47: ShutterKind.BOARD_BATTEN,
    48: ShutterKind.BOARD_BATTEN,
}
HOODS = {
    39: PedimentKind.TRIANGULAR,
    40: PedimentKind.SEGMENTAL_ARCH,
    41: PedimentKind.KEYSTONE_LINTEL,
}


def _door(w, o):
    explicit = w.recipe.options.door_kinds
    if o.opening_id in explicit:
        return explicit[o.opening_id]
    if o.is_main_entrance:
        double = w.rule.main_door_kind is DoorKind.DOUBLE_PORTAL or 61 in w.ids
        return DoorKind.DOUBLE_PORTAL if double and o.width_m >= 1.5 else DoorKind.MAIN_ENTRANCE
    if o.sill_m == 0 and o.height_m >= 1.85:
        return DoorKind.TERRACE_GLASS if o.width_m >= 1 else DoorKind.SERVICE_SIDE
    return None


def _gaps(w, o):
    x, y, r, t = opening_box(o).bounds
    edge = 0.36 if 8 in w.ids else 0.14 if 9 in w.ids else 0
    left, right = x - edge, w.width - r - edge
    floor = int(y / w.pitch) * w.pitch
    ceiling = floor + w.pitch - 0.14
    for other in w.openings:
        a, b, c, d = opening_box(other).bounds
        if b < t and d > y:
            left = min(left, (x - c) / 2) if c <= x else left
            right = min(right, (a - r) / 2) if a >= r else right
        if a < r and c > x:
            ceiling = min(ceiling, (b + t) / 2) if b >= t else ceiling
            floor = max(floor, (d + y) / 2) if d <= y else floor
    return max(0, left), max(0, right), max(0, ceiling - t), max(0, y - floor)


_SPANS = {61: 1.5, 62: 1.65, 70: 1.2}


def _probe(o, gaps, casing, n):
    lft, right, head, sill = gaps
    return SlotGeometryProbe(
        left_pier_m=lft,
        right_pier_m=right,
        required_shutter_m=min(1.2, o.width_m / 2) + casing,
        head_clearance_m=head,
        required_head_m=0.08 if n in (53, 67) else 0.25 + casing,
        sill_height_m=sill,
        required_sill_m=0.32 if n == 54 else 0.06,
        span_width_m=o.width_m,
        required_span_m=_SPANS[n] if n in _SPANS else 0.35,
    )


def _eligible(w, o, door, sizes):
    gaps, casing = sizes
    ids = range(59, 82) if door else range(22, 59)
    return {n for n in ids if n in w.ids and w.allow(n, o.opening_id, _probe(o, gaps, casing, n))}


def _parts(w, o, door):
    gaps = _gaps(w, o)
    casing = min(0.12 if 38 in w.ids else 0.085, *gaps[:3])
    ids = _eligible(w, o, door, (gaps, casing))
    trim = w.rule.trim_kind
    if 37 in ids or 69 in ids:
        trim = TrimKind.FLAT_CASING
    if 38 in ids or 70 in ids:
        trim = TrimKind.WIDE_MOLDED
    if casing < 0.035:
        trim = TrimKind.NONE
    if trim is TrimKind.NONE:
        casing = 0
    shutter = ShutterKind.NONE
    hood = PedimentKind.NONE
    if not door:
        shutter = _part(w, ids, SHUTTERS, w.rule.shutter_kind)
        hood = _part(w, ids, HOODS, w.rule.pediment_kind)
    return ids, casing, trim, shutter, hood, gaps[3]


def _part(w, ids, choices, preferred):
    candidates = sorted(choices.keys() & ids, key=lambda n: choices[n] is not preferred)
    chosen = w.choose(*candidates)
    if chosen:
        w.recipe.used.add(chosen)
        return (
            preferred
            if chosen == 41 and preferred is PedimentKind.STRAIGHT_HOOD
            else choices[chosen]
        )
    return type(preferred).NONE


def _record(w, d, ids):
    if d.door_kind is DoorKind.GARAGE_GATE and 175 in w.ids:
        w.recipe.used.add(175)
    if d.door_kind is DoorKind.DOUBLE_PORTAL:
        w.recipe.used.update(ids & {61})
    if d.has_sidelights:
        w.recipe.used.update(ids & {62})
    if d.has_transom:
        w.recipe.used.update(ids & {53, 67})
    if d.casing_width_m:
        w.recipe.used.update(
            ids & {38, 70} if d.trim_kind is TrimKind.WIDE_MOLDED else ids & {37, 69}
        )
    if d.sill_projection_m:
        w.recipe.used.update(sorted(ids & {42, 43, 44})[:1])
    if d.door_kind is DoorKind.MAIN_ENTRANCE:
        w.recipe.used.update(sorted(ids & {59, 60, 63, 64, 65})[:1])
    if d.muntin_cols * d.muntin_rows > 1:
        w.recipe.used.update(sorted(ids & {49, 50, 51})[:1])


def _grid(w):
    t = w.ctx.spec.texture
    return (
        min(8, max(1, t.muntin_cols or w.rule.texture.muntin_cols or 1)),
        min(8, max(1, t.muntin_rows or w.rule.texture.muntin_rows or 1)),
    )


def _detail(w, o, shape, door):
    ids, casing, trim, shutter, hood, sill = _parts(w, o, door)
    cols, rows = _grid(w)
    leaf = min(1.2, o.width_m / 2) if shutter is not ShutterKind.NONE else 0
    rise = 0.25 if hood is not PedimentKind.NONE else 0
    ledge = not door and sill >= 0.06
    profile = head_profile(w.gable, o) if shape in HEAD_SHAPES.values() and not door else ()
    d = contracts.OpeningDetail(
        opening_id=o.opening_id,
        wall_id=w.id,
        shape=shape,
        head_profile_m=profile if head_shape(profile) == shape else (),
        **_glazing(o, door, ids, (cols, rows)),
        frame_color=w.rule.frame_color,
        trim_kind=trim,
        casing_width_m=casing,
        sill_projection_m=0.11 if ledge else 0,
        sill_thickness_m=0.06 if ledge else 0,
        shutter_kind=shutter,
        shutter_leaf_width_m=leaf,
        pediment_kind=hood,
        pediment_rise_m=rise,
        trim_color=w.rule.trim_color,
        shutter_color=w.rule.shutter_color,
    )
    _record(w, d, ids)
    return d


def _glazing(o, door, ids, grid):
    cols, rows = grid
    sashes = 2 if door is DoorKind.DOUBLE_PORTAL else min(6, ceil(o.width_m / 0.88))
    if door is None:
        cols = min(cols, max(1, floor((o.width_m + 1e-8) / (sashes * PANE_MIN_M))))
        rows = min(rows, max(1, floor((o.height_m + 1e-8) / PANE_MIN_M)))
    return dict(
        is_door=door is not None,
        door_kind=door,
        sash_count=sashes,
        muntin_cols=cols,
        muntin_rows=rows,
        has_transom=o.height_m >= 2.3 and bool(ids & {53, 67}),
        has_sidelights=62 in ids,
        frame_width_m=min(FRAME_WIDTH_M, o.width_m / 5, o.height_m / 5),
    )


def joinery(w, shapes):
    for o in w.openings:
        d = _detail(w, o, shapes[o.opening_id], _door(w, o))
        w.details.append(d)
        _shape_items(w, o, d)
        x, y, r, t = opening_box(o).bounds
        margin = d.casing_width_m + d.shutter_leaf_width_m
        reserve = shapely.box(
            x - margin, y - d.sill_thickness_m, r + margin, t + d.casing_width_m + d.pediment_rise_m
        )
        w.occupied = w.occupied.union(reserve)


def _shape_items(w, o, d):
    shape = contracts.OpeningShape
    matches = {
        22: d.shape is shape.ARCHED,
        23: d.shape is shape.SEGMENTAL,
        24: d.shape is shape.ROUND,
        25: d.shape is shape.OVAL,
        26: d.shape is shape.TRAPEZOID,
        28: d.shape is shape.TRIANGULAR,
        29: o.sill_m >= w.height,
        30: o.sill_m == 0 and o.width_m >= 1.8,
    }
    w.recipe.used.update(
        n for n, match in matches.items() if match and n in w.ids and not d.is_door
    )
