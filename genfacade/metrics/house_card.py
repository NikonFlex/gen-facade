"""Расширяемая карточка одного дома (`evaluation: Метрики одной командой`, gf#677).

Реестр проверок хранит метаданные (id, версия, единицы, направление, серьёзность) и чистую
функцию вычисления. Профиль — именованный набор проверок: v2 расширяет v1 долей остекления.
Ввод-вывод и разбор файлов — в `tools.house_card`, здесь только чистые отчёты.
"""

from collections import Counter
from collections.abc import Callable
from enum import StrEnum
from typing import NamedTuple
from xml.etree import ElementTree

import shapely
from shapely.errors import GEOSException

from genfacade.config import Config
from genfacade.metrics.house_plan import PlanReport, same_polygon, verify_plan
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    Element,
    ElementClass,
    FacadeSheet,
    MaterialZone,
    Mode,
    Rule,
    Severity,
    Violation,
)
from genfacade.train.tokens import given_sides
from genfacade.unfold import silhouette
from genfacade.validate import validate

_PASSED = "passed"
_JSON = "json"
_SVG = "svg"
_WINDOWS = "windows"
_ERROR = Severity.ERROR.value
_CORE_ERRORS = (ValueError, KeyError, TypeError, ZeroDivisionError, RuntimeError, GEOSException)
_PARSE_ERRORS = (
    ElementTree.ParseError, KeyError, ValueError, TypeError, IndexError, AttributeError,
)


class CardStatus(StrEnum):
    PASSED = _PASSED
    MISSING = "missing"
    REFUSED = "refused"
    UNREADABLE = "unreadable"
    INCOMPLETE = "incomplete"
    GEOMETRY_ERROR = "geometry_error"
    SVG_ERROR = "svg_error"
    PLAN_ERROR = "plan_error"
    UNVERIFIED = "unverified"


class Profile(StrEnum):
    V1 = "v1"
    V2 = "v2"


class CheckId(StrEnum):
    SIDES = "sides"
    OPENINGS = "openings"
    JSON = _JSON
    SVG = _SVG
    WINDOWS = _WINDOWS
    GLAZING = "glazing"


class CheckDirection(StrEnum):
    HIGHER_IS_BETTER = "higher_is_better"
    LOWER_IS_BETTER = "lower_is_better"
    DESCRIPTIVE = "descriptive"


class CardRule(StrEnum):
    SVG_MISMATCH = "svg_mismatch"
    VALIDATOR_ERROR = "validator_error"
    SVG_VALIDATOR_ERROR = "svg_validator_error"
    SVG_READ = "svg_read"
    SVG_RENDER = "svg_render"


PLAN_RULES = frozenset({Rule.PLAN_OPENING, Rule.FORBIDDEN, Rule.CORNER})
PLAN_RULE_VALUES = frozenset(rule.value for rule in PLAN_RULES)


class CheckOutcome(NamedTuple):
    value: float | int | None
    applicable: bool
    numerator: float | int | None
    denominator: float | int | None
    issues: list[dict]


class CardContext(NamedTuple):
    answer: FacadeSheet
    trusted: FacadeSheet
    reference: FacadeSheet | None
    plan: PlanReport | None
    json_issues: list[dict]
    svg_issues: list[dict]


class CardRequest(NamedTuple):
    task_id: str
    profile: Profile
    mode: Mode
    answer_status: CardStatus | None
    answer: FacadeSheet | None
    answer_reason: str | None
    reference: FacadeSheet | None
    reference_error: str | None
    supplied_svg: str | None
    svg_error: str | None
    cfg: Config


class CheckSpec(NamedTuple):
    check_id: CheckId
    version: str
    unit: str
    direction: CheckDirection
    severity: Severity
    compute: Callable[[CardContext], CheckOutcome]


def _issue(rule: Rule | CardRule | str, message: str, side: int | None = None,
           element: str | None = None) -> dict:
    code = rule.value if isinstance(rule, StrEnum) else str(rule)
    return {"rule": code, "severity": _ERROR, "side": side,
            "element": element, "message": message}


def _error_issues(issues: list[dict]) -> list[dict]:
    return [issue for issue in issues if issue["severity"] == _ERROR]


