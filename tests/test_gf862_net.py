"""CPU checks for architecture, labels and inference on a tiny synthetic house."""

import copy

import torch

from tools.hybrid.gf862.core import drawing, learning, net, predict


def toy():
    s = dict(lo=0.0, hi=6.0, room="k", use="kitchen", area=12.0, f=0)
    n = dict(height=7, distance=5, start=0, end=3)
    w = dict(normal=[1.0, 0.0], doors=[], length=6.0, spans=[s], neighbours=[n])
    return dict(id="toy", source="fresh", floors=1, walls=[w, copy.deepcopy(w)], rooms=["k"])


def test_tied_geometry():
    p = toy()
    t = [[3, 3, 2, 1] + [-1] * 8] * 2 + [
        [2, 1, 1, 5, 7, 3, 3, 7, 0, 1, 2, 2],
        [3, 0, 3, 4, 0, 0, 7, 0, 0, 0, 2, 2],
    ]
    a, b = drawing.decode(p, t, "multi")
    x, y = a["windows"]
    assert abs(x["x"] + x["w"] + y["x"] - 6) < 1e-8
    assert x["w"] == y["w"] and y["h"] == y["w"]
    assert abs(b["windows"][0]["w"] - 5.7) < 1e-8
    assert abs(x["h"] + x["y"] - 2.4) < 1e-8
    z = drawing.decode(p, t, "box")[0]["windows"][1]
    assert z["w"] != x["w"] and z["y"] == 0.2


def test_inputs_and_train():
    p = toy()
    q = copy.deepcopy(p)
    q["walls"][1]["neighbours"][0]["distance"] += 1
    assert drawing.features(p) != drawing.features(q)
    q["walls"][1]["neighbours"][0]["height"] += 1
    assert drawing.features(p) != drawing.features(q)
    for method in net.METHODS:
        data = learning.examples([p], method)
        assert len(data) == 8
        m = net.Network(method)
        loss = learning.loss(m, data)
        assert loss.isfinite() and loss.item() > 0
        loss.backward()
        assert m.out.weight.grad.abs().sum() > 0


def test_isolation():
    p = toy()
    torch.manual_seed(2)
    x = net.pack([(p, 0)])
    t = torch.zeros(1, 4, 12, dtype=torch.long)
    u = t.clone()
    u[:, 3] = 3
    for method in net.METHODS:
        m = net.Network(method).eval()
        a, b = m(x, t), m(x, u)
        assert torch.equal(a[:, 0], b[:, 0]) == (method in ("single", "ar"))
        if method == "ar":
            assert torch.equal(a, b)
        assert sum(v.numel() for v in m.parameters()) == net.BUDGET


def test_generation_and_lock():
    jobs = [(toy(), i) for i in range(8)]
    for method in net.METHODS:
        m = net.Network(method).eval()
        batch = predict.draw(m, jobs, 42)
        assert batch == predict.draw(m, jobs, 42)
        assert len(batch) == 8
        assert all(-2 not in r and r[0] >= 0 for t in batch for r in t)
        if method == "multi":
            fixed = predict.draw(m, jobs, 77, batch, [[2]] * 8)
            assert all(t[0:2] + t[3:] == u[0:2] + u[3:] for t, u in zip(batch, fixed, strict=True))
