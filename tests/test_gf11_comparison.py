"""Checks of the secondary control under a shared head height."""

import pytest

from tools.hybrid.gf11.comparison import combine, pair


def test_wrong_house():
    with pytest.raises(ValueError, match="house"):
        pair({"id": "i"}, {"id": "j"})


def test_over_budget_even_after_deduplication():
    with pytest.raises(ValueError, match="budget"):
        pair({"id": "i"}, {"id": "i", "offered": 13, "groups": {"control": [0]}})


def test_within_house_delta():
    rows = [{"control": {"pair": a}, "design": {"pair": b}, "base": {"any": True},
             "proposed": 12, "reused": 3, "interleaved": {}, "union": {}}
            for a, b in [(False, True), (True, True)]]
    summary = combine(rows)
    assert summary["delta"]["pp"] == 50
    assert summary["control"]["pair"] == 1
    assert summary["base"]["any"] == 2
    assert summary["proposed"] == 24


def test_switch_requires_real_separation_for_every_tie():
    from dataclasses import replace

    from tools.hybrid.gf11.comparison import switch
    from tools.hybrid.gf11.report import Slot

    a = Slot("seed", {(0, 1, "id"): [1.]}, 1, 200, 150, 2, True, True)
    b = replace(a, locations={(0, 1, "id"): [2.]}, living=210, rays=3)
    assert switch([a, b])
    assert not switch([a, b], other=True)
    assert not switch([a, b, replace(b, locations={(0, 1, "id"): [1.1]})])
    assert not switch([a, replace(b, living=209)])
    assert not switch([a, replace(b, rays=2)])
    assert not switch([])


def test_interleaving_includes_rejections_and_omits_duplicate_inputs():
    from tools.hybrid.gf11.comparison import alternating

    left = [{"fixed": [i], "result": {"ok": False}} for i in range(13)]
    right = [left[0], {"fixed": [25], "result": {"ok": True}}]
    rows = alternating(left, right)
    assert [r["fixed"][0] for r in rows] == [0, 1, 25, *range(2, 13)]
    assert len(rows[:12]) == 12
    with pytest.raises(ValueError, match="Inconsistent"):
        alternating(left, [dict(left[0], result={"ok": True})])
