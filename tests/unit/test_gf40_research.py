"""Проверка счётчика совпадений gf#860, включая удаление всех окон."""

from types import SimpleNamespace

from genfacade.schema import ElementClass
from tools.hybrid.gf40.transfer import matches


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


def test_tool_preserves_geometry_and_measures_holes(tmp_path):
    from tools.hybrid.gf40 import envelope

    ctx = envelope.prepare(tmp_path)
    for name in ("h02", "h04"):
        for task in envelope.briefs(ctx, name):
            valid = envelope.assess(task, task.witness)
            assert valid["success"] and valid["area"] > 0
            assert not envelope.assess(task, {})["success"]
            wrong = dict(task.witness, accent=task.witness["main"])
            assert not envelope.assess(task, wrong)["success"]
            assert not envelope.assess(task, dict(task.witness, anchor="ZZ"))["success"]
            modified = task.base.model_copy(deep=True)
            modified.facades[0].elements.pop(0)
            assert not envelope.preserved(task.base, modified)
