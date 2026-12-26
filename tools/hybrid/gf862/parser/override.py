"""Парные проверки избирательности User Override по трём типам (gf#862 Блок 4)."""

from dataclasses import dataclass

from .schema import MAX_SPACING_MM, MIN_PIER_GAP_M, MIN_SPACING_MM, OverrideKind


@dataclass(frozen=True)
class OverrideCase:
    kind: OverrideKind
    target_id: str
    shape_penalty: float
    span_penalty: float
    spacing_penalty: float
    other_rhythm_penalty: float
    pier_gap_m: float
    spacing_mm: float
    bad_pier_gap_m: float
    bad_spacing_mm: float


def make_paired_case(kind: OverrideKind) -> OverrideCase:
    """Создаёт контрольную пару по одному из трёх типов User Override."""
    if kind is OverrideKind.ROUND_WINDOW:
        return OverrideCase(kind, "stair_w0", 2.5, 0.0, 0.0, 1.2, 0.65, 60.0, 0.15, 60.0)
    if kind is OverrideKind.FULL_SPAN_GLAZING:
        return OverrideCase(kind, "living_w0", 0.0, 3.0, 0.0, 1.4, 0.60, 60.0, 0.10, 60.0)
    return OverrideCase(kind, "wall_front", 0.0, 0.0, 2.2, 1.1, 0.55, 60.0, 0.55, 5.0)


def compute_soft_penalty(
    case: OverrideCase, active_override: OverrideKind | None
) -> dict[str, float]:
    """Снимает только целевой локальный мягкий стилевой штраф при совпадении OverrideKind."""
    return {
        "shape": 0.0 if active_override is OverrideKind.ROUND_WINDOW else case.shape_penalty,
        "span": 0.0 if active_override is OverrideKind.FULL_SPAN_GLAZING else case.span_penalty,
        "spacing": 0.0 if active_override is OverrideKind.TEXTURE_SPACING else case.spacing_penalty,
        "other_rhythm": case.other_rhythm_penalty,
    }


def check_physical_hard(pier_gap_m: float, spacing_mm: float) -> tuple[bool, list[str]]:
    """Независимый физический запрет: флаг User Override не может его ослабить."""
    reasons: list[str] = []
    if pier_gap_m < MIN_PIER_GAP_M:
        reasons.append(f"pier_gap_below_{MIN_PIER_GAP_M}m")
    if spacing_mm < MIN_SPACING_MM or spacing_mm > MAX_SPACING_MM:
        reasons.append("spacing_out_of_physical_bounds")
    return not reasons, reasons


def evaluate_pair(case: OverrideCase) -> dict[str, object]:
    base_soft = compute_soft_penalty(case, None)
    over_soft = compute_soft_penalty(case, case.kind)
    target_key = {
        OverrideKind.ROUND_WINDOW: "shape",
        OverrideKind.FULL_SPAN_GLAZING: "span",
        OverrideKind.TEXTURE_SPACING: "spacing",
    }[case.kind]
    phys_ok, phys_violations = check_physical_hard(case.pier_gap_m, case.spacing_mm)
    bad_ok, bad_reasons = check_physical_hard(case.bad_pier_gap_m, case.bad_spacing_mm)
    target_masked = base_soft[target_key] > 0.0 and over_soft[target_key] == 0.0
    other_style_kept = over_soft["other_rhythm"] == base_soft["other_rhythm"] > 0.0
    physics_blocked = phys_ok and (not bad_ok)
    return {
        "kind": case.kind.value,
        "target_id": case.target_id,
        "base_soft": base_soft,
        "override_soft": over_soft,
        "base_soft_total": round(sum(base_soft.values()), 4),
        "override_soft_total": round(sum(over_soft.values()), 4),
        "base_phys_ok": phys_ok,
        "base_phys_violations": phys_violations,
        "bad_phys_ok": bad_ok,
        "bad_phys_violations": bad_reasons,
        "target_masked": target_masked,
        "other_style_kept": other_style_kept,
        "physics_blocked_on_bad": physics_blocked,
        "bad_reasons": bad_reasons,
        "passed": target_masked and other_style_kept and physics_blocked,
    }
