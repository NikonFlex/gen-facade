"""TDD-тесты replay и строгих метрик Блока 4 (gf#862, parser/replay.py)."""

from tools.hybrid.gf862.parser import replay
from tools.hybrid.gf862.parser.schema import NumberKind, NumericConstraint, UnitKind


def test_tolerance_by_kind_matches_protocol() -> None:
    assert replay.tolerance_for_kind(NumberKind.WIDTH_M.value) == 0.01
    assert replay.tolerance_for_kind(NumberKind.HEIGHT_M.value) == 0.01
    assert replay.tolerance_for_kind(NumberKind.SILL_M.value) == 0.01
    assert replay.tolerance_for_kind(NumberKind.GAP_M.value) == 0.01
    assert replay.tolerance_for_kind(NumberKind.PLINTH_M.value) == 0.01
    assert replay.tolerance_for_kind(NumberKind.SPACING_MM.value) == 1.0
    assert replay.tolerance_for_kind(NumberKind.LUX.value) == 1.0
    assert replay.tolerance_for_kind(NumberKind.RAYS.value) == 1.0


def test_hybrid_number_match_enforces_unit_tolerance_and_both_bounds() -> None:
    gold_w = [{"kind": "width_m", "unit": "m", "min": 1.85, "max": 1.85}]
    # 0.011m must FAIL strict +-0.01m tolerance (old eval.py accepted <=0.011).
    bad_w = [NumericConstraint(NumberKind.WIDTH_M, UnitKind.M, 1.861, 1.861)]
    assert replay.match_typed_numbers(gold_w, bad_w) is False

    ok_w = [NumericConstraint(NumberKind.WIDTH_M, UnitKind.M, 1.859, 1.859)]
    assert replay.match_typed_numbers(gold_w, ok_w) is True

    # Wrong unit must FAIL even if numeric value matches.
    wrong_unit = [NumericConstraint(NumberKind.WIDTH_M, UnitKind.MM, 1.85, 1.85)]
    assert replay.match_typed_numbers(gold_w, wrong_unit) is False

    # Spacing in mm allows +-1 mm, not +-0.011.
    gold_sp = [{"kind": "spacing_mm", "unit": "mm", "min": 80.0, "max": 80.0}]
    ok_sp = [NumericConstraint(NumberKind.SPACING_MM, UnitKind.MM, 81.0, 81.0)]
    bad_sp = [NumericConstraint(NumberKind.SPACING_MM, UnitKind.MM, 81.5, 81.5)]
    assert replay.match_typed_numbers(gold_sp, ok_sp) is True
    assert replay.match_typed_numbers(gold_sp, bad_sp) is False

    # Range check must verify BOTH min and max.
    gold_rng = [{"kind": "width_m", "unit": "m", "min": 2.0, "max": 2.6}]
    half_rng = [NumericConstraint(NumberKind.WIDTH_M, UnitKind.M, 2.0, 2.0)]
    full_rng = [NumericConstraint(NumberKind.WIDTH_M, UnitKind.M, 2.0, 2.6)]
    assert replay.match_typed_numbers(gold_rng, half_rng) is False
    assert replay.match_typed_numbers(gold_rng, full_rng) is True

    # Extra unrequested number must fail exact match.
    extra = [
        NumericConstraint(NumberKind.WIDTH_M, UnitKind.M, 1.85, 1.85),
        NumericConstraint(NumberKind.LUX, UnitKind.LUX, 300.0, None),
    ]
    assert replay.match_typed_numbers(gold_w, extra) is False


def test_pure_scalar_match_forbids_partial_and_looser_tolerance() -> None:
    gold_single = [{"kind": "width_m", "unit": "m", "min": 1.85, "max": None}]
    # 0.011m must FAIL (old eval.py used <=0.05).
    assert replay.match_scalar_number(gold_single, 1.861) is False
    assert replay.match_scalar_number(gold_single, 1.859) is True

    # Multi-number gold cannot be satisfied by a single scalar (no any() partial credit).
    gold_multi = [
        {"kind": "width_m", "unit": "m", "min": 1.4, "max": 1.4},
        {"kind": "width_m", "unit": "m", "min": 0.7, "max": 0.7},
    ]
    assert replay.match_scalar_number(gold_multi, 1.4) is False

    # Non-degenerate range [2.0, 2.6] cannot be satisfied by a single scalar.
    gold_rng = [{"kind": "width_m", "unit": "m", "min": 2.0, "max": 2.6}]
    assert replay.match_scalar_number(gold_rng, 2.0) is False

    # Zero lower bound must NOT be treated as falsy.
    gold_zero = [{"kind": "sill_m", "unit": "m", "min": 0.0, "max": None}]
    assert replay.match_scalar_number(gold_zero, 0.005) is True
    assert replay.match_scalar_number(gold_zero, 0.5) is False

    # lux/rays tolerances are +-1.0.
    gold_lux = [{"kind": "lux", "unit": "lux", "min": 300.0, "max": None}]
    assert replay.match_scalar_number(gold_lux, 300.9) is True
    assert replay.match_scalar_number(gold_lux, 301.2) is False


def test_row_all_exact_checks_flags_links_numbers_refusal_and_exceptions() -> None:
    # Exception row with wrong extra flag (has_round=1) must NOT count as exception_exact or ok.
    assert (
        replay.is_exception_exact(
            flags_ok=False,
            links_ok=True,
            num_ok_eff=True,
            refusal_ok=True,
        )
        is False
    )
    assert (
        replay.is_exception_exact(
            flags_ok=True,
            links_ok=True,
            num_ok_eff=True,
            refusal_ok=True,
        )
        is True
    )
