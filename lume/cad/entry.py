"""Оборудование на простенках входа в локальной системе стены."""

from shapely import Point, Polygon, box

from lume.cad.layers import Layer
from lume.cad.palette import GLASS, LIGHT, METAL
from lume.contracts.enums import MaterialKind

_BRASS = "#c59d62"
_ENAMEL = "#303941"


def equipment(item, key, shape, night):
    x, y, u, v = shape.bounds
    mid = (x + u) / 2
    p = item.projection_m

    def metal(suffix, section, color, start, end):
        return Layer(key + suffix, item.kind, section, color, end, end - start, item.material)

    if item.catalog_item_id == 72:
        # Реальный проём до внутренней тёмной пластины за откидной крышкой.
        slot = box(x + 0.035, v - 0.078, u - 0.035, v - 0.055)
        yield metal("", shape - slot, _ENAMEL, 0, p - 0.02)
        yield metal(":slot", slot, "#14191b", 0, p - 0.045)
        yield metal(":lid", box(x, v - 0.055, u, v), METAL, p - 0.02, p)
        lock = Point(mid, y + 0.05).buffer(0.013, quad_segs=5)
        yield metal(":lock", lock, _BRASS, p - 0.02, p - 0.012)
    elif item.catalog_item_id == 73:
        yield metal("", shape, _ENAMEL, 0, p - 0.012)
        for label, h, color in ((":camera", v - 0.043, "#11181c"), (":bell", y + 0.045, _BRASS)):
            yield metal(label, Point(mid, h).buffer(0.022, quad_segs=6), color, p - 0.012, p)
        for i in range(3):
            z = y + 0.089 + i * 0.01
            yield metal(
                f":grille:{i}", box(x + 0.02, z, u - 0.02, z + 0.004), METAL, p - 0.012, p - 0.008
            )
    else:
        yield from _lantern(key, shape, metal, night)


def _lantern(key, shape, metal, night):
    x, y, u, v = shape.bounds
    mid = (x + u) / 2
    mount = box(mid - 0.041, y + 0.07, mid + 0.041, v - 0.1)
    yield metal("", mount, _ENAMEL, 0, 0.035)
    arm = box(mid - 0.018, y + 0.12, mid + 0.018, y + 0.16)
    yield metal(":arm", arm, _ENAMEL, 0.035, 0.065)
    cap = Polygon([(x, v - 0.07), (mid, v), (u, v - 0.07)])
    yield metal(":hood", cap, _ENAMEL, 0.055, 0.205)
    case = box(x + 0.02, y, u - 0.02, v - 0.07)
    pane = case.buffer(-0.014, join_style="mitre")
    yield metal(":case", case - pane, _ENAMEL, 0.065, 0.195)
    yield Layer(
        key + ":diffuser",
        "light" if night else "glass",
        pane,
        LIGHT if night else GLASS,
        0.181,
        0.116,
        MaterialKind.GLASS,
    )


def plate(item, key, shape):
    from lume.cad.numerals import lettering

    p = item.projection_m
    inner = shape.buffer(-0.006, join_style="mitre")
    yield Layer(key, item.kind, shape, _ENAMEL, p - 0.009, p - 0.009, item.material)
    rim = inner - inner.buffer(-0.003, join_style="mitre")
    yield Layer(key + ":rim", item.kind, rim, _BRASS, p - 0.006, 0.003, item.material)
    digits = lettering(item.house_number, shape.bounds)
    yield Layer(
        key + ":digits",
        item.kind,
        digits,
        "#ffe9ba",
        p,
        0.009,
        item.material,
        attrs={"data-house-number": str(item.house_number)},
    )
