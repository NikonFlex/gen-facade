import numpy
import pytest

from tools.hybrid.gf817 import experiment, split, trim
from tools.hybrid.gf817.visual import jamb


def test_prior_independent_of_extension():
    doc = {"priorCount": 1, "actions": [{"code": 8}, {"code": 2000}]}
    assert experiment.control(doc)["actions"] == [{"code": 8}]
    for codes in ([2000, 8], [8, 8], [8, 2000, 2000], [8, 1999]):
        with pytest.raises(ValueError):
            experiment.control(dict(doc, actions=[{"code": k} for k in codes]))


def test_switch_only_after_two_misses():
    menu = {10: {}, 2001: {}}
    a = (11, {}, {"ok": False})
    b = (12, {}, {"ok": False})
    c = (2000, {}, {"ok": False})
    assert experiment.switch(menu, [a]) == menu
    assert experiment.switch(menu, [a, b]) == {2001: {}}
    assert experiment.switch(menu, [a, c]) == menu
    assert experiment.switch(menu, [a, (12, {}, {"ok": True})]) == menu
    assert experiment.switch({10: {}}, [a, b]) == {10: {}}


def test_jamb_motion_from_pixels_without_final_coordinates():
    source = numpy.ones((130, 180))
    source[20:100, 60:100] = 0
    moved = numpy.roll(source, -6, axis=1)
    window = {"b": 0.25, "t": 2.25}
    assert jamb(source, moved, window, 1.0) == -15
    assert jamb(source, moved, window, 2.0) == -15
    assert jamb(source, source, window, 1.0) == 0


def test_budget_split_without_peeking():
    menu = {4: {}, 2001: {}}
    assert split.available(menu, 0) == {4: {}}
    assert split.available(menu, 1) == {4: {}}
    assert split.available(menu, 2) == {2001: {}}
    assert split.available(menu, 3) == {2001: {}}
    assert split.available({4: {}}, 2) == {4: {}}


def test_screen_rejects_mismatched_mask():
    d = {"actions": [{"code": 5, "result": {"ok": True}}, {"code": 8, "result": {"ok": False}}]}
    assert trim.screen(d, {"8": "Наличник"})["actions"] == d["actions"][:1]
    with pytest.raises(ValueError):
        trim.screen(d, {"5": "Ошибка"})
    with pytest.raises(ValueError):
        trim.screen(d, {"9": "Нет варианта"})
