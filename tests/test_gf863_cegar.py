"""TDD-тесты Блока 4 gf#863 (CEGAR): контрпример, нуль-адаптер, логиты и bootstrap."""

import torch

from tools.hybrid.gf862.core import drawing, net, verifier
from tools.hybrid.gf863.cegar import counterexample, model, run, sampler


def _toy_plan() -> dict:
    return {
        "id": "toy-cegar-01",
        "floors": 1,
        "walls": [
            {
                "length": 6.0,
                "normal": [0.0, 1.0],
                "doors": [],
                "neighbours": [],
                "spans": [
                    {"f": 0, "lo": 0.0, "hi": 3.0, "use": "living", "room": "r1", "area": 18.0},
                    {"f": 0, "lo": 3.0, "hi": 6.0, "use": "bedroom", "room": "r2", "area": 14.0},
                ],
            },
            {
                "length": 6.0,
                "normal": [1.0, 0.0],
                "doors": [],
                "neighbours": [],
                "spans": [
                    {"f": 0, "lo": 0.0, "hi": 6.0, "use": "kitchen", "room": "r3", "area": 16.0},
                ],
            },
        ],
    }


def test_counterexample_signs_and_magnitudes_from_damaged_geometry() -> None:
    plan = _toy_plan()
    # Wall 0 belt=0.20, wall 1 belt=0.60 -> wall 0 needs +belt, wall 1 needs -belt.
    # Span row 2 (living): no window -> room_light deficit > 0.
    # Span row 3 (bedroom) vs row 2: simulate head drift directly via two windows on wall 0.
    walls = [
        {
            "length": 6.0,
            "floors": 1,
            "spacing_mm": 80,
            "belt": 0.20,
            "windows": [
                {"x": 0.6, "y": 0.9, "w": 1.2, "h": 1.2, "shape": "rect", "floor": 0, "row": 2},
                {"x": 3.6, "y": 0.9, "w": 1.2, "h": 1.7, "shape": "rect", "floor": 0, "row": 3},
            ],
        },
        {
            "length": 6.0,
            "floors": 1,
            "spacing_mm": 80,
            "belt": 0.60,
            "windows": [],
        },
    ]
    metrics = verifier.verify(plan, walls)
    vec = counterexample.build_counterexample(plan, walls, metrics, cause_rows=[0, 1, 4])
    assert len(vec) == 5
    assert len(vec[0]) == counterexample.CEGAR_DIM
    # Corner belt signs are opposite on walls 0 and 1.
    assert vec[0][counterexample.CH_CORNER_SIGNED] > 0.0
    assert vec[1][counterexample.CH_CORNER_SIGNED] < 0.0
    # Head drift signs are opposite on row 2 (lower head) vs row 3 (higher head).
    assert vec[2][counterexample.CH_HEAD_SIGNED] > 0.0
    assert vec[3][counterexample.CH_HEAD_SIGNED] < 0.0
    # Unlit kitchen room r3 (row 4) gets positive room_light deficit.
    assert vec[4][counterexample.CH_ROOM_LIGHT] > 0.0
    assert vec[4][counterexample.CH_IN_CAUSE] == 1.0
    assert vec[2][counterexample.CH_IN_CAUSE] == 0.0


def test_cegar_network_zero_init_matches_base_exactly() -> None:
    plan = _toy_plan()
    batch = net.pack([(plan, 0)])
    n_rows = batch.wall.shape[1]
    tokens = torch.full((1, n_rows, net.FIELDS), -2)
    c_model = model.CegarNetwork()
    c_model.eval()
    cvec = torch.randn(1, n_rows, counterexample.CEGAR_DIM)
    with torch.inference_mode():
        out_base = c_model.base(batch, tokens)
        out_cegar = c_model(batch, tokens, cvec)
    assert torch.allclose(out_base, out_cegar, atol=1e-6)


def test_logit_bias_modifies_only_masked_rows_directionally() -> None:
    plan = _toy_plan()
    batch = net.pack([(plan, 0)])
    n_rows = batch.wall.shape[1]
    logits = torch.zeros(1, n_rows, net.FIELDS, drawing.VOCAB)
    limits = net.limits(batch, False)
    cvec = torch.zeros(1, n_rows, counterexample.CEGAR_DIM)
    cvec[0, 2, counterexample.CH_ROOM_LIGHT] = 1.0
    biased = sampler.apply_counterexample_logit_bias(logits, batch, limits, cvec, [[2]])
    # Unmasked rows are untouched.
    assert torch.equal(biased[0, 0], logits[0, 0])
    assert torch.equal(biased[0, 3], logits[0, 3])
    # Masked row with room_light deficit penalizes n=0 and boosts n>=1.
    assert biased[0, 2, 0, 0] < logits[0, 2, 0, 0]
    assert biased[0, 2, 0, 1] > logits[0, 2, 0, 1]


def test_repair_rate_ratio_bootstrap_uses_sum_ratio_and_handles_zero_den() -> None:
    res = run.repair_rate_ratio_bootstrap([2, 0, 4, 2], [1, 0, 2, 1], seed=863)
    assert res["ratio"] == 2.0
    assert res["lo"] == 2.0
    assert res["hi"] == 2.0
    assert res["valid_boot"] > 0

    zero_res = run.repair_rate_ratio_bootstrap([1, 2], [0, 0], seed=863)
    assert zero_res["ratio"] is None
    assert zero_res["valid_boot"] == 0
