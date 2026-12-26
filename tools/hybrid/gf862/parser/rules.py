"""Детерминированные правила разбора сложных русских фраз (gf#862 Блок 4)."""

import re

from .schema import (
    MAX_LUX,
    MAX_RAYS,
    MAX_SPACING_MM,
    MAX_WINDOW_H_M,
    MAX_WINDOW_W_M,
    MIN_SPACING_MM,
    MIN_WINDOW_H_M,
    MIN_WINDOW_W_M,
    Clause,
    ConstraintPolarity,
    NumberKind,
    NumericConstraint,
    OverrideKind,
    RefusalCode,
    SceneConstraintSpec,
    UnitKind,
)

_NUM_WORDS = {
    "полтора": 1.5,
    "полторы": 1.5,
    "двести пятьдесят": 250.0,
    "триста": 300.0,
    "двести": 200.0,
    "сто": 100.0,
    "двадцати": 20.0,
    "двадцать": 20.0,
    "пятнадцать": 15.0,
}

_UNIT_MAP = (
    (re.compile(r"^(мм|миллиметр\w*)$"), UnitKind.MM),
    (re.compile(r"^(см|сантиметр\w*)$"), UnitKind.CM),
    (re.compile(r"^(м|метр\w*)$"), UnitKind.M),
    (re.compile(r"^(лк|люкс\w*)$"), UnitKind.LUX),
    (re.compile(r"^(точк\w*|точек|луч\w*)$"), UnitKind.RAYS),
)

_FEATURE_WORDS = (
    "пилястр",
    "колонн",
    "ставн",
    "ставен",
    "карниз",
    "руст",
    "наличник",
    "металл",
    "камен",
    "камн",
    "пояс",
    "ламел",
    "козыр",
    "декор",
)

_FORBID_RE = re.compile(
    r"\b(без|никаких|никакого|никакой|исключить|убрать|отказаться от|не ставьте|не использовать)\b"
)
_EXCEPT_RE = re.compile(r"\b(кроме|но на|но для|но в|оставить)\b")
_REQUIRE_RE = re.compile(r"\b(обязател\w*|непремен\w*|нужны|нужен|поставить)\b")
_SPLIT_RE = re.compile(r"[.;]|,\s*(?=(?:кроме|но|а)\b)", re.IGNORECASE)
_RANGE_RE = re.compile(
    r"(?:от\s+)?(-?\d+(?:[.,]\d+)?)\s*(?:до|[–—-])\s*(-?\d+(?:[.,]\d+)?)\s*"
    r"(мм|см|м|лк|люкс\w*|метр\w*|сантиметр\w*|миллиметр\w*)\b"
)
_SINGLE_NUM_RE = re.compile(
    r"(?:(не менее|не меньше|не ниже|минимум|не более|не выше|максимум|до|ровно)\s+)?"
    r"(-?\d+(?:[.,]\d+)?)\s*"
    r"(мм|см|м|лк|люкс\w*|метр\w*|сантиметр\w*|миллиметр\w*|точк\w*|точек|луч\w*)\b"
)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower().replace("ё", "е")).strip()


def _replace_number_words(text: str) -> str:
    out = text
    for word, value in _NUM_WORDS.items():
        if word in out:
            num_str = str(int(value)) if value.is_integer() else str(value)
            out = out.replace(word, num_str)
    return out


def _detect_unit(token: str) -> UnitKind | None:
    for pattern, unit in _UNIT_MAP:
        if pattern.match(token):
            return unit
    return None


def _to_float(raw: str) -> float:
    return float(raw.replace(",", "."))


def _infer_kind(clause: str, unit: UnitKind) -> NumberKind:
    if unit is UnitKind.LUX:
        return NumberKind.LUX
    if unit is UnitKind.RAYS:
        return NumberKind.RAYS
    if "шаг" in clause:
        return NumberKind.SPACING_MM
    if "подокон" in clause:
        return NumberKind.SILL_M
    if "цокол" in clause:
        return NumberKind.PLINTH_M
    if "зазор" in clause:
        return NumberKind.GAP_M
    if "высот" in clause or "высокое" in clause:
        return NumberKind.HEIGHT_M
    return NumberKind.WIDTH_M


def _convert_value(value: float, unit: UnitKind, kind: NumberKind) -> tuple[float, UnitKind]:
    if kind is NumberKind.SPACING_MM:
        return (value * 10.0 if unit is UnitKind.CM else value), UnitKind.MM
    if unit is UnitKind.MM:
        return round(value / 1000.0, 4), UnitKind.M
    if unit is UnitKind.CM:
        return round(value / 100.0, 4), UnitKind.M
    return value, unit


def _extract_feature(text: str) -> str | None:
    for stem in _FEATURE_WORDS:
        if stem in text:
            return "камен" if stem == "камн" else ("ставн" if stem == "ставен" else stem)
    return None


