"""Local, per-elevation diagnostics for openings and their visible accessories."""

from dataclasses import dataclass, field
from functools import partial
from itertools import combinations, pairwise, product
from math import hypot

from shapely import LineString, Polygon, box, union_all

from .core import Check, Context, Element, Issue, Outcome, Status, Wall
from .relations import (
    DOORS,
    ENTRY,
    EPS,
    OPENINGS,
    TARGETS,
    TRIM,
    candidates,
    family,
    intersects,
    mismatch,
    right,
    top,
)

OFFSET = 0.20
MIN_SHARE = 0.50
DETAILS = TRIM | {"canopy", "cornice"}


@dataclass
class _Findings:
    problems: list[Issue] = field(default_factory=list)
    unknown: list[Issue] = field(default_factory=list)
    applicable: bool = False

    def select(self, wall: Wall, kinds: set[str]) -> list[Element]:
        missing = sorted(kind for kind in kinds if not wall.observes(kind))
        if missing:
            self.unknown.append(Issue("Нет разметки для " + ", ".join(missing), wall.id))
        items = [e for e in wall.elements or [] if e.type in kinds]
        self.applicable |= bool(items)
        return items

    def result(self) -> Outcome:
        if self.problems:
            return Outcome(Status.FAIL, len(self.problems), tuple(self.problems + self.unknown))
        if self.unknown:
            return Outcome(Status.UNKNOWN, issues=tuple(self.unknown))
        return Outcome(Status.PASS, 0) if self.applicable else Outcome(Status.NOT_APPLICABLE)


def _uncertain_top(wall: Wall, e: Element):
    return (
        not wall.outline_complete
        and e.x >= -EPS
        and right(e) <= wall.width + EPS
        and e.y >= -EPS
        and top(e) > wall.height
    )


def _slope_shape(frame, polygon, eaves):
    """GenFacade slope — сдвиг скатов до касания верха рамки, минимум на 20 см."""
    left, _, right_edge, upper = frame.bounds
    edges = [
        sorted((a, b))
        for a, b in pairwise(polygon.exterior.coords)
        if max(a[1], b[1]) > eaves + EPS and abs(a[1] - b[1]) > EPS and abs(a[0] - b[0]) > EPS
    ]
    lines = []
    for (x, y), (u, v) in edges:
        if x < right_edge and u > left:
            slope = (v - y) / (u - x)
            lines.append((slope, y - slope * x, hypot(1, slope)))
    if all(
        min(m * left, m * right_edge) + b - upper >= (OFFSET - EPS) * norm for m, b, norm in lines
    ):
        return frame
    band = union_all([LineString(edge).buffer(OFFSET, cap_style="flat") for edge in edges])
    room = polygon.difference(band).intersection(frame)
    if room.geom_type != "Polygon" or room.area < frame.area * (MIN_SHARE - EPS):
        return frame
    return _clip_frame(frame, lines)


def _clip_frame(frame, lines):
    left, bottom, right_edge, upper = frame.bounds
    shift = max(OFFSET, _top_gap(lines, left, right_edge, upper))
    cut = frame
    for slope, intercept, norm in lines:
        y0, y1 = [slope * x + intercept - norm * shift for x in (left, right_edge)]
        low = min(bottom, y0, y1) - 1
        cut = cut.intersection(
            Polygon([(left, low), (right_edge, low), (right_edge, y1), (left, y0)])
        )
    return cut if cut.area > 0 else frame


def _top_gap(lines, left, right_edge, upper):
    # Максимум минимального расстояния до прямых — на краю или на биссектрисе.
    gaps = [(m / norm, (b - upper) / norm) for m, b, norm in lines]
    xs = [left, right_edge]
    for (a, b), (c, d) in combinations(gaps, 2):
        if abs(a - c) > EPS and left < (x := (d - b) / (a - c)) < right_edge:
            xs.append(x)
    return max(min(m * x + b for m, b in gaps) for x in xs)


def _shape(ctx: Context, e: Element):
    if ctx.slope_windows and e.outline is not None:
        return Polygon(e.outline)
    return box(e.x, e.y, right(e), top(e))