def _merge_issues(*groups: list[dict]) -> list[dict]:
    seen: set[tuple] = set()
    out: list[dict] = []
    for issue in (item for group in groups for item in group):
        key = tuple(issue[name] for name in ("rule", "severity", "side", "element", "message"))
        if key not in seen:
            seen.add(key)
            out.append(issue)
    return out


def _empty_check(issues: list[dict] | None = None) -> CheckOutcome:
    return CheckOutcome(None, False, None, None, [] if issues is None else issues)


def _plan_context(ctx: CardContext) -> PlanReport | None:
    if ctx.reference is None or ctx.plan is None:
        return None
    return ctx.plan


def _plan_side_issues(plan: PlanReport) -> list[dict]:
    return [issue for issue in plan.plan_issues if issue["rule"] != Rule.PLAN_OPENING.value]


def _plan_opening_issues(plan: PlanReport) -> list[dict]:
    return [issue for issue in plan.plan_issues if issue["rule"] == Rule.PLAN_OPENING.value]


def _plan_rule_issues(violations: list[dict]) -> list[dict]:
    return [issue for issue in _error_issues(violations)
            if issue["rule"] in PLAN_RULE_VALUES
            and issue["rule"] != Rule.PLAN_OPENING.value]


def _sides_check(ctx: CardContext) -> CheckOutcome:
    plan = _plan_context(ctx)
    if plan is None:
        return _empty_check()
    issues = [*plan.bundle_issues, *_plan_side_issues(plan)]
    if plan.sides_total == 0:
        return _empty_check(issues)
    return CheckOutcome(plan.sides_matched / plan.sides_total, True,
                        plan.sides_matched, plan.sides_total, issues)


def _openings_check(ctx: CardContext) -> CheckOutcome:
    plan = _plan_context(ctx)
    if plan is None or plan.openings_total == 0:
        return _empty_check()
    issues = [*_plan_opening_issues(plan), *_plan_rule_issues(ctx.json_issues)]
    return CheckOutcome(plan.openings_matched / plan.openings_total, True,
                        plan.openings_matched, plan.openings_total, issues)


def _json_check(ctx: CardContext) -> CheckOutcome:
    return CheckOutcome(len(_error_issues(ctx.json_issues)), True, None, None, ctx.json_issues)


def _svg_check(ctx: CardContext) -> CheckOutcome:
    return CheckOutcome(len(_error_issues(ctx.svg_issues)), True, None, None, ctx.svg_issues)


def _windows_check(ctx: CardContext) -> CheckOutcome:
    count = sum(element.cls is ElementClass.WINDOW
                for facade in ctx.answer.facades for element in facade.elements)
    return CheckOutcome(count, True, None, None, [])


def _wall_area(facade, eaves_m: float) -> float:
    if facade.runs:
        ring = silhouette(facade.side.length_m, eaves_m, facade.runs)
    elif facade.silhouette:
        ring = facade.silhouette
    else:
        ring = silhouette(facade.side.length_m, eaves_m, [])
    try:
        return abs(shapely.Polygon(ring).area)
    except (ValueError, TypeError, GEOSException):
        return 0.0


def _glazing_check(ctx: CardContext) -> CheckOutcome:
    sheet = ctx.answer
    window_area = sum(element.w_m * element.h_m
                      for facade in sheet.facades for element in facade.elements
                      if element.cls is ElementClass.WINDOW)
    wall_area = sum(_wall_area(facade, sheet.spec.eaves_m) for facade in sheet.facades)
    if wall_area <= 0:
        return CheckOutcome(None, False, None, None, [])
    return CheckOutcome(window_area / wall_area, True, window_area, wall_area, [])


CHECKS: dict[CheckId, CheckSpec] = {
    CheckId.SIDES: CheckSpec(CheckId.SIDES, "1", "share", CheckDirection.HIGHER_IS_BETTER,
                             Severity.ERROR, _sides_check),
    CheckId.OPENINGS: CheckSpec(CheckId.OPENINGS, "1", "share",
                                CheckDirection.HIGHER_IS_BETTER, Severity.ERROR,
                                _openings_check),
    CheckId.JSON: CheckSpec(CheckId.JSON, "1", "errors", CheckDirection.LOWER_IS_BETTER,
                            Severity.ERROR, _json_check),
    CheckId.SVG: CheckSpec(CheckId.SVG, "1", "errors", CheckDirection.LOWER_IS_BETTER,
                           Severity.ERROR, _svg_check),
    CheckId.WINDOWS: CheckSpec(CheckId.WINDOWS, "1", "windows",
                               CheckDirection.DESCRIPTIVE, Severity.WARNING, _windows_check),
    CheckId.GLAZING: CheckSpec(CheckId.GLAZING, "1", "share",
                               CheckDirection.DESCRIPTIVE, Severity.WARNING,
                               _glazing_check),
}

