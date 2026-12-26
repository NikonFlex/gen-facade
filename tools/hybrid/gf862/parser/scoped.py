"""Детерминированный пост-этап после parse_text: зоны и области исключений (gf#862 Блок 4)."""

import argparse
import hashlib
import json
import re
from enum import StrEnum
from pathlib import Path
from typing import Any

from .rules import _FEATURE_WORDS, _extract_feature, _normalize, parse_text
from .schema import ConstraintPolarity, RefusalCode, UnitKind

BEARING_RESERVE_M = 0.15

_ZONE_PATTERNS = (
    (re.compile(r"цокол\w*"), "plinth"),
    (re.compile(r"карниз\w*"), "cornice"),
    (re.compile(r"вход\w*|тамбур\w*"), "entry"),
    (re.compile(r"лестниц\w*"), "stair"),
    (re.compile(r"верх\w*"), "upper_wall"),
    (re.compile(r"стен\w*|фасад\w*"), "wall"),
)

_TEXT_ZONE_RE = re.compile(
    r"(?:в\s+зоне|в\s+простенке|свободн\w*\s+зон\w*|проем\s+под)\s+"
    r"(-?\d+(?:[.,]\d+)?)\s*(мм|см|м)\b"
)
_ROUND_SIZE_RE = re.compile(
    r"(?:диаметр\w*|круг\w*|окн\w*|иллюминатор\w*)\s*(?:диаметр\w*\s*)?"
    r"(-?\d+(?:[.,]\d+)?)\s*(мм|см|м)\b"
)


class ScopeZone(StrEnum):
    WALL = "wall"
    PLINTH = "plinth"
    CORNICE = "cornice"
    UPPER_WALL = "upper_wall"
    ENTRY_ZONE = "entry_zone"
    STAIR_ZONE = "stair_zone"


class ScopedStatus(StrEnum):
    OK = "ok_scoped"
    CONFLICT = "conflict_scoped"
    ALLOWED_EXCEPTION = "allowed_exception"
    FORBIDDEN = "forbidden"


class ScopedConflictCode(StrEnum):
    NONE = "no_scoped_conflict"
    DIAMETER_EXCEEDS_ZONE = "diameter_exceeds_zone"
    DIAMETER_EXCEEDS_WALL_NET_WIDTH = "diameter_exceeds_wall_net_width"
    PARSER_REFUSAL = "parser_refusal"
    FEATURE_FORBIDDEN_IN_ZONE = "feature_forbidden_in_zone"
    NON_POSITIVE_ZONE = "non_positive_zone"


def _unit_to_meters(value: float, unit_tok: str) -> float:
    if unit_tok == "мм":
        return round(value / 1000.0, 6)
    if unit_tok == "см":
        return round(value / 100.0, 6)
    return round(value, 6)


def _extract_zone_from_text(norm_text: str) -> float | None:
    match = _TEXT_ZONE_RE.search(norm_text)
    if match is None:
        return None
    return _unit_to_meters(float(match.group(1).replace(",", ".")), match.group(2))


def _extract_requested_diameter(norm_text: str, spec_numbers: list[Any]) -> float | None:
    match = _ROUND_SIZE_RE.search(norm_text)
    if match is not None:
        return _unit_to_meters(float(match.group(1).replace(",", ".")), match.group(2))
    zone_val = _extract_zone_from_text(norm_text)
    for num in spec_numbers:
        if num.unit is UnitKind.M and num.min_val is not None:
            if zone_val is None or abs(num.min_val - zone_val) > 1e-6:
                return float(num.min_val)
    return None


