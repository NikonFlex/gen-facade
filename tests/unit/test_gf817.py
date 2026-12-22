import pytest

from tools.hybrid.gf817 import experiment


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
