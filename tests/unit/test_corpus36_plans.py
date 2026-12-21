"""gf#858 · Контур GenPlan, входной масштаб и видимые проёмы."""

import math

import pytest

from genfacade.plan.preprocess import preprocess
from genfacade.schema import EPS, Mode, OpeningKind, Source
from tools.hybrid.fresh.corpus36 import plans
from tools.hybrid.fresh.pilot33.check import Reject

FORMS = (
    [(0, 0), (12, 0), (12, 10), (0, 10)],
    [(0, 0), (12, 0), (12, 5.1), (4.68, 5.1), (4.68, 10), (0, 10)],
    [(0, 0), (12, 0), (12, 10), (8, 10), (8, 5.1), (4, 5.1), (4, 10), (0, 10)],
)


def _house(pts, exit_width):
    walls = []
    for i, start in enumerate(pts):
        end = pts[(i + 1) % len(pts)]
        openings = [dict(kind="window", b=0.9, u=1.29341, width=1.2081)]
        walls.append(dict(index=i, start=start, end=end, openings=openings))
    walls[0]["openings"].extend(
        [dict(kind="entry", b=0, u=6, width=0.90), dict(kind="window", b=3.9, u=5, width=1.6)]
    )
    walls[-2]["openings"].append(dict(kind="exit", b=0, u=2.95, width=exit_width))
    return dict(
        c=dict(level=3), walls=walls, r=dict(thickness=0.18), storeys=[dict(pts=pts, floor=1)]
    )


@pytest.mark.parametrize("pts", FORMS)
@pytest.mark.parametrize("exit_width", [0.90, 1.20])
def test_external_plan(cfg, pts, exit_width):
    svg, parsed = plans.make(_house(pts, exit_width), cfg)
    for mode in Mode:
        plan = parsed[mode]
        assert plan.source is Source.SYNTHETIC
        assert preprocess(svg, mode, cfg.plan).sides == plan.sides
        assert plan.sides[0].has_entrance and len(plan.sides) == len(pts)
        assert len(plan.openings) == len(pts) + 2
        for i, side in enumerate(plan.sides):
            assert side.index == i and not side.forbidden
            assert abs(side.length_m - math.dist(pts[-i], pts[1 - i])) <= EPS
            windows = [o for o in side.openings if o.kind is OpeningKind.WINDOW]
            if mode is Mode.BLIND:
                assert not windows
            else:
                (window,) = windows
                assert abs(window.x_m - (1.29341 - 1.2081 / 2)) <= EPS
        doors = [o for s in plan.sides for o in s.openings if o.kind is OpeningKind.DOOR]
        assert len(doors) == int(mode is Mode.WITH_OPENINGS)
        assert sum(o.sealed for o in plan.openings) == (len(pts) + 1 if mode is Mode.BLIND else 0)


@pytest.mark.parametrize("width", [1.22, 0.80])
def test_wrong_scale(cfg, width):
    house = _house(FORMS[0], 1.20)
    house["walls"][0]["openings"][1]["width"] = width
    with pytest.raises(Reject, match="entrance"):
        plans.make(house, cfg)


def test_lost_window(cfg):
    house = _house(FORMS[2], 1.20)
    house["walls"][3]["openings"][0]["width"] = 0.12
    with pytest.raises(Reject):
        plans.make(house, cfg)


def test_unassigned_window(cfg):
    house = _house(FORMS[1], 1.20)
    house["walls"][1]["openings"][0]["u"] = 20
    with pytest.raises(Reject, match="plan_count"):
        plans.make(house, cfg)
