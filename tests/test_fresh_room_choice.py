import pytest

from tools.hybrid.fresh.room_choice import axes, partition, proposals, synthetic


def test_chain_orientation():
    assert partition("lev3", "W", 10) == [(0.09, 4.13), (4.22, 6.22), (6.31, 9.91)]
    with pytest.raises(ValueError):
        partition("lev2", "N", 12)


def test_control_per_run():
    row = dict(length=9, edge=3, peak=3, doors=[dict(offset=4, width=2)], windows=[])
    options = proposals(row, [(0, 2), (2, 6), (6, 9)], 1.2)
    assert [b["offset"] for b in options["room"]] == [1, 7.5]
    assert [b["offset"] for b in options["count"]] == [1.5, 7]
    assert axes(options["count"], options["room"], 0.49) == 0
    assert axes(options["count"], options["room"], 0.5) == 2
    assert axes(options["count"] * 2, options["room"], 0.5) == 2
    with pytest.raises(ValueError):
        proposals(dict(row, windows=[{}]), [], 1.2)


def test_twin_regret():
    scores = list(synthetic(32))
    assert len(scores) == 12
    lookup = {(s["method"], s["author"]): s for s in scores}
    for key in ("room", "count", "half"):
        assert lookup[key, key]["mae_mm"] == 0
    assert lookup["half", "count"]["mae_mm"] == pytest.approx(lookup["room", "count"]["mae_mm"] / 2)


def test_nearest_and_ceiling():
    from tools.hybrid.fresh.room_choice import ceiling, nearest

    row = dict(length=10, edge=3, peak=3, doors=[], windows=[])
    options = proposals(row, [(0, 2), (2, 10)], 1)
    bounds = [(0.5, 1.5), (2.5, 9.5)]
    assert [w["offset"] for w in nearest(options["count"], bounds)] == [1.5, 7.5]
    assert ceiling(bounds, [dict(offset=1.65), dict(offset=1.6)]) == 1


def test_amounts():
    from tools.hybrid.fresh.room_amount import choices

    row = dict(length=6, edge=3, peak=3, doors=[], windows=[])
    pool, rules = choices(row, [(0, 3), (3, 6)], 1.2)
    assert len(pool) == 9
    assert len(rules["step3.0"]) == 2
    assert sorted(map(len, pool)) == [0, 1, 1, 2, 2, 2, 3, 3, 4]
    assert len(choices(row, [(0, 3), (3, 6)], 1.8)[0]) == 4


def test_unfiltered_and_cap():
    from tools.hybrid.fresh.room_choice import ceiling, limits, stress

    rows = {r["method"]: r for r in stress(128)}
    assert rows["nearest"]["bad_axes"] == 0 < rows["count"]["bad_axes"]
    assert rows["nearest"]["room_mm"] < rows["count"]["room_mm"]
    row = dict(length=10, edge=1.1, peak=3.1, doors=[])
    bounds = list(limits(row, [(0, 10)], 1))[0][2][0][1]
    assert bounds == (3, 7)
    assert ceiling([bounds], [dict(offset=7.1)], 0) == 0
    assert ceiling([bounds], [dict(offset=7.1)]) == 1


def test_exact_pair():
    from tools.hybrid.fresh.room_amount import mobile

    row = dict(length=6, edge=3, peak=3, doors=[], windows=[])
    targets = [dict(offset=x) for x in (.6, 2.1, 2.2)]
    assert mobile(row, [(0, 6)], 1.2, targets, 0) == (1, 2)
    assert mobile(row, [(0, 6)], 1.2, targets, .15) == (1, 1)
