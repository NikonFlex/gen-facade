"""Проверка ответа по независимому входу для карточки дома
(`evaluation: Метрики одной командой`, gf#677).

Условие берётся из входа, а не из плана внутри ответа: стороны сопоставляются по ID, проёмы — по
виду и классу, первому этажу, x и ширине с допуском `Checks.eps_m` и `parts.clamped`, один к одному.
Силуэт, длина, ориентация, участки и входные параметры дома ответа сверяются с входом; проверка
листа идёт по доверенной структуре входа с элементами и зонами ответа.
"""

from enum import StrEnum
from typing import NamedTuple

import shapely
from shapely.errors import GEOSException

from genfacade import parts
from genfacade.config import Checks
from genfacade.schema import (
    DOOR_CLASSES,
    DOOR_OPENING_KINDS,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    Mode,
    Opening,
    OpeningKind,
    Rule,
    Severity,
    SideFacade,
    WallRun,
)
from genfacade.train.tokens import given, given_sides


class PlanIssueRule(StrEnum):
    SIDE_MISSING = "side_missing"
    SIDE_DUPLICATE = "side_duplicate"
    SIDE_UNEXPECTED = "side_unexpected"
    SIDE_LENGTH = "side_length"
    SIDE_SILHOUETTE = "side_silhouette"
    SIDE_ORIENTATION = "side_orientation"
    SIDE_RUNS = "side_runs"
    SIDE_OPENINGS = "side_openings"
    SPEC = "spec"
    SHEET_GEOMETRY = "sheet_geometry"


class PlanReport(NamedTuple):
    """Итог сверки ответа с независимым входом: доверенный лист и адреса нарушений."""

    trusted: FacadeSheet
    sides_matched: int
    sides_total: int
    openings_matched: int
    openings_total: int
    bundle_issues: list[dict]
    plan_issues: list[dict]


def verify_plan(answer: FacadeSheet, reference: FacadeSheet, mode: Mode,
                checks: Checks) -> PlanReport:
    expected = given_sides(reference, mode)
    by_side = _answer_sides(answer)
    expected_ids = [facade.side.index for facade in expected.facades]
    pairs, bundle = _match_sides(expected_ids, by_side)
    matched, total, opening_issues = _match_all_openings(
        expected.facades, pairs, checks.eps_m)
    geometry = _side_geometry_issues(expected.facades, pairs, checks.eps_m, mode)
    params = _param_issues(reference, answer, checks.eps_m)
    trusted = _trusted_sheet(expected, pairs)
    return PlanReport(trusted, len(pairs), len(expected_ids), matched, total,
                      bundle, [*opening_issues, *geometry, *params])


def _answer_sides(answer: FacadeSheet) -> dict[int, list[SideFacade]]:
    found: dict[int, list[SideFacade]] = {}
    for facade in answer.facades:
        found.setdefault(facade.side.index, []).append(facade)
    return found


def _match_sides(expected_ids: list[int],
                 by_side: dict[int, list[SideFacade]]) -> tuple[dict[int, SideFacade], list[dict]]:
    pairs: dict[int, SideFacade] = {}
    issues: list[dict] = []
    seen: set[int] = set()
    for side in expected_ids:
        if side in seen:
            continue
        seen.add(side)
        found = by_side.get(side, [])
        if not found:
            issues.append(_issue(PlanIssueRule.SIDE_MISSING, side, f"нет ожидаемой стороны {side}"))
        elif len(found) > 1:
            issues.append(_issue(PlanIssueRule.SIDE_DUPLICATE, side,
                                 f"сторона {side} повторяется в ответе"))
        else:
            pairs[side] = found[0]
    for side in sorted(set(by_side) - set(expected_ids)):
        issues.append(_issue(PlanIssueRule.SIDE_UNEXPECTED, side,
                             f"сторона {side} не входит в ожидаемый комплект"))
    return pairs, issues


def _side_geometry_issues(facades: list[SideFacade], pairs: dict[int, SideFacade],
                          eps: float, mode: Mode) -> list[dict]:
    out: list[dict] = []
    for expected in facades:
        answer = pairs.get(expected.side.index)
        if answer is None:
            continue
        out += _compare_geometry(expected, answer, eps, mode)
    return out


