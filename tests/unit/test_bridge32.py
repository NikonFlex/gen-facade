"""gf#854 · Метрический план и потери при записи через GenPlan."""

import math

import pytest

from genfacade import config, roof
from genfacade.datasets import genplan_writer
from genfacade.plan.preprocess import ENTRANCE_WIDTH_M, preprocess
from genfacade.schema import Mode, Opening, OpeningKind, Roof, RoofKind, Side
from tools.hybrid.fresh import bridge32, transfer32


def rectangle():
    door = Opening(kind=OpeningKind.ENTRANCE, x_m=3.0, width_m=1.22)
    window = Opening(kind=OpeningKind.WINDOW, x_m=1.0, width_m=1.2)
    return [
        Side(index=0, orientation=(0, -1), length_m=8, openings=[door], has_entrance=True),
        Side(index=1, orientation=(-1, 0), length_m=6, openings=[window]),
        Side(index=2, orientation=(0, 1), length_m=8, openings=[window]),
        Side(index=3, orientation=(1, 0), length_m=6),
    ]


def test_metric_plan_and_scaled_copy():
    cfg = config.load()
    sides = rectangle()
    draft = bridge32.draft(sides, 0.18)
    reference = bridge32.metric_plan(draft, sides, Mode.WITH_OPENINGS)
    assert reference.openings[2].rect.x0_m == pytest.approx(5.8)
    assert reference.openings[1].rect.y0_m == pytest.approx(3.8)
    blind = bridge32.metric_plan(draft, sides, Mode.BLIND)
    assert sum(o.sealed for o in blind.openings) == 2
    assert sum(len(s.openings) for s in blind.sides) == 1
    svg = genplan_writer.svg(draft, cfg.synthetic.canvas)
    parsed = preprocess(svg, Mode.WITH_OPENINGS, cfg.plan)
    assert parsed.sides[0].length_m == pytest.approx(8 * ENTRANCE_WIDTH_M / 1.22)
    with pytest.raises(ValueError, match="геометрия"):
        bridge32.compare(reference.sides, parsed.sides)
    reference.sides[1].openings[0].x_m += 0.1
    with pytest.raises(ValueError, match="геометрия"):
        bridge32.compare(sides, reference.sides)


def test_refuse_slanted_or_swapped_sides():
    sides = rectangle()
    sides[1].orientation = (-0.8, 0.6)
    with pytest.raises(ValueError, match="прямоугольник"):
        bridge32.draft(sides, 0.18)


def test_reject_gap_shift_even_if_sides_unchanged():
    sides = rectangle()
    data = bridge32.draft(sides, 0.18)
    plan = bridge32.metric_plan(data, sides, Mode.WITH_OPENINGS)
    plan.openings[2].rect.x0_m += 0.001
    with pytest.raises(ValueError, match="разрывы"):
        bridge32.verify_gaps(plan)


def test_transfer_keeps_sides_and_catches_sealed_door():
    sides = rectangle()
    sides[2].openings.append(Opening(kind=OpeningKind.DOOR, x_m=4, width_m=0.9))
    draft = bridge32.draft(sides, 0.18)
    plan = bridge32.metric_plan(draft, sides, Mode.BLIND)
    other = plan.model_copy(deep=True)
    other.outline = [(x + 1, y + 3) for x, y in other.outline]
    assert transfer32.outline_error(plan, other) < 1e-9
    other.outline[0] = (9.1, 3)
    assert transfer32.outline_error(plan, other) == pytest.approx(0.1)
    # gf#855 · «Второй выход в условии и в ответе». Повторная утечка двери недопустима.
    assert not transfer32.condition_error(sides, plan.sides, Mode.BLIND)
    leaked = plan.model_copy(deep=True)
    leaked.sides[2].openings.append(sides[2].openings[-1])
    assert transfer32.condition_error(sides, leaked.sides, Mode.BLIND)
    assert not transfer32.condition_error(sides, sides, Mode.WITH_OPENINGS)
    changed = [s.model_copy(deep=True) for s in sides]
    changed[1].openings[0].x_m += 0.001
    assert transfer32.condition_error(sides, changed, Mode.WITH_OPENINGS)


def test_frame_uses_rendered_cells():
    cells = [{"x": x, "y": y} for x in (2, 3) for y in (1, 2, 3)]
    result = transfer32.frame(cells)
    assert (result.cols, result.rows) == (2, 3)
    with pytest.raises(ValueError, match="переплёт"):
        transfer32.frame(cells[:-1])


def test_missing_mode_rejected():
    assert not transfer32.modes_pass({Mode.BLIND: {"passed": True}})
    assert not transfer32.modes_pass({mode: {"passed": mode is Mode.BLIND} for mode in Mode})
    assert transfer32.modes_pass({mode: {"passed": True} for mode in Mode})


def test_roof_checks_mid_span():
    sides = rectangle()
    pitch = math.degrees(math.atan(0.5))
    slopes = roof._roof_slopes(
        [(0, 0), (-8, 0), (-8, 6), (0, 6)],
        [s.orientation for s in sides],
        {0},
        Roof(kind=RoofKind.SHED, pitch_deg=pitch),
        3,
    )
    line = roof.Roofline([(0, 0), (-8, 0), (-8, 6), (0, 6)], slopes, 3, 0.5, 0, False)
    assert transfer32.top_error(line, 0, [(0, 3), (4, 4), (8, 3)], 0) == 1
