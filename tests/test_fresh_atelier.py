import copy

import pytest

from tools.hybrid.fresh.atelier import check, collection


def test_family_isolation():
    homes = collection()
    assert len(homes) == 320
    assert len({(h["w"], h["d"], h["levels"], h["pitch"]) for h in homes}) == 80
    for i in range(80):
        group = homes[i * 4 : i * 4 + 4]
        assert {h["style"] for h in group} == set(range(4))
        assert len({h["split"] for h in group}) == 1
        for h in group:
            assert check(h)["windows"] > 0


def test_clash_and_height():
    h = collection()[0]
    h["openings"].append(copy.deepcopy(h["openings"][0]))
    with pytest.raises(ValueError):
        check(h)
    h["openings"].pop()
    h["openings"][0]["top"] = 5
    with pytest.raises(ValueError):
        check(h)


def test_messages():
    torch = pytest.importorskip("torch")

    from tools.hybrid.fresh.atelier_train import Model, pack

    house = collection()[5]
    x, g, y = pack(house)
    idx = torch.randperm(len(x))
    for linked in (True, False):
        net = Model(linked)
        a = net(x, g)
        torch.testing.assert_close(a[idx], net(x[idx], g[idx]))
        x2, g2, _ = pack(house)
        torch.testing.assert_close(a, net(torch.cat([x, x2]), torch.cat([g, g2 + 10]))[: len(x)])
        assert y.shape == a.shape


def test_no_vertical_in_input():
    pytest.importorskip("torch")
    from tools.hybrid.fresh.atelier_train import pack

    house = collection()[7]
    x, g, _ = pack(house)
    for o in house["openings"]:
        o["low"] = 1
        o["top"] = 2
    z, h, _ = pack(house)
    assert x.equal(z) and g.equal(h)


def test_controls():
    pytest.importorskip("torch")
    from tools.hybrid.fresh.atelier_train import control, pack

    x, g, y = pack(collection()[1])
    rotated = control(x, "turn")
    assert rotated[:, 6:10].argmax(1).equal((x[:, 6:10].argmax(1) + 1) % 4)
    assert control(x, "masked")[:, 6:10].count_nonzero() == 0
    assert control(x, "masked")[:, 0].count_nonzero() == 0
    assert control(x, "widthless")[:, 1:].equal(x[:, 1:])


def test_shift():
    from shapely import box

    from tools.hybrid.fresh.atelier_check import compare

    r = compare([box(0, 0, 1, 1)], [box(0.1, 0, 1.1, 1)])
    assert r[0] == pytest.approx(0.9 / 1.1)
    assert r[1] == pytest.approx(100)
    with pytest.raises(ValueError):
        compare([box(0, 0, 1, 1)], [])


def test_order():
    from tools.hybrid.fresh.atelier_ratings import compare

    assert compare([1, 2], [2, 3]) == (3, 1, 0, 0.875)
    assert compare([2, 3], [1, 2]) == (0, 1, 3, 0.125)
