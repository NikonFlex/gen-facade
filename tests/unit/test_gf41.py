"""Ночная проверка экспериментов gf#860."""
import pytest


def test_camera_center_and_rgb():
    from tools.hybrid.gf41.focus import project, timber
    assert project((0, 0, 0), (0, 0, 0), 10) == pytest.approx((380, 210))
    assert timber((156, 95, 55))
    assert not timber((216, 212, 200))


def test_diverse_not_duplicate():
    from tools.hybrid.gf41.ledger import diversity
    assert diversity([None, None]) == (0, 0)


def test_atomic_turns():
    from tools.hybrid.gf41.session import initial, step

    origin = initial()
    changed, status = step(origin, {"op": "set", "main": "brick"})
    assert status == "ok" and changed != origin
    assert step(changed, {"op": "ask"}) == (changed, "ask")
    assert step(changed, {"op": "undo"}) == (origin, "ok")
    for bad in ({"op": "set", "main": "wood"}, {"op": "set", "main": "brick", "x": 1},
                {"op": "set", "grid": []}, None, {"op": "swap", "anchor": "entry"}):
        state, reason = step(origin, bad)
        assert state == origin and reason != "ok"


def test_reachable_script():
    from tools.hybrid.gf41.script import SCENES, action
    from tools.hybrid.gf41.session import initial, step

    for scene in SCENES:
        current = initial()
        for _, command in scene:
            current, status = step(current, action(command))
            assert status in ("ok", "ask", "refuse")
