"""Проверка счётчика совпадений gf#860, включая удаление всех окон."""

from types import SimpleNamespace

from tools.hybrid.gf40.transfer import matches

from genfacade.schema import ElementClass


def example(*sides):
    window = SimpleNamespace(cls=ElementClass.WINDOW, x_m=1, y_m=1, w_m=1, h_m=1)
    return SimpleNamespace(facades=[
        SimpleNamespace(side=SimpleNamespace(index=i), elements=[window] * n)
        for i, n in enumerate(sides)
    ])


def test_one_pair_per_window_and_same_side():
    assert matches(example(2, 1), example(1, 0), ElementClass.WINDOW) == (1, 1, 3)
    assert matches(example(1, 0), example(0, 1), ElementClass.WINDOW) == (0, 1, 1)
    assert matches(example(2), None, ElementClass.WINDOW) == (0, 0, 2)
