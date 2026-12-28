"""Декоративная посадка в свободных зонах участка. Все размеры в метрах."""

from collections import defaultdict
from hashlib import sha256
from math import cos, sin, tau
from typing import NamedTuple

import shapely

from lume.cad.layers import polygon
from lume.cad.ornament import DECKS
from lume.cad.palette import shade
from lume.contracts import FoliageKind, YardZoneKind, make_rng
from lume.geometry.terrain import TREAD_M, WallAxis

MODERN_PROFILES = (1, 2, 3, 20)
WOODLAND = (4, 5, 6, 7, 8, 9, 10)
FORMAL = (11, 13, 14, 16, 17)
SOUTHERN = (21, 22, 23, 24)


class Garden(NamedTuple):
    leaf: str
    accent: str
    blossom: str
    spacing: float
    spire: bool


def _garden(style):
    if style in MODERN_PROFILES:
        return Garden("#536844", "#b25332", "#e7b553", 1.32, False)
    if style in WOODLAND:
        return Garden("#385d49", "#758f52", "#ede0ba", 1.03, True)
    if style in FORMAL:
        return Garden("#37603d", "#93a259", "#f7e5cd", 0.83, False)
    if style in SOUTHERN:
        return Garden("#536a39", "#8e995f", "#a58bbb", 0.95, True)
    return Garden("#496a3d", "#a59447", "#cb7273", 1.14, False)


def _body(center, radii, levels, rng, sides=7):
    """Замкнутый объём с нерегулярными горизонтальными сечениями."""
    x, y, z = center
    a, b, height = radii
    phase = rng.random() * tau
    ring = []
    for fraction, width in levels:
        previous = ring
        ring = []
        for i in range(sides):
            theta = phase + tau * i / sides
            r = width * rng.uniform(0.82, 1)
            ring.append((x + a * r * cos(theta), y + b * r * sin(theta), z + fraction * height))
        for i in range(sides):
            if previous:
                yield previous[i - 1], previous[i], ring[i]
                yield previous[i - 1], ring[i], ring[i - 1]
            else:
                yield (x, y, z), ring[i], ring[i - 1]
    for i in range(sides):
        yield ring[i - 1], ring[i], (x, y, z + height)


_ROUND = ((0.22, 0.85), (0.63, 1), (0.87, 0.65))
_NEEDLES = ((0.16, 1), (0.63, 0.48))
_STEM = ((0, 1), (1, 0.65))


def _crown(pos, size, spire, rng):
    x, y, z = pos
    radius, height = size
    if spire:
        for i in range(4):
            r = radius * (1 - 0.18 * i)
            yield from _body(
                (x, y, z + height * 0.16 * i), (r, r, height * 0.52), _NEEDLES, rng, 10
            )
    else:
        yield from _body(pos, (radius * 0.8, radius * 0.8, height), _ROUND, rng, 9)
        for i in range(5):
            angle = tau * i / 5
            center = (
                x + radius * 0.46 * cos(angle),
                y + radius * 0.46 * sin(angle),
                z + height * rng.uniform(0, 0.28),
            )
            yield from _body(center, (radius * 0.54, radius * 0.54, height * 0.67), _ROUND, rng)


def seeded(key):
    return make_rng(int.from_bytes(sha256(key.encode()).digest()))


def tree_faces(tree, ground):
    """Сохраняем положение ствола, высоту и пределы кроны из SiteIR."""
    rng = seeded(tree.tree_id)
    x, y = tree.position.x, tree.position.y
    z = ground(x, y)
    h = tree.height_m
    stem = _body((x, y, z - 0.09), (0.14, 0.14, h * 0.61 + 0.09), _STEM, rng)
    crown = _crown(
        (x, y, z + h * 0.33),
        (tree.crown_radius_m, h * 0.67),
        tree.foliage_kind is FoliageKind.CONIFER,
        rng,
    )
    return tuple(stem), tuple(crown)


def deck_areas(data):
    axes = {w.wall_id: WallAxis.along(w) for w in data.plan.walls}
    for a in data.details.attached_volumes:
        if a.kind in DECKS:
            axis = axes[a.wall_id]
            start = axis.xy(a.offset_m)
            end = axis.xy(a.offset_m + a.width_m)
            depth = a.depth_m + TREAD_M * a.step_count

            def outer(p, axis=axis, depth=depth):
                return p[0] + depth * axis.dy, p[1] - depth * axis.dx

            yield shapely.Polygon((start, end, outer(end), outer(start)))


def _free(yard, bank, reserved):
    parcel = polygon(yard.site.parcel_polygon)
    avoid = [polygon(yard.house_footprint_m).buffer(1.05), *reserved]
    avoid.extend(polygon(f.polygon_m) for f in yard.features)
    for tree in yard.site.trees:
        avoid.append(shapely.Point(tree.position.x, tree.position.y).buffer(tree.crown_radius_m))
    if bank is not None:
        x, _, u, _ = parcel.bounds
        avoid.append(shapely.LineString([(x, bank), (u, bank)]))
    if len(yard.site.fence_segments) > 1:
        avoid.append(shapely.LineString([(p.x, p.y) for p in yard.site.fence_segments]))
    free = parcel.buffer(-0.15) - shapely.union_all(avoid).buffer(0.15)
    shapely.prepare(free)
    return free


