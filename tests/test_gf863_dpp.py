"""Unit tests for gf#863 Block 3 DPP-Guided MaskGIT (synthetic inputs only, no val needed)."""

import torch

from tools.hybrid.gf862.core import net
from tools.hybrid.gf863.dpp import config, kernel, sampler, stats


def _toy_plan(floors=2, wall_count=4):
    walls = []
    for i in range(wall_count):
        spans = [
            {
                "lo": 0.4,
                "hi": 2.8,
                "f": f,
                "room": f"{i}-{f}",
                "use": "living" if i == 0 else "bedroom",
                "area": 18.0,
            }
            for f in range(floors)
        ]
        walls.append(
            {
                "length": 6.0,
                "normal": [1.0, 0.0] if i % 2 == 0 else [0.0, 1.0],
                "doors": [[3.2, 1.0]] if i == 0 else [],
                "neighbours": [{"start": 0.0, "end": 6.0, "height": 5.0, "distance": 8.0}],
                "spans": spans,
            }
        )
    return {"id": "toy-dpp-0", "floors": floors, "walls": walls}


def _toy_model():
    torch.manual_seed(86301)
    return net.Network("multi").eval()


def test_psd_rbf_kernel_symmetry_and_gradient_ascent():
    phi = torch.tensor(
        [
            [0.20, 0.30, 0.40, 0.50],
            [0.21, 0.31, 0.41, 0.50],
            [0.22, 0.29, 0.39, 0.51],
        ],
        dtype=torch.float64,
        requires_grad=True,
    )
    mat, logdet = kernel.psd_rbf_logdet(phi, sigma=0.25, jitter=1.0e-3)
    assert torch.allclose(mat, mat.T, atol=1.0e-12)
    eigvals = torch.linalg.eigvalsh(mat)
    assert eigvals.min().item() >= 1.0e-3 - 1.0e-9
    grad = torch.autograd.grad(logdet, phi)[0]
    assert grad.norm().item() > 0.0
    stepped = (phi.detach() + 0.01 * grad / grad.norm()).clamp(0.0, 1.0)
    _, logdet_after = kernel.psd_rbf_logdet(stepped, sigma=0.25, jitter=1.0e-3)
    assert logdet_after.item() > logdet.item()


def test_dpp_logit_step_does_not_touch_network_grads_and_increases_logdet():
    model = _toy_model()
    plan = _toy_plan(floors=2, wall_count=4)
    batch = net.pack([(plan, i) for i in range(4)])
    tokens = torch.full((*batch.wall.shape, 12), -2)
    limits = net.limits(batch, False)
    with torch.no_grad():
        raw_logits = model(batch, tokens)
    delta, trace = kernel.dpp_logit_step(
        kernel.StepContext(
            batch=batch,
            tokens=tokens,
            raw_logits=raw_logits,
            limits=limits,
            step=0,
            temp=config.TEMP_STANDARD,
            cfg=config.DEFAULT_CONFIG,
        )
    )
    assert all(p.grad is None for p in model.parameters())
    assert trace.active_tokens > 0
    assert trace.grad_l2 > 0.0
    assert trace.delta_max > 0.0
    assert trace.delta_max <= config.DEFAULT_CONFIG.max_delta + 1.0e-6
    assert trace.logdet_after >= trace.logdet_before - 1.0e-6
    assert delta.shape == raw_logits.shape


def test_dpp_lambda_zero_matches_independent_bitwise():
    model = _toy_model()
    plan = _toy_plan(floors=2, wall_count=4)
    zero_cfg = config.DppConfig(lambda_dpp=0.0)
    for budget in (3, 4, 8):
        indep = sampler.generate_ensemble(
            model,
            plan,
            budget=budget,
            seed=862000,
            arm=config.SamplingArm.INDEPENDENT,
            cfg=zero_cfg,
        )
        dpp_zero = sampler.generate_ensemble(
            model,
            plan,
            budget=budget,
            seed=862000,
            arm=config.SamplingArm.DPP,
            cfg=zero_cfg,
        )
        assert indep.tokens == dpp_zero.tokens
        assert len(indep.tokens) == budget
        assert all(t.delta_max == 0.0 for t in dpp_zero.traces)


def test_equal_budget_and_shared_crn_across_n():
    model = _toy_model()
    plan = _toy_plan(floors=1, wall_count=4)
    out3 = sampler.generate_ensemble(
        model,
        plan,
        budget=3,
        seed=862007,
        arm=config.SamplingArm.INDEPENDENT,
        cfg=config.DEFAULT_CONFIG,
    )
    out8 = sampler.generate_ensemble(
        model,
        plan,
        budget=8,
        seed=862007,
        arm=config.SamplingArm.INDEPENDENT,
        cfg=config.DEFAULT_CONFIG,
    )
    assert len(out3.tokens) == 3
    assert len(out8.tokens) == 8
    assert out3.niches == [0, 1, 2]
    assert out8.niches == [0, 1, 2, 3, 4, 5, 6, 7]
    # Note: cross-batch attention in Multi is independent per ensemble item, so first 3 match!
    assert out3.tokens == out8.tokens[:3]


def test_dpp_nonzero_lambda_produces_nondegenerate_logit_shift():
    model = _toy_model()
    plan = _toy_plan(floors=2, wall_count=4)
    out = sampler.generate_ensemble(
        model,
        plan,
        budget=4,
        seed=862000,
        arm=config.SamplingArm.DPP,
        cfg=config.DEFAULT_CONFIG,
    )
    active_traces = [t for t in out.traces if t.lambda_k > 0.0]
    assert len(active_traces) == 6
    assert any(t.grad_l2 > 0.0 and t.delta_max > 0.0 for t in active_traces)
    late_traces = [t for t in out.traces if t.step >= 6]
    assert all(t.lambda_k == 0.0 and t.delta_max == 0.0 for t in late_traces)


def test_paired_bootstrap_seed_863_exact_and_deterministic():
    a = [1.0, 1.0, 1.0, 0.0, 1.0, 0.0, 1.0, 1.0]
    b = [0.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0]
    r1 = stats.paired_bootstrap(a, b, seed=863, draws=1000)
    r2 = stats.paired_bootstrap(a, b, seed=863, draws=1000)
    assert r1 == r2
    assert r1["wins"] == 3
    assert r1["losses"] == 0
    assert r1["ties"] == 5
    assert r1["mean"] > 0.0
    assert r1["lo"] <= r1["mean"] <= r1["hi"]