def _resolve_limit(
    norm_text: str,
    free_zone_m: float | None,
    wall_width_m: float | None,
    bearing_reserve_m: float,
) -> tuple[float | None, str, ScopedConflictCode]:
    if free_zone_m is not None:
        return (
            round(float(free_zone_m), 6),
            "free_zone_param",
            ScopedConflictCode.DIAMETER_EXCEEDS_ZONE,
        )
    if wall_width_m is not None:
        net = round(float(wall_width_m) - 2.0 * float(bearing_reserve_m), 6)
        return net, "wall_width_minus_bearings", ScopedConflictCode.DIAMETER_EXCEEDS_WALL_NET_WIDTH
    zone_txt = _extract_zone_from_text(norm_text)
    if zone_txt is not None:
        return zone_txt, "text_zone", ScopedConflictCode.DIAMETER_EXCEEDS_ZONE
    return None, "unspecified", ScopedConflictCode.NONE


def check_round_opening_fit(
    text: str,
    *,
    free_zone_m: float | None = None,
    wall_width_m: float | None = None,
    bearing_reserve_m: float = BEARING_RESERVE_M,
) -> dict[str, Any]:
    """Проверяет диаметр круглого проёма против зоны/опор без автосжатия после parse_text."""
    spec = parse_text(text)
    norm = _normalize(text)
    requested = _extract_requested_diameter(norm, spec.numbers)
    allowed_max, source, exceed_code = _resolve_limit(
        norm, free_zone_m, wall_width_m, bearing_reserve_m
    )
    status = ScopedStatus.OK
    code = ScopedConflictCode.NONE
    applied: float | None = requested
    reason = "within_context_limit"

    if spec.refusal is not RefusalCode.NONE:
        status = ScopedStatus.CONFLICT
        code = ScopedConflictCode.PARSER_REFUSAL
        applied = None
        reason = f"parse_text_refusal:{spec.refusal.value}"
    elif allowed_max is not None and allowed_max <= 0.0:
        status = ScopedStatus.CONFLICT
        code = ScopedConflictCode.NON_POSITIVE_ZONE
        applied = None
        reason = "allowed_zone_non_positive"
    elif requested is not None and allowed_max is not None and requested > allowed_max + 1e-9:
        status = ScopedStatus.CONFLICT
        code = exceed_code
        applied = None
        reason = f"requested_{requested}_exceeds_allowed_{allowed_max}"

    return {
        "text": text,
        "parsed_refusal": spec.refusal.value,
        "parsed_overrides": [o.value for o in spec.overrides],
        "parsed_numbers": [
            {"kind": n.kind.value, "unit": n.unit.value, "min": n.min_val, "max": n.max_val}
            for n in spec.numbers
        ],
        "requested_diameter_m": requested,
        "allowed_max_m": allowed_max,
        "limit_source": source,
        "bearing_reserve_m": float(bearing_reserve_m),
        "status": status.value,
        "conflict_code": code.value,
        "auto_shrink": False,
        "applied_diameter_m": applied,
        "reason": reason,
    }


def _zone_name_from_clause(clause_text: str) -> str | None:
    mapping = {
        "plinth": ScopeZone.PLINTH.value,
        "cornice": ScopeZone.CORNICE.value,
        "entry": ScopeZone.ENTRY_ZONE.value,
        "stair": ScopeZone.STAIR_ZONE.value,
        "upper_wall": ScopeZone.UPPER_WALL.value,
        "wall": ScopeZone.WALL.value,
    }
    for pattern, key in _ZONE_PATTERNS:
        if pattern.search(clause_text):
            return mapping[key]
    return None


def build_feature_scope(text: str) -> dict[str, Any]:
    """Строит формальную область запрета и исключений поверх вывода rules.parse_text."""
    spec = parse_text(text)
    forbid_features = sorted(
        {c.feature for c in spec.clauses if c.polarity is ConstraintPolarity.FORBID and c.feature}
    )
    except_zones = sorted(
        {
            z
            for c in spec.clauses
            if c.polarity is ConstraintPolarity.EXCEPT
            and (z := _zone_name_from_clause(c.text)) is not None
        }
    )
    return {
        "text": text,
        "parsed_refusal": spec.refusal.value,
        "parsed_has_forbid": spec.has_forbid,
        "parsed_has_except": spec.has_except,
        "forbid_features": forbid_features,
        "except_zones": except_zones,
    }


