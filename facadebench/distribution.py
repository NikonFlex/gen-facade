"""Descriptive window measures on the supplied elevations. No direction is preferred."""

from collections import defaultdict
from collections.abc import Callable, Iterator
from functools import partial
from math import fsum

from .core import Check, Context, Element, Issue, Outcome, Status, Wall

type Windows = list[tuple[Wall, list[Element]]]
type Row = list[tuple[float, float]]
type Statistic = Callable[[Windows], float | None]

# Protocol v1 of these checks. Tolerance refers to the full elevation width.
AXIS_TOLERANCE = 0.01
ROUNDING = 1e-12


def _describe(ctx: Context, statistic: Statistic, needs_floor: bool) -> Outcome:
    groups: Windows = []
    issues = []
    for wall in ctx.house.walls:
        if not wall.observes("window"):
            issues.append(Issue("Нет разметки окон", wall.id))
            continue
        windows = [e for e in wall.elements or [] if e.type == "window"]
        groups.append((wall, windows))
        if needs_floor and (missing := sorted(e.id for e in windows if e.floor is None)):
            issues.append(Issue("Не указан этаж окна", wall.id, tuple(missing)))
    if issues:
        return Outcome(Status.UNKNOWN, issues=tuple(issues))
    value = statistic(groups)
    return Outcome(Status.NOT_APPLICABLE) if value is None else Outcome(Status.INFO, value)


def _walls(groups: Windows) -> float:
    return sum(bool(windows) for _, windows in groups) / len(groups)


def _upper(groups: Windows) -> float | None:
    windows = [e for _, items in groups for e in items]
    if not windows:
        return None
    return sum(e.floor != 1 for e in windows) / len(windows)


def _concentration(groups: Windows) -> float | None:
    """Total variation between the distribution of counts and the distribution of lengths."""
    count = sum(len(items) for _, items in groups)
    if not count or len(groups) < 2:
        return None
    length = fsum(wall.width for wall, _ in groups)
    return fsum(abs(len(items) / count - wall.width / length) for wall, items in groups) / 2


def _rows(groups: Windows) -> Iterator[dict[int, Row]]:
    """One nonempty row per wall and labeled floor, normalized by the full wall width."""
    for wall, items in groups:
        rows = defaultdict(list)
        for e in items:
            rows[e.floor].append((e.x / wall.width, (e.x + e.width) / wall.width))
        yield rows


def _axes(row: Row) -> list[float]:
    return sorted((left + right) / 2 for left, right in row)


def _matches(a: list[float], b: list[float]) -> int:
    """Maximum cardinality on sorted axes. A skipped smaller axis has no later partner."""
    i = j = count = 0
    while i < len(a) and j < len(b):
        if abs(a[i] - b[j]) <= AXIS_TOLERANCE + ROUNDING:
            count += 1
            i += 1
            j += 1
        elif a[i] < b[j]:
            i += 1
        else:
            j += 1
    return count


def _repeat(groups: Windows) -> float | None:
    matched = total = 0
    for rows in _rows(groups):
        for floor, row in rows.items():
            if lower := rows.get(floor - 1):
                matched += 2 * _matches(_axes(row), _axes(lower))
                total += len(row) + len(lower)
    return matched / total if total else None


def _mirror(groups: Windows) -> float | None:
    matched = total = 0
    for rows in _rows(groups):
        for row in rows.values():
            axes = _axes(row)
            matched += _matches(axes, [1 - x for x in reversed(axes)])
            total += len(row)
    return matched / total if total else None


def _gap(row: Row) -> float:
    covered = largest = 0.0
    for left, right in sorted(row):
        largest = max(largest, min(1.0, left) - covered)
        covered = max(covered, right)
    return max(largest, 1 - covered)


def _largest_gap(groups: Windows) -> float | None:
    return max((_gap(row) for rows in _rows(groups) for row in rows.values()), default=None)


def _check(name: str, title: str, measure: Statistic, *, needs_floor: bool = True) -> Check:
    compute = partial(_describe, statistic=measure, needs_floor=needs_floor)
    return Check(name, "composition", title, "доля", compute)


CHECKS = (
    _check("window_wall_share", "Доля стен с окнами", _walls, needs_floor=False),
    _check("upper_window_share", "Доля окон выше первого этажа", _upper),
    _check(
        "window_concentration",
        "Расхождение долей окон и длин стен",
        _concentration,
        needs_floor=False,
    ),
    _check("axis_repeat_share", "Доля совпавших осей окон соседних этажей", _repeat),
    _check("axis_mirror_share", "Доля осей окон с зеркальным совпадением в ряду", _mirror),
    _check(
        "max_row_gap_share", "Наибольший промежуток без окон в долях ширины стены", _largest_gap
    ),
)
