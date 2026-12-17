"""Один шаг коррекции проёмов под местным карнизом после сборки (gf#695).

Правится только выход целиком лежащего в одном участке свободного прямоугольного окна или
обычной двери за верх участка: окно опускается с деталями, дверь ограничивается по высоте.
Кандидат принимается только при полностью годных JSON и SVG, иначе возвращается исходный лист.
"""

from typing import NamedTuple

from genfacade import validate, window_shape
from genfacade.config import Config
from genfacade.follow import follow
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    GuidelineCheck,
    Rule,
    SideFacade,
    VariantKind,
    Violation,
    WallRun,
)
from genfacade.validate import errors, opening_owners
from genfacade.window_repair import locked_windows

NON_RECT = (VariantKind.ARCH, VariantKind.OVAL, VariantKind.SLOPE)


class Target(NamedTuple):
    k: int
    opening: Element
    family: tuple[Element, ...]
    run: WallRun


def _one_run(f: SideFacade, family: tuple[Element, ...]) -> WallRun | None:
    if not f.runs:
        return None
    lo = min(e.x_m for e in family)
    hi = max(e.x_m + e.w_m for e in family)
    found = [r for r in f.runs if r.x0_m <= lo + EPS and hi <= r.x1_m + EPS]
    return found[0] if len(found) == 1 else None


def _eligible(opening: Element, f: SideFacade, cfg: Config) -> bool:
    if opening.cls is ElementClass.WINDOW:
        return (window_shape.kind(opening) not in NON_RECT
                and opening.id not in locked_windows(f, cfg.checks))
    return opening.cls is ElementClass.DOOR


def _error_target(sheet: FacadeSheet, violation: Violation, cfg: Config) -> Target | None:
    if violation.rule is not Rule.OUTSIDE:
        return None
    k = next((i for i, f in enumerate(sheet.facades) if f.side.index == violation.side), None)
    if k is None:
        return None
    f = sheet.facades[k]
    e = next((x for x in f.elements if x.id == violation.element), None)
    if e is None:
        return None
    owner = opening_owners(f)
    opening_id = owner.get(e.id)
    if opening_id is None:
        return None
    opening = next(x for x in f.elements if x.id == opening_id)
    family = tuple(x for x in f.elements if owner.get(x.id) == opening_id)
    run = _one_run(f, family)
    if run is None or e.y_m + e.h_m <= run.eaves_m + EPS:
        return None
    return Target(k, opening, family, run) if _eligible(opening, f, cfg) else None


def _targets(sheet: FacadeSheet, bad: list[Violation], cfg: Config) -> list[Target] | None:
    found: dict[tuple[int, str], Target] = {}
    for violation in bad:
        item = _error_target(sheet, violation, cfg)
        if item is None:
            return None
        found.setdefault((item.k, item.opening.id), item)
    return list(found.values())


def _lower_window(sheet: FacadeSheet, target: Target) -> Element | None:
    spec, opening = sheet.spec, target.opening
    top = max(e.y_m + e.h_m for e in target.family)
    delta = top - target.run.eaves_m
    if delta <= EPS:
        return None
    y = opening.y_m - delta
    floor = opening.floor or 1
    if not 1 <= floor <= min(spec.floors, target.run.floors):
        return None
    if y < spec.floor_levels()[floor - 1] - EPS:
        return None
    return opening.model_copy(update={"y_m": y})


def _shorten_door(sheet: FacadeSheet, target: Target, cfg: Config) -> Element | None:
    door, top = target.opening, target.opening.y_m + target.opening.h_m
    over = max((e.y_m + e.h_m - top for e in target.family
                if e.id != door.id and e.y_m >= top - EPS), default=0.0)
    h = min(top, target.run.eaves_m - over) - door.y_m
    if h <= EPS or door.h_m - h <= EPS:
        return None
    norm = cfg.checks.norms.get(GuidelineCheck.DOOR_HEIGHT)
    if norm is not None and h + EPS < validate.door_min_m(norm, sheet.spec, door):
        return None
    return door.model_copy(update={"h_m": h})


def _moved(sheet: FacadeSheet, target: Target, cfg: Config) -> Element | None:
    if target.opening.cls is ElementClass.WINDOW:
        return _lower_window(sheet, target)
    return _shorten_door(sheet, target, cfg)


def _record(f: SideFacade, target: Target, changed: dict[str, Element]) -> dict:
    opening = target.opening
    after = changed[opening.id]
    children = [{"element": e.id, "from_y_m": e.y_m, "to_y_m": changed[e.id].y_m,
                 "from_h_m": e.h_m, "to_h_m": changed[e.id].h_m}
                for e in target.family if e.id != opening.id]
    return {"side": f.side.index, "element": opening.id, "class": opening.cls.value,
            "from_y_m": opening.y_m, "to_y_m": after.y_m,
            "from_h_m": opening.h_m, "to_h_m": after.h_m, "children": children}


def _plan_target(sheet: FacadeSheet, target: Target, cfg: Config
                 ) -> tuple[dict[str, Element], dict] | None:
    f = sheet.facades[target.k]
    new = _moved(sheet, target, cfg)
    if new is None:
        return None
    moved = {target.opening.id: new}
    changed = moved.copy()
    for e in target.family:
        if e.id != target.opening.id:
            child = follow(e, moved, f.elements)
            if child.h_m <= 0:
                return None
            changed[e.id] = e.model_copy(update={"y_m": child.y_m, "h_m": child.h_m})
    return changed, _record(f, target, changed)


def _candidate(sheet: FacadeSheet, targets: list[Target],
               cfg: Config) -> tuple[list[dict], FacadeSheet] | None:
    facades = list(sheet.facades)
    updates: dict[int, dict[str, Element]] = {}
    moves = []
    for target in targets:
        planned = _plan_target(sheet, target, cfg)
        if planned is None:
            return None
        changed, record = planned
        updates.setdefault(target.k, {}).update(changed)
        moves.append(record)
    for k, changed in updates.items():
        f = facades[k]
        facades[k] = f.model_copy(update={"elements": [changed.get(e.id, e)
                                                       for e in f.elements]})
    return moves, sheet.model_copy(update={"facades": facades})


def repair(sheet: FacadeSheet, cfg: Config) -> tuple[FacadeSheet, dict]:
    """Получить проверенную правку проёмов под местным карнизом либо вернуть исходный лист."""
    bad = errors(validate.validate(sheet, cfg.checks))
    trace = {"enabled": cfg.models.layout.run_opening_repair, "checked_candidates": 0,
             "applied": False, "reverted": False, "moves": [],
             "initial_errors": len(bad), "final_errors": len(bad)}
    if bad:
        trace["errors"] = [v.model_dump(mode="json") for v in bad]
    if not trace["enabled"] or not bad:
        return sheet, trace
    targets = _targets(sheet, bad, cfg)
    found = _candidate(sheet, targets, cfg) if targets else None
    if found is None:
        trace["reverted"] = True
        return sheet, trace
    moves, candidate = found
    trace["checked_candidates"] = 1
    if not validate.clean_candidate(candidate, cfg):
        trace["reverted"] = True
        return sheet, trace
    trace.update(applied=True, final_errors=0, moves=moves)
    return candidate, trace