_V1_CHECKS = (CheckId.SIDES, CheckId.OPENINGS, CheckId.JSON, CheckId.SVG, CheckId.WINDOWS)
PROFILES: dict[Profile, tuple[CheckId, ...]] = {
    Profile.V1: _V1_CHECKS,
    Profile.V2: (*_V1_CHECKS, CheckId.GLAZING),
}


def _check_json(check_id: CheckId, outcome: CheckOutcome) -> dict:
    spec = CHECKS[check_id]
    return {"value": outcome.value, "unit": spec.unit, "applicable": outcome.applicable,
            "numerator": outcome.numerator, "denominator": outcome.denominator,
            "version": spec.version, "direction": spec.direction.value,
            "severity": spec.severity.value, "issues": outcome.issues}


def _skeleton(check_id: CheckId) -> dict:
    return _check_json(check_id, CheckOutcome(None, False, None, None, []))


def _sheet_issues(sheet: FacadeSheet, cfg: Config, error_rule: CardRule) -> list[dict]:
    try:
        found: list[Violation] = validate(sheet, cfg.checks)
    except _CORE_ERRORS as error:
        return [_issue(error_rule, f"лист не проверяется: {error}")]
    return [violation.model_dump(mode="json") for violation in found]


def _parse_svg(text: str) -> tuple[dict | None, list[dict]]:
    try:
        return parse_sheet_svg(text, unique_sides=True), []
    except _PARSE_ERRORS as error:
        return None, [_issue(Rule.SVG_PARSE, f"SVG не разбирается: {error}")]


def _render_svg(sheet: FacadeSheet, cfg: Config) -> tuple[str | None, list[dict]]:
    try:
        return sheet_svg(sheet, cfg, annotations=False), []
    except _CORE_ERRORS as error:
        return None, [_issue(CardRule.SVG_RENDER, f"SVG не отрисовался: {error}")]


def _validate_svg_parsed(parsed: dict, sheet: FacadeSheet, cfg: Config,
                         error_rule: CardRule) -> list[dict]:
    if set(parsed) != {facade.side.index for facade in sheet.facades}:
        return [_issue(CardRule.SVG_MISMATCH, "в SVG другой комплект сторон")]
    facades = []
    for facade in sheet.facades:
        elements, zones = parsed[facade.side.index]
        facades.append(facade.model_copy(update={"elements": elements, "zones": zones}))
    return _sheet_issues(sheet.model_copy(update={"facades": facades}), cfg, error_rule)


def _element_diffs(expected: Element, actual: Element, eps: float) -> list[str]:
    names = []
    if expected.cls is not actual.cls:
        names.append("cls")
    names += [name for name in ("x_m", "y_m", "w_m", "h_m")
              if abs(getattr(expected, name) - getattr(actual, name)) > eps]
    names += [name for name in ("floor", "parent", "material")
              if getattr(expected, name) != getattr(actual, name)]
    if expected.variant != actual.variant:
        names.append("variant")
    if expected.fixed != actual.fixed:
        names.append("fixed")
    return names


def _compare_elements(side: int, expected: list[Element], supplied: list[Element],
                      eps: float) -> list[dict]:
    issues: list[dict] = []
    supplied_counts = Counter(element.id for element in supplied)
    for element_id in sorted(element_id for element_id, count in supplied_counts.items()
                             if count > 1):
        issues.append(_issue(CardRule.SVG_MISMATCH,
                             f"элемент {element_id} повторяется в SVG", side, element_id))
    expected_by = {element.id: element for element in expected}
    supplied_by = {element.id: element for element in supplied}
    for element_id in sorted(set(expected_by) - set(supplied_by)):
        issues.append(_issue(CardRule.SVG_MISMATCH,
                             f"в SVG нет элемента {element_id}", side, element_id))
    for element_id in sorted(set(supplied_by) - set(expected_by)):
        issues.append(_issue(CardRule.SVG_MISMATCH,
                             f"в SVG лишний элемент {element_id}", side, element_id))
    for element_id in sorted(set(expected_by) & set(supplied_by)):
        diffs = _element_diffs(expected_by[element_id], supplied_by[element_id], eps)
        if diffs:
            issues.append(_issue(CardRule.SVG_MISMATCH,
                                 f"элемент {element_id} расходится с JSON: {', '.join(diffs)}",
                                 side, element_id))
    return issues


