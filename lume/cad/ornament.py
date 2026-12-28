"""Рельеф стен и пристроек, размеры в метрах."""

from shapely import Point, Polygon, box, union_all

from lume.cad import roof_dormers
from lume.cad.layers import PAVING_DEPTH, Layer, polygon
from lume.cad.palette import GLASS, LIGHT, METAL, shade, srgb
from lume.contracts.detailing import AttachedKind, ColumnKind, DecorElementKind, RailingKind
from lume.contracts.enums import MaterialKind, RoofKind
from lume.geometry.terrain import TREAD_M

DECKS = (AttachedKind.PORCH, AttachedKind.VERANDA, AttachedKind.TERRACE_DECK)


def ornament(item):
    if item.catalog_item_id == 124:
        return
    key = "decor:" + item.decor_id
    shape = polygon(item.polygon_m)
    x, y, u, v = shape.bounds
    color = srgb(item.color)
    p = item.projection_m
    kind = item.kind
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
    for i in range(a.column_count):
        s = x + 0.14 + (a.width_m - 0.28) * i / max(1, a.column_count - 1)
        b = r * 1.7 if k is ColumnKind.TAPERED_PIER else r
        form = Polygon([(s - b, y), (s + b, y), (s + r, z), (s - r, z)])
        name = f"{key}:column:{i}"
        yield Layer(name, k, form, color, a.depth_m, 2 * b)
        if k is ColumnKind.CLASSICAL_ORDER:
            for j, t in enumerate((y, z - 0.12)):
                yield Layer(
                    f"{name}:{j}",
                    "order",
                    box(s - 0.14, t, s + 0.14, t + 0.12),
                    color,
                    a.depth_m + 0.05,
                    0.28,
                )
        if k is ColumnKind.ROUND_LOG:
            yield Layer(
                name + ":glint",
                "glint",
                box(s, y, s + 0.04, z),
                shade(color, 1.22),
                a.depth_m + 0.01,
                0.01,
            )


def rail(a, key, color):
    x, y = a.offset_m, a.floor_z_m
    w, h = a.width_m, a.railing_height_m
    k = a.railing_kind
    spans = [(x, x + w * 0.25), (x + 0.75 * w, x + w)] if a.step_count else [(x, x + w)]
    for i, (lft, end) in enumerate(spans):
        name = f"{key}:rail:{i}"
        top = box(lft, y + h - 0.06, end, y + h)
        if k in (RailingKind.GLASS_PARAPET, RailingKind.SOLID_PARAPET):
            fill = GLASS if k is RailingKind.GLASS_PARAPET else color
            material = (
                MaterialKind.GLASS if k is RailingKind.GLASS_PARAPET else MaterialKind.CONCRETE
            )
            yield Layer(
                name + ":panel", k, box(lft, y, end, y + h), fill, a.depth_m, 0.05, material
            )
        else:
            r = 0.012 if k is RailingKind.WROUGHT_IRON else 0.035
            gap = 0.16 if k is RailingKind.CARVED_FLAT else 0.13
            bars = [
                box(lft + j * gap, y, lft + j * gap + 2 * r, y + h)
                for j in range(int((end - lft - 2 * r) / gap) + 1)
            ]
            top = union_all([top, *bars])
        yield Layer(name, k, top, color, a.depth_m + 0.02, 0.07)


def _returns(a, key, trim):
    # Повернуть тот же рисунок ограждения от переднего края до стены.
    side = a.model_copy(update=dict(offset_m=0, width_m=a.depth_m - 0.05, step_count=0))
    for i, x in enumerate((a.offset_m, a.offset_m + a.width_m - 0.07)):

        def point(s, z, d, left=x):
            return left + d, z, -s

        for layer in rail(side, f"{key}:side:{i}", trim):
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


def steps(a, key, color, grade, surface):
    left = a.offset_m + a.width_m * 0.24
    right = a.offset_m + a.width_m * 0.76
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


def attached(a, ground, night, style=None, surface=None):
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
        yield Layer(key, k, box(x, y - 0.15, x + w, y), color, p, p)
    if k in (AttachedKind.PORCH, AttachedKind.CANOPY, AttachedKind.VERANDA):
        yield from _beam(a, key, trim, style)
    if a.column_kind is not ColumnKind.NONE:
        yield from columns(a, key, trim)
    if a.railing_kind is not RailingKind.NONE and a.railing_height_m:
        yield from rail(a, key, trim)
        if (k is AttachedKind.BALCONY or k in DECKS) and a.depth_m > 0.10:
            yield from _returns(a, key, trim)
    if a.step_count:
        yield from steps(a, key, color, ground, surface)
    if night:
        yield Layer(
            key + ":light", "light", box(x, y - 0.08, x + w, y - 0.05), LIGHT, p + 0.01, 0.02
        )