def _normalize_feature(feature: str) -> str:
    norm = _normalize(feature)
    extracted = _extract_feature(norm)
    if extracted is not None:
        return extracted
    for stem in _FEATURE_WORDS:
        if stem in norm:
            return stem
    return norm


def apply_feature_to_zone(
    scope: dict[str, Any],
    zone: ScopeZone,
    feature: str,
) -> dict[str, Any]:
    """Применяет правило запрета/исключения к конкретному участку стены."""
    stem = _normalize_feature(feature)
    if stem in scope["forbid_features"]:
        if zone.value in scope["except_zones"]:
            return {
                "zone": zone.value,
                "feature": feature,
                "feature_stem": stem,
                "allowed": True,
                "status": ScopedStatus.ALLOWED_EXCEPTION.value,
                "conflict_code": ScopedConflictCode.NONE.value,
            }
        return {
            "zone": zone.value,
            "feature": feature,
            "feature_stem": stem,
            "allowed": False,
            "status": ScopedStatus.FORBIDDEN.value,
            "conflict_code": ScopedConflictCode.FEATURE_FORBIDDEN_IN_ZONE.value,
        }
    return {
        "zone": zone.value,
        "feature": feature,
        "feature_stem": stem,
        "allowed": True,
        "status": ScopedStatus.OK.value,
        "conflict_code": ScopedConflictCode.NONE.value,
    }


def run_demo(out_path: Path, spec_sha_path: Path) -> dict[str, Any]:
    """Выполняет открытую демонстрацию scoped.py и сохраняет вывод в scoped.json."""
    round_cases = [
        check_round_opening_fit("круг 1.6 м в зоне 1.1 м"),
        check_round_opening_fit("круглое окно диаметром 160 см", free_zone_m=1.1),
        check_round_opening_fit("круглое окно диаметром 1,6 м", wall_width_m=1.8),
        check_round_opening_fit("круглое окно диаметром 1600 мм", free_zone_m=1.6),
        check_round_opening_fit("в зоне 1,1 м круглое окно 900 мм"),
        check_round_opening_fit("круглое окно диаметром 160 см", wall_width_m=1.9),
        check_round_opening_fit("круглое окно диаметром 1,6 м", wall_width_m=0.2),
    ]
    rust_scope = build_feature_scope("без рустов, кроме цоколя")
    rust_checks = [
        apply_feature_to_zone(rust_scope, ScopeZone.WALL, "русты"),
        apply_feature_to_zone(rust_scope, ScopeZone.UPPER_WALL, "русты"),
        apply_feature_to_zone(rust_scope, ScopeZone.PLINTH, "русты"),
        apply_feature_to_zone(rust_scope, ScopeZone.WALL, "наличники"),
    ]
    entry_scope = build_feature_scope("без пилястр, кроме входной зоны")
    entry_checks = [
        apply_feature_to_zone(entry_scope, ScopeZone.WALL, "пилястры"),
        apply_feature_to_zone(entry_scope, ScopeZone.ENTRY_ZONE, "пилястры"),
    ]
    spec_sha = (
        spec_sha_path.read_text(encoding="utf-8").split()[0] if spec_sha_path.exists() else None
    )
    payload = {
        "schema": "gf862-parser-scoped-demo-v1",
        "uses_models": False,
        "bearing_reserve_m": BEARING_RESERVE_M,
        "spec_sha256_before_impl": spec_sha,
        "round_opening_cases": round_cases,
        "feature_scope_cases": [
            {"scope": rust_scope, "checks": rust_checks},
            {"scope": entry_scope, "checks": entry_checks},
        ],
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    digest = hashlib.sha256(out_path.read_bytes()).hexdigest()
    (out_path.parent / "scoped_json.sha256").write_text(
        f"{digest}  {out_path.name}\n", encoding="utf-8"
    )
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--spec-sha", type=Path, required=True)
    args = parser.parse_args()
    payload = run_demo(args.out, args.spec_sha)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
