"""gf#854 · Метрический план и потери при записи через GenPlan."""

import pytest

from genfacade import config
from genfacade.datasets import genplan_writer
from genfacade.plan.preprocess import ENTRANCE_WIDTH_M, preprocess
from genfacade.schema import Mode, Opening, OpeningKind, Side
from tools.hybrid.fresh import bridge32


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
