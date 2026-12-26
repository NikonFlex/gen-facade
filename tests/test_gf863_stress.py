from tools.hybrid.gf863.stress import exchange


def test_window_exchange_keeps_room_and_moves_geometry():
    a = dict(x=1.0, y=1.0, floor=0, w=2.0, h=1.0, shape="rect", use="living")
    b = dict(x=2.0, y=4.5, floor=1, w=1.0, h=1.0, shape="round", use="bath")
    walls = [dict(windows=[a, b])]
    changed = exchange(walls, 1)[0]["windows"]
    assert a["w"] == 2
    assert changed[0] == dict(a, x=1.5, y=1.5, w=1.0, shape="round")
    assert changed[1] == dict(b, x=1.5, y=4.0, w=2.0, shape="rect")
    assert exchange(walls, 0) == walls
