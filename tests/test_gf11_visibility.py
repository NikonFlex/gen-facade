from dataclasses import replace

import pytest

from tools.hybrid.gf11.report import Slot
from tools.hybrid.gf11.visibility import count, evaluate, resample


def test_visibility_keeps_proportions_for_both_thresholds():
    a = Slot("seed", {(1, 1, "id"): [1.]}, 1, 200, 150, 37, True, True)
    b = replace(a, locations={(1, 1, "id"): [2.]}, living=210, rays=47)
    assert evaluate([a, b], 201)["light_privacy"]
    assert evaluate([a, b], 201)["trade"]
    assert not evaluate([a, replace(b, rays=48)], 201)["pair"]
    assert not evaluate([a, replace(b, rays=46)], 201)["trade"]
    assert not evaluate([a, replace(b, living=209)], 201)["trade"]
    assert evaluate([replace(a, rays=4), replace(b, rays=5)], 21)["trade"]
    assert count([{"a": True}, {"a": False}]) == {"a": 1}


def test_missing_room_and_impossible_samples():
    assert resample({"x": 1, "y": 2}, {"x": 3, "y": 0}) == 3
    with pytest.raises(ValueError):
        resample({"x": 1}, {})
    with pytest.raises(ValueError):
        resample({"x": 1}, {"x": 202})
