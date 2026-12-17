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