def _compare_geometry(expected: SideFacade, answer: SideFacade, eps: float,
                      mode: Mode) -> list[dict]:
    side = expected.side.index
    issues: list[dict] = []
    if abs(answer.side.length_m - expected.side.length_m) > eps:
        issues.append(_issue(
            PlanIssueRule.SIDE_LENGTH, side,
            f"длина стороны {side} в ответе {answer.side.length_m:.3f} м, "
            f"во входе {expected.side.length_m:.3f} м"))
    if not _close_point(answer.side.orientation, expected.side.orientation, eps):
        issues.append(_issue(PlanIssueRule.SIDE_ORIENTATION, side,
                             f"ориентация стороны {side} не совпадает со входом"))
    if not _same_silhouette(expected.silhouette, answer.silhouette, eps):
        issues.append(_issue(PlanIssueRule.SIDE_SILHOUETTE, side,
                             f"силуэт стороны {side} не совпадает со входом"))
    if not _same_runs(expected.runs, answer.runs, eps):
        issues.append(_issue(PlanIssueRule.SIDE_RUNS, side,
                             f"участки стороны {side} не совпадают со входом"))
    visible = [opening for opening in answer.side.openings if given(opening.kind, mode)]
    if not _same_openings(expected.side.openings, visible, eps):
        issues.append(_issue(PlanIssueRule.SIDE_OPENINGS, side,
                             f"видимые проёмы стороны {side} не совпадают со входом"))
    return issues


def _close_point(a: tuple[float, float], b: tuple[float, float], eps: float) -> bool:
    return abs(a[0] - b[0]) <= eps and abs(a[1] - b[1]) <= eps


def _same_silhouette(expected: list[tuple[float, float]] | None,
                     answer: list[tuple[float, float]] | None, eps: float) -> bool:
    if expected is None or answer is None:
        return expected is None and answer is None
    return same_polygon(expected, answer, eps)


def same_polygon(left, right, eps: float) -> bool:
    """Полигоны совпадают в допуске; на ошибке GEOS — по вершинам."""
    if len(left) != len(right):
        return False
    try:
        a, b = shapely.Polygon(left), shapely.Polygon(right)
        if a.is_empty or b.is_empty:
            return a.is_empty and b.is_empty
        return a.buffer(eps).covers(b) and b.buffer(eps).covers(a)
    except (ValueError, TypeError, GEOSException):
        return all(abs(x1 - x2) <= eps and abs(y1 - y2) <= eps
                   for (x1, y1), (x2, y2) in zip(left, right, strict=True))


def _same_runs(expected: list[WallRun], answer: list[WallRun], eps: float) -> bool:
    if len(expected) != len(answer):
        return False
    return all(abs(a.x0_m - b.x0_m) <= eps and abs(a.x1_m - b.x1_m) <= eps
               and a.part == b.part and a.floors == b.floors
               and abs(a.eaves_m - b.eaves_m) <= eps
               for a, b in zip(expected, answer, strict=True))


def _same_openings(expected: list[Opening], answer: list[Opening], eps: float) -> bool:
    if len(expected) != len(answer):
        return False
    return all(a.kind is b.kind and abs(a.x_m - b.x_m) <= eps
               and abs(a.width_m - b.width_m) <= eps and a.external == b.external
               for a, b in zip(expected, answer, strict=True))


def _param_issues(reference: FacadeSheet, answer: FacadeSheet, eps: float) -> list[dict]:
    out = [_issue(PlanIssueRule.SPEC, None, f"параметр задания {path} изменён в ответе")
           for path in _diff(_spec_geometry(reference.spec),
                             _spec_geometry(answer.spec), eps, "spec")]
    out += [_issue(PlanIssueRule.SHEET_GEOMETRY, None,
                   f"геометрия листа {path} не совпадает со входом")
            for path in _diff(_sheet_geometry(reference),
                              _sheet_geometry(answer), eps, "лист")]
    return out


def _spec_geometry(spec: HouseSpec) -> dict:
    roof = spec.roof.model_copy(update={"material": None}).model_dump(mode="json")
    return {
        "building_type": spec.building_type.value,
        "floors": spec.floors,
        "floor_heights_m": list(spec.floor_heights_m),
        "plinth_m": spec.plinth_m,
        "eaves_m": spec.eaves_m,
        "wing_floors": spec.wing_floors,
        "gable_over_entrance": spec.gable_over_entrance,
        "skylights": spec.skylights,
        "roof": roof,
        "dormers": [d.model_dump(mode="json") for d in spec.dormers],
        "chimneys": [c.model_dump(mode="json") for c in spec.chimneys],
        "porch_roofs": [p.model_dump(mode="json") for p in spec.porch_roofs],
    }


def _sheet_geometry(sheet: FacadeSheet) -> dict:
    roofs = [r.model_copy(update={"material": None}).model_dump(mode="json")
             for r in sheet.roofs]
    return {
        "wings": [w.model_dump(mode="json") for w in sheet.wings],
        "roofs": roofs,
        "wall_gables": [g.model_dump(mode="json") for g in sheet.wall_gables],
    }


