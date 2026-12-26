"""NeuralHarmonyCritic (CPU, 1 поток) с жёсткой защитой от HEAD_DRIFT в train (gf#862)."""

import os
import random
from collections.abc import Iterable

import torch
from torch import nn

from .data import HELDOUT_FAMILY, DistortionFamily, FacadeGeom
from .features import FEATURE_DIM, extract_features

CRITIC_TRAIN_SEED = 862501


def set_single_thread() -> None:
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["MKL_NUM_THREADS"] = "1"
    torch.set_num_threads(1)


def assert_no_heldout_family(families: Iterable[DistortionFamily]) -> None:
    """Гарантирует, что удержанное семейство HEAD_DRIFT не попадает в обучение."""
    for family in families:
        if family is HELDOUT_FAMILY:
            raise ValueError("Held-out family HEAD_DRIFT must never appear in critic training")


class NeuralHarmonyCritic(nn.Module):
    """Оценщик композиционной гармонии поверх 20 геометрических признаков."""

    def __init__(self, in_dim: int = FEATURE_DIM) -> None:
        super().__init__()
        self.stem = nn.Sequential(nn.Linear(in_dim, 96), nn.LayerNorm(96), nn.GELU())
        self.block = nn.Sequential(
            nn.Linear(96, 96),
            nn.GELU(),
            nn.Dropout(0.15),
            nn.Linear(96, 96),
        )
        self.head = nn.Sequential(nn.Linear(96, 64), nn.GELU(), nn.Linear(64, 1))

    def forward(self, feats: torch.Tensor) -> torch.Tensor:
        h = self.stem(feats)
        h = h + self.block(h)
        return self.head(h).squeeze(-1)


def count_parameters(module: nn.Module) -> int:
    return sum(param.numel() for param in module.parameters())


def score_facade(critic: nn.Module, geom: FacadeGeom) -> float:
    critic.eval()
    with torch.inference_mode():
        value = critic(extract_features(geom).unsqueeze(0))
    return float(value.item())


def train_critic(
    pairs: list[tuple[FacadeGeom, FacadeGeom, DistortionFamily]],
    epochs: int = 40,
    batch_size: int = 64,
    margin: float = 0.5,
) -> tuple[NeuralHarmonyCritic, list[dict[str, float]]]:
    """Обучает критика парным softplus-margin ranking loss без HEAD_DRIFT."""
    set_single_thread()
    assert_no_heldout_family(fam for _, _, fam in pairs)
    random.seed(CRITIC_TRAIN_SEED)
    torch.manual_seed(CRITIC_TRAIN_SEED)
    clean_x = torch.stack([extract_features(a) for a, _, _ in pairs])
    bad_x = torch.stack([extract_features(b) for _, b, _ in pairs])
    critic = NeuralHarmonyCritic()
    optimizer = torch.optim.AdamW(critic.parameters(), lr=2e-3, weight_decay=1e-2)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    history: list[dict[str, float]] = []
    for epoch in range(1, epochs + 1):
        critic.train()
        perm = torch.randperm(clean_x.shape[0])
        total_loss = 0.0
        steps = 0
        for start in range(0, clean_x.shape[0], batch_size):
            idx = perm[start : start + batch_size]
            optimizer.zero_grad()
            sc = critic(clean_x[idx])
            sb = critic(bad_x[idx])
            loss = nn.functional.softplus(margin - (sc - sb)).mean()
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item())
            steps += 1
        scheduler.step()
        critic.eval()
        with torch.inference_mode():
            acc = float((critic(clean_x) > critic(bad_x)).float().mean().item())
        history.append(
            {
                "epoch": epoch,
                "loss": round(total_loss / max(steps, 1), 5),
                "train_pair_acc": round(acc, 4),
            }
        )
    return critic, history
