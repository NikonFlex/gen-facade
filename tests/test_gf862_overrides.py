"""TDD-тесты усиленной проверки Блока 4 (адресные User Override на выводах Multi)."""

import json
import math
from pathlib import Path

import pytest

from tools.hybrid.gf862.core.overrides import (
    DEFAULT_SPACING_MM,
    OverrideTarget,
    check_hard_gates,
    compute_addressed_penalties,
    evaluate_house_pairs,
    inject_other_wall_defect,
    run_suite,
    select_house_cases,
)
from tools.hybrid.gf862.core.verifier import verify
from tools.hybrid.gf862.parser.rules import parse_text
from tools.hybrid.gf862.parser.schema import OverrideKind, RefusalCode


def _toy_plan_and_walls() -> tuple[dict, list[dict]]:
    plan = {
        "id": "toy-ov",
        "floors": 1,
        "walls": [
            {
                "length": 10.0,
                "doors": [],
                "spans": [
                    {"lo": 0.0, "hi": 4.5, "f": 0, "room": "r0", "use": "living", "area": 18.0},
                    {"lo": 5.0, "hi": 10.0, "f": 0, "room": "r1", "use": "kitchen", "area": 16.0},
                ],
            },
            {
                "length": 8.0,
                "doors": [],
                "spans": [
                    {"lo": 0.0, "hi": 4.0, "f": 0, "room": "r2", "use": "bedroom", "area": 14.0},
                    {"lo": 4.0, "hi": 8.0, "f": 0, "room": "r3", "use": "bedroom", "area": 14.0},
                ],
            },
        ],
    }
    # row 0,1 = заголовки стен; row 2=(0,0), 3=(0,1), 4=(1,0), 5=(1,1)
    walls = [
        {
            "length": 10.0,
            "floors": 1,
            "spacing_mm": 60,
            "belt": 0.4,
            "windows": [
                {"x": 0.15, "y": 0.9, "w": 4.2, "h": 1.5, "shape": "round", "floor": 0, "row": 2},
                {"x": 6.0, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "round", "floor": 0, "row": 3},
            ],
        },
        {
            "length": 8.0,
            "floors": 1,
            "spacing_mm": 60,
            "belt": 0.4,
            "windows": [
                {"x": 1.0, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 4},
                {"x": 5.0, "y": 0.9, "w": 1.2, "h": 1.5, "shape": "rect", "floor": 0, "row": 5},
            ],
        },
    ]
    return plan, walls


def test_parse_text_commands_for_all_three_kinds() -> None:
    phrases = {
        OverrideKind.ROUND_WINDOW: "Поставь круглое окно на выбранной стене",
        OverrideKind.FULL_SPAN_GLAZING: "Сделай витраж во всю ширину пролёта на выбранной стене",
        OverrideKind.TEXTURE_SPACING: "Обшивка доской шагом 60 мм на выбранной стене",
    }
    for kind, text in phrases.items():
        spec = parse_text(text)
        assert spec.refusal is RefusalCode.NONE
        assert spec.overrides == [kind]