def _extract_override(text: str) -> OverrideKind | None:
    if re.search(r"кругл\w*\s+(?:окн|проем)|иллюминатор", text):
        return OverrideKind.ROUND_WINDOW
    if re.search(
        r"витраж\s+во\s+всю|остеклен\w*\s+(?:во\s+всю|на\s+весь)|панорам\w*\s+на\s+весь", text
    ):
        return OverrideKind.FULL_SPAN_GLAZING
    if re.search(r"\bшаг(?:ом)?\b", text):
        return OverrideKind.TEXTURE_SPACING
    return None


def split_clauses(text: str) -> list[str]:
    norm = _normalize(text)
    parts = [p.strip() for p in _SPLIT_RE.split(norm) if p.strip()]
    return parts or [norm]


def _extract_numbers_from_clause(clause: str) -> list[NumericConstraint]:
    prepared = _replace_number_words(clause)
    found: list[NumericConstraint] = []
    consumed: list[tuple[int, int]] = []
    for match in _RANGE_RE.finditer(prepared):
        unit = _detect_unit(match.group(3))
        if unit is None:
            continue
        kind = _infer_kind(prepared, unit)
        lo, target_unit = _convert_value(_to_float(match.group(1)), unit, kind)
        hi, _ = _convert_value(_to_float(match.group(2)), unit, kind)
        found.append(NumericConstraint(kind, target_unit, lo, hi))
        consumed.append(match.span())
    for match in _SINGLE_NUM_RE.finditer(prepared):
        if any(a <= match.start() < b for a, b in consumed):
            continue
        unit = _detect_unit(match.group(3))
        if unit is None:
            continue
        kind = _infer_kind(prepared, unit)
        val, target_unit = _convert_value(_to_float(match.group(2)), unit, kind)
        qual = match.group(1) or ""
        if qual in ("не менее", "не меньше", "не ниже", "минимум"):
            found.append(NumericConstraint(kind, target_unit, val, None))
        elif qual in ("не более", "не выше", "максимум", "до"):
            found.append(NumericConstraint(kind, target_unit, None, val))
        else:
            found.append(NumericConstraint(kind, target_unit, val, val))
    return found


def _is_number_impossible(num: NumericConstraint) -> bool:
    if num.min_val is not None and num.max_val is not None and num.min_val > num.max_val:
        return True
    vals = [v for v in (num.min_val, num.max_val) if v is not None]
    if any(v <= 0.0 for v in vals) and num.kind is not NumberKind.RAYS:
        return True
    limits = {
        NumberKind.WIDTH_M: (MIN_WINDOW_W_M, MAX_WINDOW_W_M),
        NumberKind.HEIGHT_M: (MIN_WINDOW_H_M, MAX_WINDOW_H_M),
        NumberKind.SPACING_MM: (MIN_SPACING_MM, MAX_SPACING_MM),
        NumberKind.LUX: (1.0, MAX_LUX),
        NumberKind.RAYS: (0.0, MAX_RAYS),
    }
    if num.kind not in limits:
        return False
    lo, hi = limits[num.kind]
    return any(v < lo or v > hi for v in vals)


def _classify_clause(text: str) -> Clause:
    override = _extract_override(text)
    feature = _extract_feature(text)
    if _EXCEPT_RE.search(text) and not _REQUIRE_RE.search(text):
        return Clause(text, ConstraintPolarity.EXCEPT, feature, override)
    if _FORBID_RE.search(text):
        return Clause(text, ConstraintPolarity.FORBID, feature, override)
    return Clause(text, ConstraintPolarity.REQUIRE, feature, override)


def _detect_conflict(clauses: list[Clause]) -> bool:
    forbidden = {
        c.feature for c in clauses if c.polarity is ConstraintPolarity.FORBID and c.feature
    }
    required = {
        c.feature
        for c in clauses
        if c.polarity is ConstraintPolarity.REQUIRE and c.feature and _REQUIRE_RE.search(c.text)
    }
    return bool(forbidden & required)


def parse_text(text: str) -> SceneConstraintSpec:
    """Разбирает русскую фразу в типизированный контракт ограничений без вызова моделей."""
    raw_clauses = split_clauses(text)
    clauses = [_classify_clause(c) for c in raw_clauses]
    numbers = [n for c in raw_clauses for n in _extract_numbers_from_clause(c)]
    overrides = sorted(
        {c.override for c in clauses if c.override is not None},
        key=lambda item: item.value,
    )
    has_forbid = any(c.polarity is ConstraintPolarity.FORBID for c in clauses)
    has_except = any(c.polarity is ConstraintPolarity.EXCEPT for c in clauses)
    has_conflict = _detect_conflict(clauses)
    has_impossible = any(_is_number_impossible(n) for n in numbers)
    refusal = (
        RefusalCode.IMPOSSIBLE_SIZE
        if has_impossible
        else (RefusalCode.CONFLICTING_CLAUSE if has_conflict else RefusalCode.NONE)
    )
    return SceneConstraintSpec(
        text=text,
        clauses=clauses,
        numbers=numbers,
        overrides=overrides,
        has_forbid=has_forbid,
        has_except=has_except,
        has_conflict=has_conflict,
        has_impossible=has_impossible,
        refusal=refusal,
    )
