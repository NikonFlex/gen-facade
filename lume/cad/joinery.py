"""Одна геометрия проёма для стены, заполнения и обрамления."""

from math import atan, cos, pi, sin

from shapely import LineString, Point, Polygon, box, union_all

from lume.cad import roof_dormers
from lume.cad.layers import Layer, texture
from lume.cad.model import Lighting
from lume.cad.palette import GLASS, LIGHT, WOOD, shade, srgb
from lume.contracts.detailing import DoorKind, PedimentKind, ShutterKind, TrimKind
from lume.contracts.enums import MaterialKind, OpeningShape
from lume.geometry.joinery import FRAME_PROJECTION_M, SILL_EXTENSION_M


def arch(x, u, v, rise):
    half = (u - x) / 2
    radius = (half**2 + rise**2) / (2 * rise)
    angle = 2 * atan(rise / half)
    return [
        ((x + u) / 2 + radius * sin(angle * i / 16), v - radius + radius * cos(angle * i / 16))
        for i in range(16, -17, -1)
    ]


def contour(h, d):
    x, y = h.offset_m, h.sill_m
    w, t = h.width_m, h.height_m
    u, v = x + w, y + t
    kind = d.shape if d else OpeningShape.RECTANGULAR
    if d and d.head_profile_m:
        return Polygon([(x, y), (u, y), *((p.x, p.y) for p in reversed(d.head_profile_m))])
    if kind in (OpeningShape.ROUND, OpeningShape.OVAL):
        a, b = (min(w, t) / 2,) * 2 if kind is OpeningShape.ROUND else (w / 2, t / 2)
        return Polygon(
            [
                (x + w / 2 + a * cos(i * pi / 32), y + t / 2 + b * sin(i * pi / 32))
                for i in range(64)
            ]
        )
    if kind is OpeningShape.TRIANGULAR:
        return Polygon([(x, y), (u, y), (x + w / 2, v)])
    if kind is OpeningShape.TRAPEZOID:
        return Polygon([(x, y), (u, y), (u - w * 0.22, v), (x + w * 0.22, v)])
    if kind in (OpeningShape.ARCHED, OpeningShape.SEGMENTAL):
        rise = min(w / 2, t) if kind is OpeningShape.ARCHED else min(0.23 * w, t)
        return Polygon([(x, y), (u, y), *arch(x, u, v, rise)])
    return box(x, y, u, v)


def bars(glass, d):
    x, y, u, v = glass.bounds
    n = d.sash_count if d else 2
    cols, rows = (d.muntin_cols * n, d.muntin_rows) if d else (2, 3)
    for i in range(1, cols):
        s = x + i * (u - x) / cols
        r = 0.022 if i * n % cols == 0 else 0.009
        yield box(s - r, y, s + r, v)
    for j in range(1, rows):
        z = y + j * (v - y) / rows
        yield box(x, z - 0.009, u, z + 0.009)


def glazing(name, glass, d, color):
    x, y, u, v = glass.bounds
    grid = union_all(list(bars(glass, d))).intersection(glass)
    yield Layer(name + ":muntins", "muntin", grid, color, -0.015, 0.035)
    for i, f in enumerate((0.18, 0.27)):
        a = x + f * (u - x)
        line = LineString([(a, y), (a + 0.36 * (u - x), v)])
        yield Layer(
            f"{name}:shine:{i}",
            "reflection",
            line.buffer(0.009, cap_style="flat") & glass,
            "#e7f4f4",
            -0.04,
            0.006,
        )


def lights(name, inner, d, glass):
    x, y, u, v = inner.bounds
    if d.has_transom:
        z = v - (v - y) * 0.22
        yield Layer(
            name + ":transom",
            "transom",
            inner & box(x, z, u, v),
            glass,
            -0.02,
            0.04,
            MaterialKind.GLASS,
        )
    if d.has_sidelights:
        for i, s in enumerate((x, u - (u - x) * 0.16)):
            shape = inner & box(s, y, s + (u - x) * 0.16, v)
            yield Layer(
                f"{name}:side:{i}", "sidelight", shape, glass, -0.02, 0.04, MaterialKind.GLASS
            )


def flush_exit(kind, sill):
    return sill == 0 and kind in (DoorKind.GARAGE_GATE, DoorKind.SERVICE_SIDE)


