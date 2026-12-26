import numpy
import torch

from tools.hybrid.gf863.style import data, metrics, models


def toy(length):
    s = dict(use="bath", f=0)
    w = dict(length=length, doors=[], spans=[s])
    window = dict(x=1, y=1, w=length / 4, h=1, floor=0, shape="rect")
    return dict(walls=[w], floors=1), [dict(length=length, windows=[window], floors=1)]


def test_stripping_removes_all_lengths():
    a, b = toy(4), toy(20)
    assert data.views(*a, "blind") == data.views(*b, "blind")
    assert data.views(*a, "all") != data.views(*b, "all")
    old = data.views(*a, "counts")
    a[0]["walls"][0]["spans"][0]["use"] = "living"
    assert old == data.views(*a, "counts")
    assert data.views(*a, "blind") != data.views(*b, "blind")


def test_grl_only_changes_derivative():
    x = torch.tensor([1.0, 2.0], requires_grad=True)
    y = models.reverse(x, 0.5)
    torch.testing.assert_close(x, y)
    y.sum().backward()
    torch.testing.assert_close(x.grad, torch.full_like(x, -0.5))


def test_cycle_invariance_in_padded_batch():
    model = models.Cycle(2).eval()
    a = [[1, 3], [2, 4], [4, 2], [9, 0]]
    out = model(models.pack([a, a[1:] + a[:1], a * 2]))
    torch.testing.assert_close(out[0], out[1])
    torch.testing.assert_close(out[1], out[2])


def test_frechet_and_tie_credit():
    x = numpy.arange(48).reshape(6, 8) * 0.1
    assert abs(metrics.ffd(x, x)) < 1e-5
    assert abs(metrics.ffd(x, x + 1) - 8) < 1e-5
    assert numpy.allclose(metrics.hits(numpy.ones((48, 48)), 5), 5 / 48)
    assert numpy.allclose(metrics.hits(numpy.eye(48), 1), 1)


def test_control_condition_contains_only_one_number():
    z = torch.rand(6, 16)
    g = torch.arange(6).float()
    out = models.controls(z, g, models.norms(z, g))
    assert out["none"].abs().sum() == 0
    assert out["glass"].std(1).max() == 0
    assert torch.allclose(out["glass"][:, 0], (g - g.mean()) / g.std())
    assert out["z"].std(1).max() > 0


def test_toy_training_and_conditioned_empty_draw():
    from tools.hybrid.gf862.core import learning, predict
    from tools.hybrid.gf863.style import train

    p = dict(
        id="demo",
        form="bar",
        floors=1,
        walls=[
            dict(
                length=4.0,
                normal=[1, 0],
                neighbours=[],
                doors=[],
                spans=[dict(f=0, lo=0.0, hi=4.0, use="living", area=14)],
            )
            for _ in range(4)
        ],
    )
    r = data.records([p])[1]
    model = models.Encoder()
    s, h = model(models.pack([r["style"]]), 0.5)
    assert s.shape == (1, 8) and h.shape == (1, 12)
    z = [0.0] * 16
    gen = train.generator()
    err = learning.loss(gen, [(p, z, r["tokens"])])
    err.backward()
    assert gen.niche.bias.grad is not None
    assert len(predict.draw(gen, [(p, z)], 123)[0]) == 8
    for mode in data.MODES:
        batch = models.pair_batch([r, r], mode)
        assert models.Contrast()(*batch).shape == (2, 2)
