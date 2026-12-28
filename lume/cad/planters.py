"""Наземные керамические вазоны вдоль входной дорожки."""

from math import cos, sin, tau

import shapely

from lume.cad import landscape
from lume.cad.layers import polygon
from lume.contracts import MaterialKind, YardZoneKind

_SIDES = 20
_RADIUS = 0.33


def places(yard, bank, style, reserved):
    if style not in (*landscape.FORMAL, *landscape.SOUTHERN):
        return
    if not any(f.kind is YardZoneKind.WICKET for f in yard.features):
        return
    free = landscape._free(yard, bank, reserved)
    _, front, _, _ = polygon(yard.house_footprint_m).bounds
    entry = landscape.entry_axis(yard)
    for sign in (-1, 1):
        for offset, distance in ((1.65, 2.2), (1.3, 3.2), (1.35, 3.8)):
            x, y = entry + sign * offset, front - distance
            pad = shapely.Point(x, y).buffer(_RADIUS)
            if free.covers(pad):
                yield pad
                break


def _ring(x, y, radius, elevation):
    for i in range(_SIDES):
        a = i * tau / _SIDES
        u, v = x + radius * cos(a), y + radius * sin(a)
        yield u, v, elevation(u, v)


def _pot(x, y, ground):
    # Нижний торец повторяет уклон. Верхний обод остаётся горизонтальным.
    z = ground(x, y)
    ring = list(_ring(x, y, 0.135, ground))
    for i in range(_SIDES):
        yield (x, y, z), ring[i], ring[i - 1]
    for r, h in (
        (0.15, 0.07),
        (0.214, 0.39),
        (0.236, 0.4),
        (0.236, 0.455),
        (0.19, 0.455),
        (0.19, 0.406),
    ):
        lower = ring
        ring = list(_ring(x, y, r, lambda u, v, level=z + h: level))
        for i in range(_SIDES):
            yield lower[i - 1], lower[i], ring[i]
            yield lower[i - 1], ring[i], ring[i - 1]
    for i in range(_SIDES):
        yield (x, y, z + 0.406), ring[i - 1], ring[i]


def bodies(pad, ground, style):
    x, y = pad.centroid.coords[0]
    z = ground(x, y)
    formal = style in landscape.FORMAL
    material = MaterialKind.CERAMIC_TILE
    yield "pot", material, "#967459" if formal else "#b6633e", tuple(_pot(x, y, ground))
    rng = landscape.seeded(f"planter/{style}/{x:.3f}/{y:.3f}")
    earth = landscape._body((x, y, z + 0.406), (0.189, 0.189, 0.022), ((0, 1), (1, 1)), rng, _SIDES)
    yield "earth", "terrain", "#584132", tuple(earth)
    trunk = landscape._body((x, y, z + 0.428), (0.032, 0.032, 0.14), ((0, 1), (1, 0.8)), rng)
    yield "stem", "wood", "#705242", tuple(trunk)
    crown = landscape._body(
        (x, y, z + 0.568),
        (0.26, 0.26, 0.52 if formal else 0.68),
        ((0, 0.26), (0.14, 0.73), (0.44, 1), (0.76, 0.83), (0.96, 0.4), (1, 0.18)),
        rng,
        12,
    )
    yield "leaves", "foliage", "#3b6439" if formal else "#758247", tuple(crown)
