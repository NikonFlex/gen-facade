"""Тесты компактной модели прогноза дополнительного выигрыша на парах gf#782."""

from pathlib import Path

import pytest
import torch

from tools.hybrid.gf5.pair_model import predict_pair, train_pair

NUM_ACTIONS = 19
NUM_FEATURES = 58
NUM_PAIRS = 153


def _synthetic_pair_data(n_houses: int, seed: int) -> tuple[torch.Tensor, torch.Tensor]:
    gen = torch.Generator().manual_seed(seed)
    x = torch.zeros((n_houses, NUM_ACTIONS, NUM_FEATURES), dtype=torch.float32)
    regime = (torch.arange(n_houses) % 2).to(dtype=torch.float32)
    # Признак дома (индекс 5) и хвост запасов (индекс 35) задают, какая пара полезна.
    x[:, :, 5] = regime.unsqueeze(1) + 0.05 * torch.randn((n_houses, 1), generator=gen)
    x[:, :, 35] = regime.unsqueeze(1) + 0.05 * torch.randn((n_houses, NUM_ACTIONS), generator=gen)
    # Индекс 6 константен на train — должен быть исключён при стандартизации.
    x[:, :, 6] = 0.0
    y = torch.full((n_houses, NUM_PAIRS), 0.05, dtype=torch.float32)
    y[regime < 0.5, 10] = 0.85
    y[regime >= 0.5, 90] = 0.85
    return x, y


def test_train_and_predict_pair_reproducible_and_torch_save_safe(tmp_path: Path):
    x_tr, y_tr = _synthetic_pair_data(40, seed=11)
    x_ev, _ = _synthetic_pair_data(8, seed=22)
    s1 = train_pair(x_tr, y_tr, seed=7821)
    s2 = train_pair(x_tr, y_tr, seed=7821)
    ckpt = tmp_path / "pair.pt"
    torch.save(s1, ckpt)
    loaded = torch.load(ckpt, map_location="cpu", weights_only=True)
    p1 = predict_pair(loaded, x_ev)
    p2 = predict_pair(s2, x_ev)
    assert p1.shape == (8, NUM_PAIRS)
    assert p1.dtype == torch.float32
    assert torch.equal(p1, p2)


def test_pair_model_learns_input_dependent_pair_and_drops_constant_feature():
    x_tr, y_tr = _synthetic_pair_data(48, seed=33)
    state = train_pair(x_tr, y_tr, seed=7822)
    x_ev, _ = _synthetic_pair_data(12, seed=44)
    # Сдвиг константного на train признака на проверке не должен портить прогноз.
    x_ev_shift = x_ev.clone()
    x_ev_shift[:, :, 6] = 100.0
    pred = predict_pair(state, x_ev)
    pred_shift = predict_pair(state, x_ev_shift)
    assert torch.allclose(pred, pred_shift)
    best = pred.argmax(dim=1)
    for idx in range(len(x_ev)):
        expected_pair = 10 if idx % 2 == 0 else 90
        assert int(best[idx].item()) == expected_pair


def test_pair_model_rejects_bad_shapes_and_non_finite():
    x_tr, y_tr = _synthetic_pair_data(8, seed=55)
    with pytest.raises(ValueError, match="Mismatched"):
        train_pair(x_tr, y_tr[:4], seed=1)
    bad_x = x_tr.clone()
    bad_x[0, 0, 5] = float("nan")
    with pytest.raises(ValueError, match="Non-finite"):
        train_pair(bad_x, y_tr, seed=1)
