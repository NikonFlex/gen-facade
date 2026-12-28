"""Настил и заполнение ограждений в координатах пристройки."""

from math import ceil

from shapely import Polygon, box, union_all

from lume.cad.layers import Layer
from lume.cad.palette import GLASS, METAL, WOOD, shade
from lume.contracts import MaterialKind
from lume.contracts.detailing import RailingKind


def passage(a, opening=None):
    """Единые края марша и разрыва поручня. Площадка привязана к оси двери."""
    half = a.width_m / 2
    axis = a.offset_m + half
    radius = half * 0.52
    if opening is not None:
        radius = min(half * 0.9, max(radius, opening.width_m / 2))
    return axis - radius, axis + radius


def platform(a, key, color):
    x, y, w, p = a.offset_m, a.floor_z_m, a.width_m, a.depth_m
    timber = a.railing_kind in (RailingKind.CARVED_FLAT, RailingKind.WOOD_BALUSTERS)
    pitch = 0.145 if timber else 0.60
    n = max(1, round(w / pitch))
    gap = min(0.004, w / (4 * n))
    bottom = y - (0.03 if timber else 0.015)
    base = MaterialKind.TIMBER_CLADDING if timber else MaterialKind.CONCRETE
    yield Layer(key, a.kind, box(x, y - 0.15, x + w, bottom), shade(color, 0.84), p, p, base)
    # Крайние доски идут без шва под башмаками стоек и боковыми перилами.
    seat = 0.32 if a.column_count else 0.07
    cuts = [x + w * i / n for i in range(1, n) if seat <= w * i / n <= w - seat]
    pieces = [
        box(left, bottom, right, y)
        for left, right in zip(
            [x, *[s + gap for s in cuts]], [*[s - gap for s in cuts], x + w], strict=True
        )
    ]
    material = base if timber else MaterialKind.NATURAL_STONE
    finish = WOOD if timber else "#c1b6a5"
    yield Layer(key + ":deck", a.kind, union_all(pieces), finish, p, p, material)


def _diamond(s, z, dx, dz):
    return Polygon([(s - dx, z), (s, z + dz), (s + dx, z), (s, z - dz)])


def _pattern(k, x, end, y, h):
    """Кованый ромб, резная доска с просветом или точёная балясина."""
    iron = k is RailingKind.WROUGHT_IRON
    cut = k is RailingKind.CARVED_FLAT
    n = max(1, ceil((end - x) / (0.20 if iron or cut else 0.15)))
    step = (end - x) / n
    middle = y + h * 0.51
    for i in range(n):
        s = x + (i + 0.5) * step
        r = step * (0.39 if cut else 0.20)
        if iron:
            outer = _diamond(s, middle, step * 0.44, h * 0.26)
            yield outer - _diamond(s, middle, step * 0.34, h * 0.20)
            yield box(s - step * 0.06, y, s + step * 0.06, middle - h * 0.23)
            yield box(s - step * 0.06, middle + h * 0.23, s + step * 0.06, y + h)
        elif cut:
            yield box(s - r, y, s + r, y + h) - _diamond(s, middle, r * 0.62, h * 0.25)
        else:
            profile = [
                (0, 1),
                (0.14, 1),
                (0.28, 0.63),
                (0.51, 1.4),
                (0.74, 0.67),
                (0.85, 1),
                (1, 1),
            ]
            yield Polygon(
                [(s - r * w, y + f * h) for f, w in profile]
                + [(s + r * w, y + f * h) for f, w in reversed(profile)]
            )


def rail(a, key, color, opening=None):
    x, y, w, h = a.offset_m, a.floor_z_m, a.width_m, a.railing_height_m
    k = a.railing_kind
    left, right = passage(a, opening)
    spans = [(x, left), (right, x + w)] if a.step_count else [(x, x + w)]
    for i, (start, end) in enumerate(spans):
        name = f"{key}:rail:{i}"
        cap = box(start, y + h * 0.94, end, y + h)
        if k in (RailingKind.GLASS_PARAPET, RailingKind.SOLID_PARAPET):
            glass = k is RailingKind.GLASS_PARAPET
            mat = MaterialKind.GLASS if glass else MaterialKind.CONCRETE
            yield Layer(
                name + ":panel",
                k,
                box(start, y, end, y + 0.94 * h),
                GLASS if glass else color,
                a.depth_m,
                0.05,
                mat,
            )
            yield Layer(
                name,
                k,
                cap,
                METAL if glass else shade(color, 1.15),
                a.depth_m,
                0.07,
                MaterialKind.METAL_PANEL if glass else MaterialKind.NATURAL_STONE,
            )
        else:
            iron = k is RailingKind.WROUGHT_IRON
            bottom = box(start, y, end, y + 0.055 * h)
            shape = union_all([cap, bottom, *_pattern(k, start, end, y, h)])
            mat = MaterialKind.METAL_PANEL if iron else MaterialKind.TIMBER_CLADDING
            yield Layer(name, k, shape, METAL if iron else color, a.depth_m, 0.07, mat)