def leaf(name, inner, kind, color):
    x, y, u, v = inner.bounds
    cols = 2 if kind is DoorKind.DOUBLE_PORTAL else 1
    rows = 6 if kind is DoorKind.GARAGE_GATE else (1 if kind is DoorKind.SERVICE_SIDE else 2)
    w, h = (u - x) / cols, (v - y) / rows
    for i in range(cols):
        for j in range(rows):
            panel = box(x + i * w, y + j * h, x + (i + 1) * w, y + (j + 1) * h).buffer(-0.035)
            yield Layer(
                f"{name}:panel:{i}:{j}", kind, panel & inner, shade(color, 1.15), -0.025, 0.03
            )
    yield from hardware(name, inner, w, flush_exit(kind, y))


def hardware(name, inner, w, flush=False):
    x, y, u, v = inner.bounds
    end = x + w - min(w * 0.06, 0.04)
    handle = box(end - min(w * 0.22, 0.21), y + 0.44 * (v - y), end, y + 0.44 * (v - y) + 0.045)
    yield Layer(name + ":handle", "handle", handle, "#e2bc73", 0.025, 0.08)
    if not flush:
        yield Layer(name + ":threshold", "threshold", box(x, y - 0.07, u, y), "#a49d90", 0.1, 0.12)


def shutters(name, cut, d):
    x, y, u, v = cut.bounds
    w = d.shutter_leaf_width_m
    kind = d.shutter_kind
    color = srgb(d.shutter_color)
    for i, s in enumerate((x - w - d.casing_width_m, u + d.casing_width_m)):
        key = f"{name}:shutter:{i}"
        yield Layer(key, kind, box(s, y, s + w, v), color, 0.09, 0.07)
        count = round((v - y) / 0.08) if kind is ShutterKind.LOUVERED else 2
        for j in range(max(1, count)):
            h = (v - y) / max(1, count)
            inset = box(s + 0.025, y + j * h + 0.012, s + w - 0.025, y + (j + 1) * h - 0.012)
            if kind is ShutterKind.BOARD_BATTEN:
                inset = box(
                    s, y + (0.2 + j * 0.55) * (v - y), s + w, y + (0.2 + j * 0.55) * (v - y) + 0.08
                )
            yield Layer(f"{key}:{j}", "panel", inset, shade(color, 0.81), 0.11, 0.02)


def crown(name, cut, d):
    x, _, u, v = cut.bounds
    h = d.pediment_rise_m
    v += d.casing_width_m
    x, u = x - 0.15, u + 0.15
    a = (x + u) / 2
    k = d.pediment_kind
    color = srgb(d.trim_color)
    shape = box(x, v, u, v + h * 0.45)
    if k is PedimentKind.TRIANGULAR:
        shape = Polygon([(x, v), (u, v), (a, v + h)])
    if k is PedimentKind.SEGMENTAL_ARCH:
        shape = Polygon(arch(x, u, v + h, h))
    yield Layer(name + ":pediment", k, shape, color, 0.14, 0.14)
    if k is PedimentKind.KEYSTONE_LINTEL:
        stone = Polygon(
            [(a - 0.06, v - 0.06), (a + 0.06, v - 0.06), (a + 0.12, v + h), (a - 0.12, v + h)]
        )
        yield Layer(name + ":key", "keystone", stone, shade(color, 0.86), 0.18, 0.04)


