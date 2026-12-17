"""Датчики конечного выбора на одной стене без эталонной раскладки."""

import pytest

from genfacade.schema import Element, ElementClass
from tools import dev_axes


def window():
    return Element(id="a", cls=ElementClass.WINDOW, x_m=1, y_m=0.6,
                   w_m=1.2, h_m=2.1, floor=1)


def test_rank_and_exhaustion():
    seed = window()
    options = dev_axes.options(seed, 3, True)
    assert 1 < len(options) <= 3
    assert len({(e.y_m, e.h_m) for e in options}) == len(options)
    assert all((e.x_m, e.w_m) == (seed.x_m, seed.w_m) for e in options)
    for goal in options:
        assert dev_axes.rank(options, [goal])[0] == goal
    checked = []
    with pytest.raises(dev_axes.Exhausted):
        dev_axes.choose(options, lambda e: checked.append(e), True)
    assert checked == options
    assert dev_axes.choose(options, lambda e: False, False) is None


def test_free_slot():
    options = dev_axes.options(window(), 3, False)
    assert len({e.x_m for e in options}) > 1
    assert len({e.w_m for e in options}) > 1
    assert dev_axes.choose(options, lambda e: e == options[-1], False) == options[-1]


def test_unanchored_accent(cfg):
    from genfacade.schema import MaterialZone, ZoneRole
    from tools import dev_targets

    name, split = next(iter(dev_targets._groups().items()))
    sheet = dev_targets.read_home(name, split, cfg).sheet
    wall = max(sheet.facades, key=lambda w: w.side.length_m).model_copy(deep=True)
    wall.elements = []
    accent = MaterialZone(shape=[(0.7, 0.8), (1.1, 0.8), (1.1, 1.1), (0.7, 1.1)],
                          role=ZoneRole.ACCENT, material="accent")
    wall.zones = [accent]
    assert dev_axes.supported(wall, sheet.spec, cfg) == []
    wall.elements = [window().model_copy(update={"x_m": 0.7, "w_m": 0.4})]
    assert dev_axes.supported(wall, sheet.spec, cfg) == [accent]


def test_preserve_first_floor(cfg):
    from genfacade import baselines
    from genfacade.schema import Mode
    from genfacade.train import tokens
    from tools import dev_measure, dev_targets, manual_training

    name, split = next(iter(dev_targets._groups().items()))
    sample = manual_training.link(dev_targets.read_home(name, split, cfg))[0]
    mode = Mode.WITH_OPENINGS
    walls = tokens.bare(tokens.given_sides(sample.sheet, mode))
    plan = baselines.genplan(walls, cfg)
    answer = dev_axes.select(plan, mode, plan, cfg)

    def projections(sheet):
        return [(w.side.index, e.cls, e.x_m, e.w_m) for w in sheet.facades
                for e in w.elements if e.floor == 1]

    assert projections(plan)
    assert projections(answer) == projections(plan)
    task = dev_measure.task(walls, mode)
    assert dev_measure.score(sample.sheet, answer, task)["passed"]
    assert dev_measure.score(sample.sheet, None, task)["fn"] > 0
