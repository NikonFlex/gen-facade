"""Descriptive measurements of annotated details, wall finishes and entrances."""

from collections import Counter, defaultdict
from functools import partial
from math import comb, fsum

from shapely import Polygon

from .contextual import _luminance, _shape
from .core import Check, Context, Element, Issue, Outcome, Status, Wall
from .relations import EPS, candidates, mismatch, right

NA = Outcome(Status.NOT_APPLICABLE)


def _unknown(wall: Wall, message: str, *ids: str) -> Outcome:
    return Outcome(Status.UNKNOWN, issues=(Issue(message, wall.id, ids),))


def _covered(wall: Wall, kind: str, owners: set[str]) -> int | Outcome:
    """One credit per local opening. An explicit link never overrides a bad fit."""
    sides = defaultdict(set)
    items = wall.elements or []
    for part in items:
        if part.type != kind:
            continue
        fits = [e for e in candidates(part, items) if not mismatch(part, e)]
        if not any(e.id in owners for e in fits):
            continue
        if len(fits) > 1:
            return _unknown(
                wall,
                "Неоднозначная привязка детали, укажите parent",
                part.id,
                *sorted(e.id for e in fits),
            )
        opening = fits[0]
        sides[opening.id].add(right(part) <= opening.x + EPS)
    if kind == "blind":
        return sum(len(positions) == 2 for positions in sides.values())
    return len(sides)


def _coverage(ctx: Context, kind: str) -> Outcome:
    target = "door" if kind == "canopy" else "window"
    total = covered = 0
    for wall in ctx.house.walls:
        if not wall.observes(target):
            return _unknown(wall, f"Нет разметки {target}")
        owners = {e.id for e in wall.elements or [] if e.type == target}
        if not owners:
            continue
        if not wall.observes(kind):
            return _unknown(wall, f"Нет разметки {kind}")
        count = _covered(wall, kind, owners)
        if isinstance(count, Outcome):
            return count
        covered += count
        total += len(owners)
    return Outcome(Status.INFO, covered / total) if total else NA


def _accent(ctx: Context) -> Outcome:
    """Paint the last zone first, counting each piece of gross wall surface at most once."""
    areas, accents = [], []
    for wall in ctx.house.walls:
        remaining = _shape(wall)
        if not wall.outline_complete or not remaining.is_valid or wall.zones is None:
            return _unknown(wall, "Нужны полный контур и разметка зон")
        areas.append(remaining.area)
        for zone in reversed(wall.zones):
            polygon = Polygon(zone.polygon)
            if not polygon.is_valid:
                return _unknown(wall, "Некорректный контур зоны отделки")
            if zone.role == "accent":
                accents.append(remaining.intersection(polygon).area)
            remaining = remaining.difference(polygon)
    return Outcome(Status.INFO, min(1.0, fsum(accents) / fsum(areas)))


def _doors(ctx: Context) -> list[tuple[Wall, Element]] | Outcome:
    result = []
    for wall in ctx.house.walls:
        if not wall.observes("door"):
            return _unknown(wall, "Нет разметки входных дверей")
        result.extend((wall, e) for e in wall.elements or [] if e.type == "door")
    return result


def _agreement(ctx: Context) -> Outcome:
    doors = _doors(ctx)
    if isinstance(doors, Outcome):
        return doors
    if len(doors) < 2:
        return NA
    for wall, door in doors:
        if door.variant is None:
            return _unknown(wall, "Не указан вариант двери", door.id)
    counts = Counter(door.variant for _, door in doors)
    equal = sum(comb(n, 2) for n in counts.values())
    return Outcome(Status.INFO, equal / comb(len(doors), 2))


def _contrast(ctx: Context) -> Outcome:
    doors = _doors(ctx)
    if isinstance(doors, Outcome):
        return doors
    if not doors:
        return NA
    ratios = []
    for wall, door in doors:
        default = ctx.house.palette.get("main")
        colors = {z.color or default for z in wall.zones or [] if z.role == "main"} or {default}
        if door.color is None or None in colors:
            return _unknown(wall, "Нужны цвета двери и основной отделки стены", door.id)
        y = _luminance(door.color) + 0.05
        for color in colors:
            ratio = (_luminance(color) + 0.05) / y
            ratios.append(max(ratio, 1 / ratio))
    return Outcome(Status.INFO, min(ratios))


CHECKS = (
    Check(
        "sill_coverage", "details", "Окна с подоконником", "доля", partial(_coverage, kind="sill")
    ),
    Check(
        "molding_coverage",
        "details",
        "Окна с наличником",
        "доля",
        partial(_coverage, kind="molding"),
    ),
    Check(
        "shutter_pair_coverage",
        "details",
        "Окна со ставнями с обеих сторон",
        "доля",
        partial(_coverage, kind="blind"),
    ),
    Check(
        "canopy_coverage",
        "entrance",
        "Входные двери с козырьком",
        "доля",
        partial(_coverage, kind="canopy"),
    ),
    Check("accent_area_share", "materials", "Акцентная отделка на площади стен", "доля", _accent),
    Check("door_variant_agreement", "entrance", "Пары дверей одного варианта", "доля", _agreement),
    Check(
        "door_wall_contrast",
        "color",
        "Минимальный контраст двери и основной отделки",
        "отношение",
        _contrast,
    ),
)
