"""Компактная CPU-модель прогноза дополнительного выигрыша на парах действий gf#782."""

import torch
from torch import nn

from .model import Normalizer

ACTION_DIM = 4
SIMPLE_DIM = 29
HIDDEN_DIM = 32
DROPOUT = 0.2
EPOCHS = 40
BATCH_SIZE = 16
LR = 0.003
WEIGHT_DECAY = 0.01
NORM_EPS = 1e-6


def _validate_x(x: torch.Tensor) -> torch.Tensor:
    if x.ndim != 3 or x.shape[2] <= SIMPLE_DIM:
        raise ValueError(f"Expected x shape [H, A, F>{SIMPLE_DIM}], got {tuple(x.shape)}")
    if not bool(torch.isfinite(x).all()):
        raise ValueError("Non-finite values in x")
    return x.to(dtype=torch.float32)


def _summarize_houses(x: torch.Tensor) -> torch.Tensor:
    x = _validate_x(x)
    house_base = x[:, 0, ACTION_DIM:SIMPLE_DIM]
    tail = x[:, :, SIMPLE_DIM:]
    return torch.cat(
        (house_base, tail.mean(dim=1), tail.amin(dim=1), tail.amax(dim=1)),
        dim=1,
    )


def _build_mlp(in_dim: int, out_dim: int, hidden: int, dropout: float) -> nn.Module:
    return nn.Sequential(
        nn.Linear(in_dim, hidden),
        nn.SiLU(),
        nn.Dropout(dropout),
        nn.Linear(hidden, out_dim),
    )


def _fit_features(feat: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor, torch.Tensor]:
    norm = Normalizer.fit(feat, NORM_EPS)
    active_idx = torch.nonzero(norm.mask, as_tuple=False).squeeze(-1)
    if active_idx.numel() == 0:
        raise ValueError("All summarized features are constant on train")
    return active_idx, norm.mean[active_idx], norm.std[active_idx]


def _run_epochs(net: nn.Module, z: torch.Tensor, target: torch.Tensor) -> None:
    opt = torch.optim.AdamW(net.parameters(), lr=LR, weight_decay=WEIGHT_DECAY)
    net.train()
    for _ in range(EPOCHS):
        for idx in torch.randperm(len(z)).split(BATCH_SIZE):
            loss = nn.functional.mse_loss(net(z[idx]), target[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()


def train_pair(x: torch.Tensor, y: torch.Tensor, seed: int) -> dict:
    """Обучает модель на одном сплите train для одной цели (строго 40 эпох, CPU)."""
    if y.ndim != 2 or y.shape[0] != x.shape[0]:
        raise ValueError(f"Mismatched x {tuple(x.shape)} and y {tuple(y.shape)}")
    if not bool(torch.isfinite(y).all()):
        raise ValueError("Non-finite values in y")
    torch.set_num_threads(1)
    torch.manual_seed(int(seed))
    torch.use_deterministic_algorithms(True)
    feat = _summarize_houses(x)
    active_idx, mean, std = _fit_features(feat)
    z = (feat[:, active_idx] - mean) / std
    y_f = y.to(dtype=torch.float32)
    y_prior = y_f.mean(dim=0)
    y_scale = float(y_f.std(unbiased=False).clamp_min(NORM_EPS).item())
    target = (y_f - y_prior) / y_scale
    net = _build_mlp(int(active_idx.numel()), int(y_f.shape[1]), HIDDEN_DIM, DROPOUT)
    _run_epochs(net, z, target)
    weights = {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
    return {
        "in_dim": int(active_idx.numel()),
        "out_dim": int(y_f.shape[1]),
        "hidden": HIDDEN_DIM,
        "dropout": DROPOUT,
        "epochs": EPOCHS,
        "seed": int(seed),
        "active_idx": active_idx.detach().cpu().clone(),
        "mean": mean.detach().cpu().clone(),
        "std": std.detach().cpu().clone(),
        "y_prior": y_prior.detach().cpu().clone(),
        "y_scale": y_scale,
        "weights": weights,
    }


def predict_pair(state: dict, x: torch.Tensor) -> torch.Tensor:
    """Прогнозирует средний дополнительный выигрыш [H, 153] для каждого дома."""
    torch.set_num_threads(1)
    feat = _summarize_houses(x)
    z = (feat[:, state["active_idx"]] - state["mean"]) / state["std"]
    net = _build_mlp(
        int(state["in_dim"]),
        int(state["out_dim"]),
        int(state["hidden"]),
        float(state["dropout"]),
    )
    net.load_state_dict(state["weights"])
    net.eval()
    with torch.no_grad():
        pred = state["y_prior"] + float(state["y_scale"]) * net(z)
    if not bool(torch.isfinite(pred).all()):
        raise ValueError("Non-finite prediction produced")
    return pred