def _diff(expected: object, actual: object, eps: float, path: str) -> list[str]:
    if isinstance(expected, dict) and isinstance(actual, dict):
        return _diff_dict(expected, actual, eps, path)
    if isinstance(expected, (list, tuple)) and isinstance(actual, (list, tuple)):
        return _diff_list(expected, actual, eps, path)
    if isinstance(expected, bool) or isinstance(actual, bool):
        return [] if expected == actual else [path]
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return [] if abs(float(expected) - float(actual)) <= eps else [path]
    return [] if expected == actual else [path]


def _diff_dict(expected: dict, actual: dict, eps: float, path: str) -> list[str]:
    if set(expected) != set(actual):
        return [path]
    return [issue for key in sorted(expected)
            for issue in _diff(expected[key], actual[key], eps,
                               f"{path}.{key}" if path else str(key))]


def _diff_list(expected: list | tuple, actual: list | tuple, eps: float,
               path: str) -> list[str]:
    if len(expected) != len(actual):
        return [path]
    return [issue for index, (left, right) in enumerate(zip(expected, actual, strict=True))
            for issue in _diff(left, right, eps, f"{path}[{index}]")]


def _match_all_openings(facades: list[SideFacade], pairs: dict[int, SideFacade],
                        eps: float) -> tuple[int, int, list[dict]]:
    matched = total = 0
    issues: list[dict] = []
    for expected in facades:
        side = expected.side.index
        answer = pairs.get(side)
        elements = answer.elements if answer is not None else []
        found, want, missed = _match_openings(expected.side.openings, elements,
                                              expected.runs, eps)
        matched += found
        total += want
        issues += [_opening_issue(side, opening) for opening in missed]
    return matched, total, issues


def _match_openings(openings: list[Opening], elements: list[Element],
                    runs: list, eps: float) -> tuple[int, int, list[Opening]]:
    candidates = [[j for j, element in enumerate(elements)
                   if _matches_opening(element, opening, runs, eps)]
                  for opening in openings]
    owner = maximum_matching(candidates)
    matched = set(owner.values())
    missed = [opening for index, opening in enumerate(openings) if index not in matched]
    return len(matched), len(openings), missed


def maximum_matching(candidates: list[list[int]]) -> dict[int, int]:
    """Максимальное взаимно однозначное паросочетание: правый узел → левый."""
    owner: dict[int, int] = {}
    for index in range(len(candidates)):
        _augment(index, candidates, owner, set())
    return owner


def _augment(index: int, candidates: list[list[int]], owner: dict[int, int],
             seen: set[int]) -> bool:
    for target in candidates[index]:
        if target in seen:
            continue
        seen.add(target)
        if target not in owner or _augment(owner[target], candidates, owner, seen):
            owner[target] = index
            return True
    return False


def _matches_opening(element: Element, opening: Opening, runs: list, eps: float) -> bool:
    clamped = parts.clamped(opening, runs)
    return (element.floor == 1 and _class_matches(opening.kind, element)
            and abs(element.x_m - clamped.x_m) <= eps
            and abs(element.w_m - clamped.width_m) <= eps)


def _class_matches(kind: OpeningKind, element: Element) -> bool:
    if kind is OpeningKind.WINDOW:
        return element.cls is ElementClass.WINDOW
    if kind in DOOR_OPENING_KINDS:
        return element.cls in DOOR_CLASSES
    return False


def _issue(rule: PlanIssueRule | Rule, side: int | None, message: str) -> dict:
    return {"rule": rule.value, "severity": Severity.ERROR.value, "side": side,
            "element": None, "message": message}


def _opening_issue(side: int, opening: Opening) -> dict:
    message = (f"проём плана {opening.kind.value} x={opening.x_m:.2f} м "
               f"шириной {opening.width_m:.2f} м пропал или смещён")
    issue = _issue(Rule.PLAN_OPENING, side, message)
    issue["opening"] = {"kind": opening.kind.value, "x_m": opening.x_m,
                        "width_m": opening.width_m}
    return issue


def _trusted_sheet(expected: FacadeSheet, pairs: dict[int, SideFacade]) -> FacadeSheet:
    facades: list[SideFacade] = []
    for facade in expected.facades:
        answer = pairs.get(facade.side.index)
        elements = answer.elements if answer is not None else []
        zones = answer.zones if answer is not None else []
        facades.append(facade.model_copy(update={"elements": elements, "zones": zones}))
    return expected.model_copy(update={"facades": facades})
