"""Storeys in the brief, kept separate from gable openings above the eaves."""

from bisect import bisect_right
from dataclasses import replace

from .core import Check, Context, Element, Issue, Outcome, Status, Task


def _mismatch(e: Element, edges: list[float]) -> bool:
    # Half-open bands. A gable window extending above the eaves has the next label.
    if e.floor is None or not edges:
        return False
    if e.floor == len(edges):
        return e.y + e.height <= edges[-1] + 1e-8
    return e.floor != bisect_right(edges, e.y + e.height / 2)


def _observations(ctx: Context):
    known, missing, errors = set(), [], []
    edges = ctx.task.floor_edges
    if edges and ctx.task.unit != ctx.house.unit:
        return known, [Issue("Единицы отметок и ответа различаются")], errors
    for wall in ctx.house.walls:
        if not wall.observes("window"):
            missing.append(Issue("Нет разметки окон", wall.id))
        for e in wall.elements or []:
            if e.type != "window":
                continue
            if e.floor is None:
                missing.append(Issue("Не указан этаж окна", wall.id, (e.id,)))
            elif _mismatch(e, edges):
                msg = f"Этаж {e.floor} не соответствует высоте окна"
                errors.append(Issue(msg, wall.id, (e.id,)))
            else:
                known.add(e.floor)
    return known, missing, errors


def _positions(ctx: Context):
    if not ctx.task.floor_edges:
        return Outcome(Status.NOT_APPLICABLE)
    known, missing, errors = _observations(ctx)
    if errors:
        return Outcome(Status.FAIL, len(errors), tuple(errors + missing))
    if missing:
        return Outcome(Status.UNKNOWN, issues=tuple(missing))
    return Outcome(Status.PASS, 0) if known else Outcome(Status.NOT_APPLICABLE)


def _coverage(ctx: Context):
    known, missing, _ = _observations(ctx)
    required = ctx.task.window_floors
    if required:
        absent = sorted(set(required) - known)
        if absent and missing:
            return Outcome(Status.UNKNOWN, issues=tuple(missing))
        issues = tuple(Issue(f"Этаж {f} без подтверждённых окон") for f in absent)
        return Outcome(
            Status.FAIL if absent else Status.PASS,
            (len(required) - len(absent)) / len(required),
            issues,
        )
    floors = ctx.task.floors or (
        len(ctx.task.floor_edges) - 1 if ctx.task.floor_edges else ctx.house.floors
    )
    if not floors:
        return Outcome(Status.UNKNOWN, issues=(Issue("Не указана этажность"),))
    if missing:
        return Outcome(Status.UNKNOWN, issues=tuple(missing))
    return Outcome(Status.INFO, sum(f <= floors for f in known) / floors)


REQUIRED = Check(
    "window_floor_coverage",
    "completeness",
    "Доля заданных этажей с окнами",
    "доля",
    _coverage,
    hard=True,
)
POSITIONS = Check(
    "window_floor_positions",
    "geometry",
    "Ошибки высотной привязки окон",
    "шт.",
    _positions,
    hard=True,
)
DESCRIPTIVE = replace(REQUIRED, title="Доля этажей с окнами", hard=False)


def checks(task: Task):
    return (REQUIRED if task.window_floors else DESCRIPTIVE, POSITIONS)