def _zone_equal(expected: MaterialZone, actual: MaterialZone, eps: float) -> bool:
    if expected.role is not actual.role or expected.material != actual.material:
        return False
    return same_polygon(expected.shape, actual.shape, eps)


def _compare_zones(side: int, expected: list[MaterialZone],
                   supplied: list[MaterialZone], eps: float) -> list[dict]:
    unused = set(range(len(supplied)))
    issues: list[dict] = []
    for zone in expected:
        match = next((j for j in sorted(unused)
                      if _zone_equal(zone, supplied[j], eps)), None)
        if match is None:
            issues.append(_issue(CardRule.SVG_MISMATCH,
                                 f"зона {zone.role} {zone.material} не совпадает с JSON", side))
        else:
            unused.remove(match)
    for j in sorted(unused):
        zone = supplied[j]
        issues.append(_issue(CardRule.SVG_MISMATCH,
                             f"лишняя зона {zone.role} {zone.material}", side))
    return issues


def _compare_parsed(expected: dict, supplied: dict, eps: float) -> list[dict]:
    issues: list[dict] = []
    expected_sides, supplied_sides = set(expected), set(supplied)
    for side in sorted(expected_sides - supplied_sides):
        issues.append(_issue(CardRule.SVG_MISMATCH, f"в SVG нет стороны {side}", side))
    for side in sorted(supplied_sides - expected_sides):
        issues.append(_issue(CardRule.SVG_MISMATCH, f"в SVG лишняя сторона {side}", side))
    for side in sorted(expected_sides & supplied_sides):
        expected_elements, expected_zones = expected[side]
        supplied_elements, supplied_zones = supplied[side]
        issues += _compare_elements(side, expected_elements, supplied_elements, eps)
        issues += _compare_zones(side, expected_zones, supplied_zones, eps)
    return issues


def _supplied_svg_issues(supplied_text: str, answer: FacadeSheet,
                         trusted: FacadeSheet, cfg: Config) -> list[dict]:
    expected_text, render_issues = _render_svg(answer, cfg)
    if expected_text is None:
        return render_issues
    expected, expected_issues = _parse_svg(expected_text)
    if expected is None:
        return [_issue(CardRule.SVG_RENDER,
                       f"SVG из JSON не разбирается: {expected_issues[0]['message']}")]
    supplied, parse_issues = _parse_svg(supplied_text)
    if supplied is None:
        return parse_issues
    mismatch = _compare_parsed(expected, supplied, cfg.checks.eps_m)
    if mismatch:
        return mismatch
    return _validate_svg_parsed(supplied, trusted, cfg, CardRule.SVG_VALIDATOR_ERROR)


def _generated_svg_issues(answer: FacadeSheet, trusted: FacadeSheet,
                          cfg: Config) -> list[dict]:
    text, render_issues = _render_svg(answer, cfg)
    if text is None:
        return render_issues
    parsed, parse_issues = _parse_svg(text)
    if parsed is None:
        return parse_issues
    return _validate_svg_parsed(parsed, trusted, cfg, CardRule.SVG_VALIDATOR_ERROR)


def _svg_violations(request: CardRequest, answer: FacadeSheet,
                    trusted: FacadeSheet) -> list[dict]:
    if request.svg_error is not None:
        return [_issue(CardRule.SVG_READ, f"SVG не читается: {request.svg_error}")]
    if request.supplied_svg is not None:
        return _supplied_svg_issues(request.supplied_svg, answer, trusted, request.cfg)
    return _generated_svg_issues(answer, trusted, request.cfg)


