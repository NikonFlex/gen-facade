"""Опыт gf#717. Конечный выбор по близости к окнам GPT без эталона и обратной связи Bench."""

from functools import partial

import shapely

from genfacade import validate
from genfacade.schema import Element, ElementClass, Mode

WINDOW = ElementClass.WINDOW
EPS = 1e-8


class Exhausted(ValueError):
    """Нет допустимого обязательного проёма или не прошёл итоговый лист."""


def options(seed, height, fixed):
    """Один исходный прямоугольник и конечные поправки в метрах или долях этажа."""
    if fixed:
        # Низ и верх фиксированной проекции можно сдвинуть внутрь этажа.
        return [seed.model_copy(update={"y_m": seed.y_m + low * height,
                                        "h_m": seed.h_m - shrink * height})
                for low, shrink in ((0, 0), (0.05, 0.1), (-0.05, 0))]
    return [seed.model_copy(update={"x_m": seed.x_m + dx - extra / 2,
                                    "w_m": seed.w_m + extra,
                                    "h_m": seed.h_m + grow * height})
            for dx in (0, -0.15, 0.15) for extra in (0, 0.3) for grow in (0, 0.1)]


def rank(candidates, predicted):
    """Минимум квадрата расстояния по центру X, низу, ширине и высоте на этой стене и этаже."""
    if not predicted:
        return candidates

    def distance(e, p):
        dx = e.x_m - p.x_m + (e.w_m - p.w_m) / 2
        return dx**2 + (e.y_m - p.y_m)**2 + (e.w_m - p.w_m)**2 + (e.h_m - p.h_m)**2

    def scored(e):
        nearest = min(predicted, key=partial(distance, e))
        return distance(e, nearest), e.model_copy(update={"variant": nearest.variant})

    return [e for _, e in sorted(map(scored, candidates), key=lambda pair: pair[0])]


def choose(candidates, legal, required):
    for e in candidates:
        if legal(e):
            return e
    if required:
        raise Exhausted(f"обязательное окно {candidates[0].id}")
    return None


def _area(wall, level, spec, grid):
    base, top = spec.floor_levels()[level - 1:level + 1]
    area = shapely.Polygon(wall.silhouette).intersection(
        shapely.box(0, base, wall.side.length_m, top))
    for run in wall.runs:
        limit = run.eaves_m if run.floors >= level else 0
        if limit < top:
            area = area.difference(shapely.box(run.x0_m, limit, run.x1_m, top))
    for z in wall.side.forbidden:
        if grid or z.y0_m is not None or level == 1:
            area = area.difference(shapely.box(z.x0_m, z.y0_m or 0, z.x1_m,
                                               z.y1_m or spec.eaves_m))
    return area.buffer(EPS)


def _legal(wall, area, required, e):
    rect = validate._box(e)
    if not area.covers(rect):
        return False
    if required:
        return all(rect.intersection(validate._box(o)).area <= EPS for o in wall.elements)
    if min(e.x_m, wall.side.length_m - e.x_m - e.w_m) < 0.35 - EPS:
        return False
    return all(rect.distance(validate._box(o)) >= 0.20 - EPS for o in wall.elements)


def _regular(length, level, spec):
    count = max(1, int(length / 3 + 0.5))
    height = spec.floor_heights_m[level - 1]
    bottom = spec.floor_levels()[level - 1] + min(0.9, 0.3 * height)
    return [Element(id=f"axis_{level}_{i}", cls=WINDOW, floor=level,
                    x_m=(i + 0.5) * length / count - 0.6, y_m=bottom,
                    w_m=1.2, h_m=min(1.4, height / 2)) for i in range(count)]


def _fill(wall, spec, mode, prediction):
    grid = prediction is None
    windows = [e for e in wall.elements if e.cls is WINDOW]
    wall.elements = [e for e in wall.elements if e.cls is not WINDOW]
    for level, height in enumerate(spec.floor_heights_m, 1):
        required = mode is Mode.WITH_OPENINGS and level == 1
        seeds = [e for e in windows if e.floor == level]
        if grid and required:
            wall.elements.extend(seeds)
            continue
        if not required and (grid or not seeds):
            seeds = _regular(wall.side.length_m, level, spec)
        hints = [] if grid else [e for e in prediction.elements
                                 if e.cls is WINDOW and e.floor == level]
        area = _area(wall, level, spec, grid)
        legal = partial(_legal, wall, area, required)
        for seed in seeds:
            choices = [seed] if grid else rank(options(seed, height, required), hints)
            selected = choose(choices, legal, required)
            if selected:
                wall.elements.append(selected)


def grid(plan, mode, *, historical=False):
    """В gf#712 на стенах без окон плана сетка заполняла и первый этаж."""
    sheet = plan.model_copy(deep=True)
    for wall in sheet.facades:
        wall.zones[0].shape = wall.silhouette
        blank = not any(e.cls is WINDOW for e in wall.elements)
        _fill(wall, sheet.spec, Mode.BLIND if historical and blank else mode, None)
    return sheet


def supported(wall, spec, cfg):
    return [z for z in wall.zones if z.role in validate.FULL_LENGTH
            or validate.anchored(validate._bounds(z), wall, spec, cfg.checks)]


def select(plan, mode, prediction, cfg):
    """План от GenPlan, зоны и подсказки для ранжирования из одного ответа GPT."""
    sheet = plan.model_copy(deep=True)
    by_side = {w.side.index: w for w in prediction.facades}
    for wall in sheet.facades:
        hint = by_side[wall.side.index]
        wall.zones = hint.zones
        _fill(wall, sheet.spec, mode, hint)
        wall.zones = supported(wall, sheet.spec, cfg)
    errors = validate.errors(validate.validate(sheet, cfg.checks))
    if errors:
        raise Exhausted(", ".join(str(e.rule) for e in errors))
    return sheet
