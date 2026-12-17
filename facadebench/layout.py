"""Descriptive measurements. A floor is one row on one wall, never inferred from y."""

from collections import defaultdict
from collections.abc import Callable
from functools import partial
from itertools import pairwise
from statistics import fmean, pstdev

from shapely import Polygon, box, union_all

from .core import Check, Context, Element, Issue, Outcome, Status

NA = Outcome(Status.NOT_APPLICABLE)
MISSING = Outcome(Status.UNKNOWN, issues=(Issue("Нет полной разметки окон."),))


def _windows(ctx: Context):
    return [e for w in ctx.house.walls for e in w.elements or [] if e.type == "window"]


def _count(ctx: Context):
    if not all(w.observes("window") for w in ctx.house.walls):
        return MISSING
    return Outcome(Status.INFO, len(_windows(ctx)))


def _glazing(ctx: Context):
    if _count(ctx).status == Status.UNKNOWN:
        return MISSING
    total = area = 0.0
    for w in ctx.house.walls:
        wall = Polygon(w.outline) if w.outline else box(0, 0, w.width, w.height)
        if not w.outline_complete or not wall.is_valid:
            return Outcome(Status.UNKNOWN, issues=(Issue("Нужен достоверный контур стены", w.id),))
        total += wall.area
        rects = [
            box(e.x, e.y, e.x + e.width, e.y + e.height)
            for e in w.elements or []
            if e.type == "window"
        ]
        area += wall.intersection(union_all(rects)).area
    return Outcome(Status.INFO, area / total)


def _aspect(ctx: Context):
    count = _count(ctx)
    if count.status == Status.UNKNOWN:
        return MISSING
    if not count.value:
        return NA
    return Outcome(Status.INFO, fmean(e.width / e.height for e in _windows(ctx)))


def _rows(ctx: Context, measure: Callable[[list[Element]], float], minimum: int):
    if _count(ctx).status == Status.UNKNOWN:
        return MISSING
    rows = defaultdict(list)
    for wall in ctx.house.walls:
        for e in wall.elements or []:
            if e.type != "window":
                continue
            if e.floor is None:
                issue = Issue("Для сравнения рядов укажите этаж окна", wall.id, (e.id,))
                return Outcome(Status.UNKNOWN, issues=(issue,))
            rows[wall.id, e.floor].append(e)
    values = [measure(r) for r in rows.values() if len(r) >= minimum]
    return Outcome(Status.INFO, fmean(values)) if values else NA


def _rhythm(row):
    steps = [b - a for a, b in pairwise(sorted(e.x + e.width / 2 for e in row))]
    return pstdev(steps) / fmean(steps) if any(steps) else 0.0


def _spread(row):
    heads = [e.y + e.height for e in row]
    return (max(heads) - min(heads)) / fmean(e.height for e in row)


def _axes(ctx: Context):
    if _count(ctx).status == Status.UNKNOWN:
        return MISSING
    offsets = []
    for wall in ctx.house.walls:
        rows = defaultdict(list)
        for e in wall.elements or []:
            if e.type != "window":
                continue
            if e.floor is None:
                return Outcome(Status.UNKNOWN, issues=(Issue("Не указан этаж", wall.id, (e.id,)),))
            rows[e.floor].append(e.x + e.width / 2)
        for floor, upper in rows.items():
            lower = rows.get(floor - 1)
            if lower:
                offsets.extend(min(abs(x - y) for y in lower) / wall.width for x in upper)
    return Outcome(Status.INFO, fmean(offsets)) if offsets else NA


CHECKS = (
    Check("window_count", "windows", "Окна", "шт.", _count),
    Check("glazing", "windows", "Доля площади стен под оконными проёмами", "доля", _glazing),
    Check("window_aspect", "windows", "Средняя ширина окна к высоте", "отношение", _aspect),
    Check(
        "window_rhythm",
        "composition",
        "Вариация шага осей в рядах от трёх окон",
        "CV",
        partial(_rows, measure=_rhythm, minimum=3),
    ),
    Check(
        "head_spread",
        "composition",
        "Размах верха окон в ряду",
        "высот окна",
        partial(_rows, measure=_spread, minimum=2),
    ),
    Check("axis_offset", "composition", "Сдвиг к ближайшей оси этажом ниже", "доля ширины", _axes),
)