def surround(name, cut, d):
    x, y, u, v = cut.bounds
    k, c, w = d.trim_kind, srgb(d.trim_color), d.casing_width_m
    if k is not TrimKind.NONE:
        outer = cut.buffer(w, join_style="mitre")
        # Продлеваем вырез книзу, чтобы вернуть наличник только по бокам и сверху.
        if flush_exit(d.door_kind, y):
            cut = cut | box(x, y - w, u, y + w)
        m = {
            TrimKind.BRICK_SURROUND: MaterialKind.BRICK,
            TrimKind.STONE_ARCHITRAVE: MaterialKind.NATURAL_STONE,
        }
        mat = m[k] if k in m else MaterialKind.TIMBER_CLADDING
        yield Layer(
            name + ":trim", k, outer - cut, c, 0.065, 0.065, mat, texture(mat) if k in m else None
        )
        if k in (TrimKind.WIDE_MOLDED, TrimKind.CARVED_WOOD):
            bead = outer - outer.buffer(-0.026)
            if flush_exit(d.door_kind, y):
                bead = bead - cut
            yield Layer(name + ":bead", "molding", bead, shade(c, 0.78), 0.09, 0.025)
        if k is TrimKind.CARVED_WOOD:
            crest = union_all(
                [Point(x + (u - x) * i / 10, v + w).buffer(0.064, quad_segs=3) for i in range(11)]
            )
            yield Layer(name + ":crest", "crest", crest, c, 0.1, 0.1)
    if d.sill_thickness_m:
        sill = box(x - w - SILL_EXTENSION_M, y - d.sill_thickness_m, u + w + SILL_EXTENSION_M, y)

        # Десятипроцентный уклон к улице. Задняя кромка входит в откос на 20 мм.
        def point(s, z, depth):
            return s, z + 0.10 * (depth - d.sill_projection_m - 0.02), depth - d.sill_projection_m

        faces = roof_dormers.prism(sill, point, d.sill_projection_m + 0.02)
        shape = roof_dormers.projection(faces, lambda p: p[:2])
        yield roof_dormers.Folded(
            name + ":sill",
            "sill",
            shape,
            c,
            d.sill_projection_m,
            d.sill_projection_m + 0.02,
            MaterialKind.METAL_PANEL,
            faces=faces,
        )
    if d.shutter_kind is not ShutterKind.NONE:
        yield from shutters(name, cut, d)
    if d.pediment_kind is not PedimentKind.NONE:
        yield from crown(name, cut, d)


def glazed_leaf(name, inner, d, color, glass):
    x, y, u, v = inner.bounds
    pane = inner.buffer(-min(0.09, 0.16 * (u - x), 0.16 * (v - y)), join_style="mitre")
    yield Layer(name, "door", inner - pane, color, -0.015, 0.08)
    yield Layer(name + ":glass", "glass", pane, glass, -0.05, 0.045, MaterialKind.GLASS)
    yield from glazing(name, pane, d, color)
    yield from hardware(name, inner, u - x)


def filling(name, inner, d, color, glass, door):
    if not door:
        yield Layer(name, "glass", inner, glass, -0.05, 0.045, MaterialKind.GLASS)
        yield from glazing(name, inner, d, color)
        return
    kind = d.door_kind if d else DoorKind.MAIN_ENTRANCE
    if kind is DoorKind.TERRACE_GLASS:
        yield from glazed_leaf(name, inner, d, color, glass)
    else:
        yield Layer(name, "door", inner, color, -0.05, 0.045, MaterialKind.TIMBER_CLADDING)
        yield from leaf(name, inner, kind, color)


def _mounted(h, data):
    return (
        h.is_main_entrance
        and data.details
        and any(
            item.wall_id == h.wall_id and item.catalog_item_id in (133, 134, 135, 136)
            for item in data.details.decor_placements
        )
    )


def components(h, cut, d, data):
    name = "opening:" + h.opening_id
    color = srgb(d.frame_color) if d else WOOD
    door = h.opening_id in data.door_opening_ids
    glass = GLASS if data.lighting_mode == Lighting.DAY else LIGHT
    width = min(d.frame_width_m if d else 0.06, min(h.width_m, h.height_m) * 0.18)
    inner = cut.buffer(-width, join_style="mitre")
    if d and flush_exit(d.door_kind, h.sill_m):
        x, y, u, _ = inner.bounds
        inner = inner | (cut & box(x, h.sill_m, u, y))
    yield frame(h, cut, inner, color)
    yield from filling(name, inner, d, color, glass, door)
    if door and data.lighting_mode != Lighting.DAY and not _mounted(h, data):
        x, _, _, v = cut.bounds
        lamp = Point(x - 0.23, v - 0.28).buffer(0.086, quad_segs=4)
        yield Layer(name + ":lamp", "light", lamp, LIGHT, 0.12, 0.12)
    if d:
        yield from lights(name, inner, d, glass)
        yield from surround(name, cut, d)


def frame(h, cut, inner, color):
    name = "opening:" + h.opening_id
    return Layer(
        name + ":frame",
        "frame",
        cut - inner,
        color,
        FRAME_PROJECTION_M,
        0.12,
        attrs={"data-opening": h.opening_id},
    )
