"""Рельеф стен и пристроек, размеры в метрах."""

from shapely import Point, Polygon, box, union_all

from lume.cad import entry, porch, roof_dormers
from lume.cad.layers import PAVING_DEPTH, Layer, polygon
from lume.cad.palette import GLASS, LIGHT, METAL, shade, srgb
from lume.contracts.detailing import AttachedKind, ColumnKind, DecorElementKind, RailingKind
from lume.contracts.enums import MaterialKind, RoofKind
from lume.geometry.joinery import RAIL_CLEARANCE_M
from lume.geometry.terrain import TREAD_M

DECKS = (AttachedKind.PORCH, AttachedKind.VERANDA, AttachedKind.TERRACE_DECK)


def ornament(item, night=False):
    if item.catalog_item_id in (124, 132):
        return
    key = "decor:" + item.decor_id
    shape = polygon(item.polygon_m)
    x, y, u, v = shape.bounds
    color = srgb(item.color)
    p = item.projection_m
    kind = item.kind
    if item.catalog_item_id == 71 and item.house_number is not None:
        yield from entry.plate(item, key, shape)
        return
    if item.catalog_item_id in (72, 73, 133):
        yield from entry.equipment(item, key, shape, night)
        return
    if kind is DecorElementKind.LIGHT_FIXTURE:
        rim = min(u - x, v - y) * 0.14
        pane = shape.buffer(-rim, join_style="mitre")
        yield Layer(key, kind, shape - pane, METAL, p, p, item.material)
        yield Layer(
            key + ":glass",
            "light" if night else "glass",
            pane,
            LIGHT if night else GLASS,
            p - 0.005,
            p - 0.005,
            MaterialKind.GLASS,
        )
        return
    yield Layer(key, kind, shape, color, p, p, item.material)
    if kind is DecorElementKind.PILASTER:
        for i, z in enumerate((y, v - 0.15)):
            yield Layer(
                f"{key}:order:{i}",
                "order",
                box(x - 0.07, z, u + 0.07, z + 0.15),
                color,
                p + 0.04,
                p + 0.04,
            )
    if kind is DecorElementKind.QUOIN_RUST:
        n = max(1, round((v - y) / 0.28))
        h = (v - y) / n
        for i in range(n):
            block = box(x, y + i * h + 0.012, u + 0.085 * (i % 2), y + (i + 1) * h)
            yield Layer(
                f"{key}:{i}", "rust", block, shade(color, 1.12), p + 0.03, p + 0.03, item.material
            )
    yield from relief(item, key, shape, color)


def relief(item, key, shape, color):
    kind, p = item.kind, item.projection_m
    x, y, u, v = shape.bounds
    if kind in (DecorElementKind.FRIEZE_PANEL, DecorElementKind.FLOWER_BOX):
        flowers = kind is DecorElementKind.FLOWER_BOX
        dots = [
            Point(x + i * 0.16, v if flowers else (y + v) / 2).buffer(0.065, quad_segs=2)
            for i in range(1, max(2, int((u - x) / 0.16)))
        ]
        yield Layer(
            key + ":relief",
            "relief",
            union_all(dots),
            "#58805b" if flowers else shade(color, 0.67),
            p + 0.02,
            0.04,
        )


def columns(a, key, color):
    x, y = a.offset_m, a.floor_z_m
    k = a.column_kind
    r = 0.04 if k is ColumnKind.STEEL_POST else 0.09
    z = a.top_z_m - 0.13
    b = r * 1.7 if k is ColumnKind.TAPERED_PIER else r
    inset = max(b + 0.01, 0.14)
    for i in range(a.column_count):
        s = x + inset + (a.width_m - 2 * inset) * i / max(1, a.column_count - 1)
        name = f"{key}:column:{i}"
        if k is ColumnKind.ROUND_LOG:
            circle = Point(s, -a.depth_m + r).buffer(r, quad_segs=4)
            faces = roof_dormers.prism(circle, lambda u, d, t: (u, z - t, d), z - y)
            yield roof_dormers.Folded(
                name,
                k,
                box(s - r, y, s + r, z),
                color,
                a.depth_m,
                2 * r,
                MaterialKind.LOG,
                faces=faces,
            )
            continue
        form = Polygon([(s - b, y), (s + b, y), (s + r, z), (s - r, z)])
        mat = (
            MaterialKind.METAL_PANEL if k is ColumnKind.STEEL_POST else MaterialKind.TIMBER_CLADDING
        )
        if k in (ColumnKind.CLASSICAL_ORDER, ColumnKind.TAPERED_PIER):
            mat = MaterialKind.NATURAL_STONE
        yield Layer(name, k, form, color, a.depth_m, 2 * b, mat)
        if k is ColumnKind.CLASSICAL_ORDER:
            for j, t in enumerate((y, z - 0.12)):
                yield Layer(
                    f"{name}:{j}",
                    "order",
                    box(s - 0.14, t, s + 0.14, t + 0.12),
                    color,
                    a.depth_m,
                    0.28,
                    mat,
                )


