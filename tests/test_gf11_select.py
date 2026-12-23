from tools.hybrid.gf11 import report, select


def candidate(i, u, **params):
    fields = dict(
        tag="seed", locations={(2, 1, "id"): [u]}, windows=1, index=i,
        living=155, other=110, rays=4, shape=True, extra=True,
    )
    return report.Slot(**(fields | params))


def test_show_frontier_and_match_wall():
    a, b = candidate(0, 2), candidate(1, 3, living=180, rays=5)
    c = candidate(2, 5, living=150)
    assert select.pick([a, b, c]) == (a, b, "pair")
    assert report.distance(a, b)[1] == 2


def test_select_shows_rejections_and_never_uses_duplicate_as_pair():
    a, b = candidate(0, 2), candidate(1, 2.1, living=180)
    c = candidate(2, 4, living=100)
    assert select.pick([a, b, c])[2] == "single"
    assert select.pick([c]) == (c, None, "none")
    assert select.pick([]) == (None, None, "none")


def test_before_after_pair_rejects_changes_to_position_and_doors():
    import pytest

    w = dict(kind="window", b=1, t=2.40, u=1, width=1)
    door = dict(kind="entry", b=0, t=2.1, u=3, width=1)
    assert select.changed_wall([[door, w]], [[door, dict(w, t=2.55)]]) == 0
    assert select.changed_wall([[door, w]], [[door, w]]) is None
    with pytest.raises(ValueError):
        select.changed_wall([[door, w]], [[door, dict(w, u=2)]])
    with pytest.raises(ValueError):
        select.changed_wall([[door, w]], [[dict(door, t=2.4), w]])


def test_dense_readings_only_on_levelled_candidates():
    house = dict(id="id", left={"index": 1}, right=None,
                 compare={"left": {"index": 2}, "right": {"index": 1}})
    select.add_visibility(house, {"id": "id", "rays": {"1": {"a": 0, "b": 52}}})
    assert house["left"]["denseRays"] == 52
    assert "denseRays" not in house["compare"]["left"]
    assert house["compare"]["right"]["denseRays"] == 52