def _answer_issues(answer: FacadeSheet, trusted: FacadeSheet, reference: FacadeSheet | None,
                   mode: Mode, cfg: Config) -> list[dict]:
    groups = [_sheet_issues(given_sides(answer, mode), cfg, CardRule.VALIDATOR_ERROR)]
    if reference is not None:
        groups.append(_sheet_issues(trusted, cfg, CardRule.VALIDATOR_ERROR))
    return _merge_issues(*groups)


def _plan_failed(ctx: CardContext) -> bool:
    if ctx.reference is None or ctx.plan is None:
        return False
    plan = ctx.plan
    if plan.plan_issues or plan.openings_matched < plan.openings_total:
        return True
    return bool(_plan_rule_issues(ctx.json_issues)) or any(
        issue["rule"] in PLAN_RULE_VALUES for issue in _error_issues(ctx.json_issues))


def _geometry_failed(ctx: CardContext) -> bool:
    found = _error_issues(ctx.json_issues)
    if any(issue["rule"] not in PLAN_RULE_VALUES for issue in found):
        return True
    return ctx.reference is None and bool(found)


def _status(ctx: CardContext) -> CardStatus:
    if ctx.reference is not None and ctx.plan is not None:
        plan = ctx.plan
        if plan.bundle_issues or plan.sides_matched < plan.sides_total:
            return CardStatus.INCOMPLETE
        if _plan_failed(ctx):
            return CardStatus.PLAN_ERROR
    if _geometry_failed(ctx):
        return CardStatus.GEOMETRY_ERROR
    if _error_issues(ctx.svg_issues):
        return CardStatus.SVG_ERROR
    if ctx.reference is None:
        return CardStatus.UNVERIFIED
    return CardStatus.PASSED


def _failure_reason(status: CardStatus, checks: dict) -> str | None:
    if status is CardStatus.UNVERIFIED:
        return "нет исходного задания для проверки"
    messages: list[str] = []
    for name in ("openings", "sides", _JSON, _SVG):
        check = checks.get(name)
        if check is None:
            continue
        for issue in check["issues"]:
            message = issue.get("message")
            if not message:
                continue
            if issue.get("severity") == _ERROR:
                return str(message)
            messages.append(str(message))
    return messages[0] if messages else None


def _card(request: CardRequest, status: CardStatus, checks: dict,
          reason: str | None = None) -> dict:
    card = {"id": request.task_id, "status": status.value, "checks": checks}
    if isinstance(reason, str) and reason.strip():
        card["reason"] = reason
    return card


def evaluate_card(request: CardRequest) -> dict:
    checks_ids = PROFILES[request.profile]
    empty = {check_id.value: _skeleton(check_id) for check_id in checks_ids}
    if request.answer_status is not None or request.answer is None:
        status = request.answer_status or CardStatus.UNREADABLE
        return _card(request, status, empty, request.answer_reason)
    if request.reference_error is not None:
        return _card(request, CardStatus.UNREADABLE, empty, request.reference_error)
    answer = request.answer
    if request.reference is not None:
        plan = verify_plan(answer, request.reference, request.mode, request.cfg.checks)
        trusted = plan.trusted
    else:
        plan, trusted = None, given_sides(answer, request.mode)
    json_issues = _answer_issues(answer, trusted, request.reference, request.mode, request.cfg)
    svg_issues = _svg_violations(request, answer, trusted)
    ctx = CardContext(answer, trusted, request.reference, plan, json_issues, svg_issues)
    checks = {check_id.value: _check_json(check_id, CHECKS[check_id].compute(ctx))
              for check_id in checks_ids}
    status = _status(ctx)
    reason = request.answer_reason or request.reference_error
    if reason is None and status is not CardStatus.PASSED:
        reason = _failure_reason(status, checks)
    return _card(request, status, checks, reason)


def build_report(cards: list[dict], profile: Profile, mode: Mode) -> dict:
    ordered = sorted(cards, key=lambda card: card["id"])
    counts = Counter(card["status"] for card in ordered)
    by_status = {status.value: counts[status.value]
                 for status in CardStatus if counts[status.value]}
    summary = {"total": len(ordered), "passed": counts[CardStatus.PASSED.value],
               "by_status": by_status}
    return {"profile": profile.value, "mode": mode.value,
            "summary": summary, "cards": ordered}