def _returns(a, key, trim, windows):
    # Проверяем наружную грань отлива, обрамления и ставней до поворота перил.
    for i, x in enumerate((a.offset_m, a.offset_m + a.width_m - 0.07)):
        edge = box(x, a.floor_z_m, x + 0.07, a.floor_z_m + a.railing_height_m)
        fronts = [
            layer.front for layer in windows if layer.front > 0 and layer.shape.intersects(edge)
        ]
        start = max(fronts) + RAIL_CLEARANCE_M if fronts else 0
        length = a.depth_m - 0.05 - start
        if length <= 0:
            continue
        side = a.model_copy(update=dict(offset_m=start, width_m=length, step_count=0))

        def point(s, z, d, left=x):
            return left + d, z, -s

        for layer in porch.rail(side, f"{key}:side:{i}", trim):
            faces = roof_dormers.prism(layer.shape, point, layer.depth)
            shape = roof_dormers.projection(faces, lambda p: p[:2])
            yield roof_dormers.Folded(
                layer.name, layer.kind, shape, layer.color, material=layer.material, faces=faces
            )


def _beam(a, key, trim, style):
    x, w, t, p = a.offset_m, a.width_m, a.top_z_m, a.depth_m
    lid = box(x - 0.13, t - 0.13, x + w + 0.13, t)
    if a.roof_kind is RoofKind.FLAT:
        yield Layer(key + ":roof", a.kind, lid, METAL, p + 0.14, p + 0.14)
    else:
        name = key if a.kind is AttachedKind.CANOPY else key + ":beam"
        yield Layer(name, a.kind, lid, trim, p, 0.18)
        yield from roof_dormers.cover(a, key)
    if a.kind is AttachedKind.PORCH:
        yield from _porch_trim(a, key, style, trim)


def _porch_trim(a, key, style, trim):
    """Раскосы и торцы стропил внутри габарита козырька."""
    x, w, t, p = a.offset_m, a.width_m, a.top_z_m, a.depth_m
    if style in (4, 5, 6, 7, 8, 9, 10, 18, 19):
        for i in range(6):
            s = x + w * i / 5
            yield Layer(
                f"{key}:rafter:{i}",
                "rafter",
                box(s - 0.045, t - 0.13, s + 0.045, t - 0.025),
                shade(trim, 1.3),
                p + 0.13,
                0.18,
            )
    if style in (8, 9, 10, 19) and a.column_count == 2:
        for i, (s, d) in enumerate(((x + 0.14, 1), (x + w - 0.14, -1))):
            shape = Polygon(
                [(s, t - 0.60), (s, t - 0.47), (s + d * 0.35, t - 0.12), (s + d * 0.48, t - 0.12)]
            )
            yield Layer(f"{key}:brace:{i}", "brace", shape, trim, p - 0.02, 0.09)


def steps(a, key, color, grade, surface, opening):
    left, right = porch.passage(a, opening)
    end = a.depth_m + TREAD_M * a.step_count
    if surface is not None:
        grade = (
            max(surface(s, p) for s in (left, right) for p in (end - TREAD_M, end)) + PAVING_DEPTH
        )
    for i in range(a.step_count):
        z = a.floor_z_m - (a.floor_z_m - grade) * i / a.step_count
        tread = box(left, grade, right, z)
        yield Layer(
            f"{key}:step:{i}",
            "step",
            tread,
            shade(color, 1 - 0.025 * i),
            a.depth_m + TREAD_M * (i + 1),
            TREAD_M,
        )


def attached(a, ground, night, style=None, surface=None, opening=None, windows=()):
    key = "attached:" + a.volume_id
    x, y, w, p = a.offset_m, a.floor_z_m, a.width_m, a.depth_m
    color, trim = srgb(a.primary_color), srgb(a.trim_color)
    k = a.kind
    if k in roof_dormers.DORMERS:
        return
    if k in DECKS and ground < y - 0.15:
        inset = min(0.08, w / 4, p / 4)
        yield Layer(
            key + ":support",
            "support",
            box(x + inset, ground, x + w - inset, y - 0.15),
            shade(color, 0.64),
            p - inset,
            p - inset,
            MaterialKind.CONCRETE,
        )
    if k in DECKS or k is AttachedKind.BALCONY:
        yield from porch.platform(a, key, color)
    if k in (AttachedKind.PORCH, AttachedKind.CANOPY, AttachedKind.VERANDA):
        yield from _beam(a, key, trim, style)
    if a.column_kind is not ColumnKind.NONE:
        yield from columns(a, key, trim)
    if a.railing_kind is not RailingKind.NONE and a.railing_height_m:
        yield from porch.rail(a, key, trim, opening)
        if (k is AttachedKind.BALCONY or k in DECKS) and a.depth_m > 0.10:
            yield from _returns(a, key, trim, windows)
    if a.step_count:
        yield from steps(a, key, color, ground, surface, opening)
    if night:
        yield Layer(
            key + ":light", "light", box(x, y - 0.08, x + w, y - 0.05), LIGHT, p + 0.01, 0.02
        )