def entry_axis(yard):
    for feature in yard.features:
        if feature.kind is YardZoneKind.WICKET:
            return polygon(feature.polygon_m).centroid.x
    return polygon(yard.house_footprint_m).centroid.x


def _groups(yard, garden):
    """Строгий ритм у парадного входа, свободная посадка на боковых полосах."""
    x, y, u, v = polygon(yard.house_footprint_m).bounds
    entry = entry_axis(yard)
    rng = seeded(f"{yard.site.site_id}/{entry}/{garden.spacing}")
    for sign, edge in ((-1, x), (1, u)):
        count = int(abs(entry - edge) / garden.spacing)
        for i in range(1, count):
            yield (
                "shrub",
                entry + sign * (i + 0.5) * garden.spacing,
                y - rng.uniform(1.76, 2.1),
                0.47,
            )
    yield from _walkway(yard, garden, y)
    left, _, right, back = polygon(yard.site.parcel_polygon).bounds
    for sign, edge in ((1, left), (-1, right)):
        side = x if sign == 1 else u
        number = 2 + int(rng.random() * 3)
        for i in range(number):
            distance = rng.uniform(2, max(2, min(5, abs(side - edge) * 0.58)))
            yield (
                "grove",
                edge + sign * distance,
                y - 1.6 + i * 3 + rng.uniform(-0.4, 0.4),
                rng.uniform(0.82, 1.22),
            )
        start = v - rng.uniform(0.5, 2.5)
        for i in range(5 + int(5 * rng.random())):
            yield "hedge", edge + sign * 1.1, start + i * 0.72, 0.56
        for i in range(3):
            yield "shrub", side - sign * rng.uniform(2, 2.7), y + 1 + i * 1.7, 0.66
    for i in range(6 + int(8 * rng.random())):
        yield "hedge", entry + (i - 5.5) * 0.75, back - 1.1, 0.58


def _walkway(yard, garden, y):
    for f in yard.features:
        if f.kind is YardZoneKind.WALKWAY:
            a, b, c, d = polygon(f.polygon_m).bounds
            if b < y and d - b > c - a:
                for i in range(int((d - b - 2) / garden.spacing)):
                    for edge in (a - 0.73, c + 0.73):
                        yield "shrub", edge, b + 1 + i * garden.spacing, 0.46


def planting(yard, ground, bank, style, reserved):
    """Группируем сетки одного цвета для экспорта в GLB."""
    garden = _garden(style)
    rng = seeded(f"{yard.yard_id}/{style}")
    free = _free(yard, bank, reserved)
    batches = defaultdict(list)
    for kind, x, y, r in _groups(yard, garden):
        if not free.covers(shapely.box(x - r, y - r, x + r, y + r)):
            continue
        z = ground(x, y)
        color = shade(garden.leaf, rng.choice((0.93, 1, 1.12)))
        leaves = batches[kind, "foliage", color]
        if kind == "grove":
            h = rng.uniform(3.2, 5.2)
            batches[kind, "wood", "#72523a"].extend(
                _body((x, y, z - 0.08), (0.10, 0.10, h * 0.55), _STEM, rng)
            )
            leaves.extend(_crown((x, y, z + 0.25 * h), (r, 0.75 * h), garden.spire, rng))
        elif kind == "hedge":
            h = rng.uniform(1.25, 1.56)
            leaves.extend(
                _body((x, y, z - 0.14), (r, r, h), ((0.1, 0.91), (0.71, 1), (0.93, 0.75)), rng)
            )
        else:
            h = r * rng.uniform(1.08, 1.7)
            leaves.extend(_body((x, y, z - 0.07), (r * 0.8, r * 0.73, h), _ROUND, rng))
            for side in (-1, 1):
                a, b = x + side * r * 0.54, y - r * 0.49
                base = (a, b, ground(a, b) - 0.035)
                if side == 1 and rng.random() < 0.48:
                    batches["stone", "natural_stone", "#998c7a"].extend(
                        _body(
                            base, (r * 0.45, r * 0.4, r * 0.53), ((0.18, 1), (0.82, 0.68)), rng, 6
                        )
                    )
                else:
                    batches["shrub", "foliage", garden.accent].extend(
                        _body(base, (r * 0.45, r * 0.44, h * 0.63), _ROUND, rng, 6)
                    )
            if rng.random() < 0.7:
                for i in range(3):
                    a, b = x + (i - 1) * 0.15, y - r * 0.81
                    batches["flower", "foliage", garden.blossom].extend(
                        _body(
                            (a, b, ground(a, b) - 0.02),
                            (0.09, 0.08, rng.uniform(0.14, 0.26)),
                            ((0.66, 1),),
                            rng,
                            5,
                        )
                    )
    for i, ((kind, material, color), faces) in enumerate(batches.items()):
        yield f"yard:{kind}:{i}", material, color, tuple(faces)
