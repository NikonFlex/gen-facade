"""TDD-тесты разведочной абляции pure_zero (gf#863, tools/hybrid/gf863/zero/run_zero.py)."""

import torch

from tools.hybrid.gf862.core import net
from tools.hybrid.gf863.cegar import counterexample, model
from tools.hybrid.gf863.zero import run_zero


def _toy_plan() -> dict:
    return {
        "id": "toy-zero-01",
        "floors": 1,
        "walls": [
            {
                "length": 6.0,
                "normal": [0.0, 1.0],
                "doors": [],
                "neighbours": [],
                "spans": [
                    {"f": 0, "lo": 0.0, "hi": 6.0, "use": "living", "room": "r1", "area": 18.0}
                ],
            }
        ],
    }


def test_zero_forward_ignores_nonzero_counterexample_and_blocks_gradient() -> None:
    batch = net.pack([(_toy_plan(), 0)])
    n_rows = batch.wall.shape[1]
    tokens = torch.full((1, n_rows, net.FIELDS), -2)
    c_model = model.CegarNetwork()
    # Give adapter non-zero weights so a leak would change logits and receive gradients.
    with torch.no_grad():
        c_model.cegar_proj.weight.fill_(0.5)
    cvec = torch.randn(1, n_rows, counterexample.CEGAR_DIM)
    wrapped = run_zero.make_zero_forward(model.CegarNetwork.forward)
    out_zero = wrapped(c_model, batch, tokens, torch.zeros_like(cvec))
    out_noisy = wrapped(c_model, batch, tokens, cvec)
    assert torch.equal(out_zero, out_noisy)

    out_noisy.sum().backward()
    assert c_model.cegar_proj.weight.grad is not None
    assert int(torch.count_nonzero(c_model.cegar_proj.weight.grad).item()) == 0


def test_pooled_rate_diff_bootstrap_uses_house_sums() -> None:
    res = run_zero.pooled_rate_diff_bootstrap([2, 1, 0], [1, 1, 0], [4, 2, 0], seed=863)
    assert res["rate_a"] == 0.5
    assert abs(res["rate_b"] - (2.0 / 6.0)) < 1e-12
    assert res["valid_boot"] > 0
    assert res["wins"] == 1 and res["losses"] == 0 and res["ties"] == 2

    empty = run_zero.pooled_rate_diff_bootstrap([0, 0], [0, 0], [0, 0], seed=863)
    assert empty["diff"] is None and empty["valid_boot"] == 0
