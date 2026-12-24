import torch

from tools.hybrid.gf861.v3 import values


def test_ranker_and_repair_are_separate_and_conditioned():
    torch.manual_seed(77)
    rank = values.SurrogateRanker(180).eval()
    repair = values.PatchPolicy(270, 20).eval()
    assert 100000 <= sum(p.numel() for p in rank.parameters()) <= 400000
    assert 400000 <= sum(p.numel() for p in repair.parameters()) <= 1000000
    x = torch.randn(4, 180)
    labels = rank(x)
    assert labels.shape == (4, 5)
    assert torch.all(torch.isfinite(labels))
    state = torch.randn(4, 270)
    rooms = torch.randn(4, 8, 20)
    rooms[:, 4:] = 0
    y = repair(state, rooms)
    assert y.shape == labels.shape
    assert torch.allclose(y, repair(state, rooms.flip(1)), atol=1e-6)
    assert not torch.allclose(y, repair(state, rooms * 0.3))
    assert torch.all(torch.isfinite(repair(state, rooms * 0)))
    values.loss(y, torch.ones_like(y)).backward()
    assert all(w.grad is not None for w in repair.parameters())