def _bounds(ctx: Context, kinds: set[str]) -> Outcome:
    findings = _Findings()
    for wall in ctx.house.walls:
        polygon = Polygon(wall.outline) if wall.outline else box(0, 0, wall.width, wall.height)
        items = findings.select(wall, kinds)
        if not polygon.is_valid:
            findings.problems.append(Issue("Некорректный многоугольник стены", wall.id))
            continue
        surface = polygon.buffer(EPS)
        for e in items:
            shape = _shape(ctx, e)
            if not shape.is_valid or shape.area <= 0:
                findings.problems.append(
                    Issue("Некорректный многоугольник элемента", wall.id, (e.id,))
                )
            elif not surface.covers(shape):
                if _uncertain_top(wall, e):
                    findings.unknown.append(Issue("Неясный контур фронтона", wall.id, (e.id,)))
                else:
                    findings.problems.append(Issue("Выход за контур стены", wall.id, (e.id,)))
    return findings.result()


def _openings(ctx: Context) -> Outcome:
    findings = _Findings()
    for wall in ctx.house.walls:
        for a, b in combinations(findings.select(wall, OPENINGS), 2):
            if intersects(a, b):
                findings.problems.append(Issue("Пересечение проёмов", wall.id, (a.id, b.id)))
    return findings.result()


def _overlap(ctx: Context) -> Outcome:
    findings = _Findings()
    for wall in ctx.house.walls:
        details = findings.select(wall, DETAILS)
        if not details:
            continue
        items = findings.select(wall, OPENINGS) + details
        owners = {e.id: family(e, items) for e in items}
        for a, b in combinations(items, 2):
            if a.type in OPENINGS and b.type in OPENINGS:
                continue
            same = owners[a.id] == owners[b.id]
            if same and a.type != b.type and {a.type, b.type} != {"molding", "blind"}:
                continue
            if intersects(a, b):
                findings.problems.append(Issue("Наложение деталей", wall.id, (a.id, b.id)))
    return findings.result()


def _attachment(wall: Wall, part: Element, findings: _Findings) -> None:
    options = candidates(part, wall.elements or [])
    if not options:
        ids = (part.id, part.parent) if part.parent else (part.id,)
        identified = any(e.id == part.parent for e in wall.elements or [])
        if not identified and not all(wall.observes(kind) for kind in TARGETS[part.type]):
            findings.unknown.append(Issue("Нужна разметка проёмов", wall.id, ids))
        else:
            findings.problems.append(Issue("Нет подходящего проёма", wall.id, ids))
        return
    errors = [mismatch(part, opening) for opening in options]
    if None in errors:
        return
    if len(errors) == 1:
        message = str(errors[0])
        ids = part.id, options[0].id
    else:
        message = "Деталь не подходит ни к одному проёму на этой стене"
        ids = (part.id,)
    findings.problems.append(Issue(message, wall.id, ids))


def _fit(ctx: Context, kinds: set[str]) -> Outcome:
    findings = _Findings()
    for wall in ctx.house.walls:
        for part in findings.select(wall, kinds):
            _attachment(wall, part, findings)
    return findings.result()


def _obstacles(ctx: Context) -> Outcome:
    findings = _Findings()
    for wall in ctx.house.walls:
        doors = findings.select(wall, DOORS)
        if not doors:
            continue
        pillars = findings.select(wall, {"pillar"})
        for door, pillar in product(doors, pillars):
            if intersects(door, pillar):
                findings.problems.append(
                    Issue("Колонна пересекает дверь в проекции", wall.id, (door.id, pillar.id))
                )
    return findings.result()


CHECKS = (
    Check(
        "wall_bounds",
        "geometry",
        "Проёмы за контуром стены",
        "шт",
        partial(_bounds, kinds=OPENINGS),
        hard=True,
        version="2",
    ),
    Check("opening_overlap", "geometry", "Пересечения проёмов", "пар", _openings, hard=True),
    Check(
        "detail_bounds",
        "details",
        "Детали за контуром стены",
        "шт",
        partial(_bounds, kinds=DETAILS),
    ),
    Check("detail_overlap", "details", "Наложения деталей и соседних элементов", "пар", _overlap),
    Check(
        "detail_fit",
        "details",
        "Ошибки привязки наличников, ставен и подоконников",
        "шт",
        partial(_fit, kinds=TRIM),
    ),
    Check(
        "entry_fit",
        "entrance",
        "Несогласованные крыльца и козырьки",
        "шт",
        partial(_fit, kinds=ENTRY),
    ),
    Check("entry_obstacles", "entrance", "Колонны перед дверями в проекции", "пар", _obstacles),
)