def test_addressed_penalty_masks_only_target_and_keeps_same_category_elsewhere() -> None:
    plan, walls = _toy_plan_and_walls()
    defected, defect_info = inject_other_wall_defect(plan, walls, target_wall=0)
    assert defect_info["wall"] == 1
    assert verify(plan, defected)["structure"] is False

    base = compute_addressed_penalties(plan, defected, active=None)
    target = OverrideTarget(kind=OverrideKind.ROUND_WINDOW, wall=0, row=2)
    masked = compute_addressed_penalties(plan, defected, active=target)

    # Целевой штраф снят до нуля, считается из геометрии: w*h*(1 - pi/4).
    expected_round_pen = 4.2 * 1.5 * (1.0 - math.pi / 4.0)
    assert base["entries"][("round_window", 0, 2)] == pytest.approx(expected_round_pen, abs=1e-9)
    assert masked["entries"][("round_window", 0, 2)] == 0.0

    # Другое круглое окно ТОЙ ЖЕ категории на row=3 сохранено без изменений.
    assert base["entries"][("round_window", 0, 3)] > 0.0
    assert masked["entries"][("round_window", 0, 3)] == base["entries"][("round_window", 0, 3)]

    # Другие категории и чужой дефект композиции не исчезли.
    assert (
        masked["entries"][("full_span_glazing", 0, 2)]
        == (base["entries"][("full_span_glazing", 0, 2)])
    )
    assert (
        masked["entries"][("texture_spacing", 0, 0)] == (base["entries"][("texture_spacing", 0, 0)])
    )
    assert (
        masked["entries"][("texture_spacing", 1, 1)] == (base["entries"][("texture_spacing", 1, 1)])
    )
    assert masked["defect_penalty"] > 0.0
    assert masked["defect_penalty"] == base["defect_penalty"]
    assert masked["defect_penalty"] == pytest.approx(defect_info["penalty"], abs=1e-9)


def test_spacing_penalty_uses_actual_delta_from_default() -> None:
    plan, walls = _toy_plan_and_walls()
    pen = compute_addressed_penalties(plan, walls, active=None)
    expected = abs(60.0 - DEFAULT_SPACING_MM) / DEFAULT_SPACING_MM
    assert pen["entries"][("texture_spacing", 0, 0)] == pytest.approx(expected, abs=1e-9)
    assert pen["entries"][("texture_spacing", 1, 1)] == pytest.approx(expected, abs=1e-9)


def test_hard_gates_block_support_violation_and_5mm_spacing_regardless_of_flag() -> None:
    plan, walls = _toy_plan_and_walls()
    for kind, row in (
        (OverrideKind.ROUND_WINDOW, 2),
        (OverrideKind.FULL_SPAN_GLAZING, 2),
        (OverrideKind.TEXTURE_SPACING, 0),
    ):
        target = OverrideTarget(kind=kind, wall=0, row=row)
        gates = check_hard_gates(plan, walls, target)
        assert gates["base_ok"] is True
        assert gates["support_violation_blocked_without_flag"] is True
        assert gates["support_violation_blocked_with_flag"] is True
        assert "span_bounds" in gates["support_error_codes"]
        if kind is OverrideKind.TEXTURE_SPACING:
            assert gates["spacing_5mm_blocked_without_flag"] is True
            assert gates["spacing_5mm_blocked_with_flag"] is True


def test_real_multi_first_house_if_present() -> None:
    exam_path = Path("outputs/gf862/data/exam.json")
    multi_path = Path("outputs/gf862/raw/multi/000.json")
    if not (exam_path.exists() and multi_path.exists()):
        pytest.skip("multi/000.json or exam.json absent")
    exam = {p["id"]: p for p in json.loads(exam_path.read_text(encoding="utf-8"))}
    multi = json.loads(multi_path.read_text(encoding="utf-8"))
    plan = exam[multi["id"]]
    cases = select_house_cases(plan, multi["samples"])
    assert len(cases) == 3
    results = evaluate_house_pairs(plan, multi)
    assert len(results) == 3
    for row in results:
        assert row["passed"] is True
        assert row["target_masked_only"] is True
        assert row["same_category_other_kept"] is True
        assert row["other_categories_kept"] is True
        assert row["foreign_defect_kept"] is True
        assert row["hard_gates"]["support_violation_blocked_with_flag"] is True


def test_run_suite_smoke_on_two_houses_if_present(tmp_path: Path) -> None:
    exam_path = Path("outputs/gf862/data/exam.json")
    multi_dir = Path("outputs/gf862/raw/multi")
    if not (exam_path.exists() and (multi_dir / "000.json").exists()):
        pytest.skip("outputs/gf862 raw multi absent")
    raw, summary = run_suite(exam_path, multi_dir, max_houses=2)
    assert summary["houses_evaluated"] == 2
    assert summary["pairs_total"] == 6
    assert summary["pairs_passed"] == 6
    assert len(raw["pairs"]) == 6
