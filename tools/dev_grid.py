"""Варианты ответа на штатной сетке. Параметры дома и вход модели неизменны."""

import math
from itertools import combinations

import shapely

from genfacade import unfold, validate
from genfacade.schema import EPS, ElementClass, ZoneRole
from genfacade.train import tokens


def join_seams(sample, cfg):
    """Только стык двух участков одной этажности с одинаковой базовой отделкой."""
    copy = sample.model_copy(deep=True)
    seams = []
    for wall in copy.sheet.facades:
        if len(wall.runs) != 2 or wall.runs[0].floors != wall.runs[1].floors:
            continue
        left, right = wall.runs
        width = right.x1_m - right.x0_m
        if width >= cfg.checks.eps_m or tokens.units(width, cfg.tokens):
            continue
        if len(wall.zones) != 4 or any(e.x_m + e.w_m > left.x1_m for e in wall.elements):
            continue
        zones = wall.zones[:2]
        if {z.role for z in zones} != {ZoneRole.MAIN, ZoneRole.PLINTH}:
            continue
        if any((a.role, a.material) != (b.role, b.material)
               for a, b in zip(zones, wall.zones[2:], strict=True)):
            continue
        seams.append(dict(side=wall.side.index, width_m=width, old=wall.model_dump(mode="json")))
        length = wall.side.length_m
        wall.runs = [left.model_copy(update={"x1_m": length})]
        wall.silhouette = unfold.silhouette(length, copy.sheet.spec.eaves_m, wall.runs)
        for z in zones:
            z.shape = [(length if abs(x - left.x1_m) < EPS else x, y) for x, y in z.shape]
        wall.zones = zones
    return copy, seams


def _distance(old, sizes):
    w, h = old
    a, b = sizes[tokens.nearest(old, sizes)]
    return 1 - min(a, w) * min(b, h) / (max(a, w) * max(b, h))


def _tables(sheet, cfg):
    windows = [e for wall in sheet.facades for e in wall.elements if e.cls is ElementClass.WINDOW]
    original = [tokens._size(e, cfg.tokens) for e in windows]
    # При округлении обоих краёв наружу створка может налезть на дверь.
    step = cfg.tokens.grid_m
    inward = {(max(1, math.floor(e.w_m / step)), max(1, math.floor(e.h_m / step)))
              for e in windows}
    choices = sorted(inward.union(original))
    tables = combinations(choices, min(tokens.window_types(cfg), len(choices)))
    return sorted(tables, key=lambda sizes: sum(_distance(s, sizes) for s in original))


def _position(e, width, doors, cfg):
    """Не сдвигать окно больше чем на узел сетки, не пересекать точный косяк."""
    x = tokens.units(e.x_m, cfg)
    for door in doors:
        if e.y_m >= door.y_m + door.h_m or e.y_m + e.h_m <= door.y_m:
            continue
        end = door.x_m + door.w_m
        if e.x_m >= end - EPS and tokens.metres(x, cfg) < end:
            return x + 1
        if e.x_m + e.w_m <= door.x_m + EPS and tokens.metres(x + width, cfg) > door.x_m:
            return max(0, x - 1)
    return x


def _place(sheet, sizes, cfg):
    copy = sheet.model_copy(deep=True)
    for f in copy.facades:
        doors = [e for e in f.elements if e.cls is ElementClass.DOOR]
        for e in f.elements:
            if e.cls is not ElementClass.WINDOW:
                continue
            w, h = sizes[tokens.nearest(tokens._size(e, cfg), sizes)]
            e.x_m = tokens.metres(_position(e, w, doors, cfg), cfg)
            e.y_m = tokens.metres(tokens.units(e.y_m, cfg), cfg)
            e.w_m, e.h_m = tokens.metres(w, cfg), tokens.metres(h, cfg)
    return copy


def _band(box, supports, axis, cfg):
    # Минимальное смещение граней до допуска опоры на декодированной стене.
    at = [tokens.units(x, cfg.tokens) for x in box[axis::2]]
    radius = tokens.units(cfg.checks.snap_m, cfg.tokens) + 1
    aligned = []
    for x in at:
        near = [p for p in range(max(0, x - radius), x + radius + 1)
                if any(abs(tokens.metres(p, cfg.tokens) - v) <= cfg.checks.snap_m
                       for v in supports)]
        if not near:
            return None
        aligned.append(min(near, key=lambda p: abs(p - x)))
    if aligned[0] >= aligned[1]:
        return None
    cost = sum(abs(a - b) for a, b in zip(at, aligned, strict=True))
    return cost, axis, [tokens.metres(p, cfg.tokens) for p in aligned]


def anchored(target, decoded, cfg):
    copy = target.model_copy(deep=True)
    for src, wall in zip(copy.facades, decoded.facades, strict=True):
        supports = validate.supports(wall, decoded.spec)
        for zone in src.zones:
            if zone.role is not ZoneRole.ACCENT:
                continue
            polygon = shapely.Polygon(zone.shape)
            if not polygon.equals(polygon.envelope):
                continue
            box = list(polygon.bounds)
            bands = [_band(box, values, axis, cfg) for axis, values in enumerate(supports)]
            best = min((b for b in bands if b), default=None)
            if best and best[0]:
                _, axis, aligned = best
                box[axis::2] = aligned
                zone.shape = list(shapely.box(*box).exterior.coords)[:-1]
    return copy


def candidates(unit, cfg):
    if any(not tokens.units(f.side.length_m, cfg.tokens) for f in unit.facades):
        return
    base = unit.model_copy(deep=True)
    for wall in base.facades:
        for zone in wall.zones:
            if zone.role is ZoneRole.MAIN:
                # После parts.split силуэт группы до общего карниза этой этажности.
                top = max(y for _, y in zone.shape)
                if top < unit.spec.eaves_m and not wall.runs:
                    zone.shape = [(x, unit.spec.eaves_m if y == top else y) for x, y in zone.shape]
    yield base
    for sizes in _tables(unit, cfg):
        yield _place(base, sizes, cfg.tokens)
