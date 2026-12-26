"""Условный CEGAR-Inpainter: multi.pt + нулево-инициализированный адаптер контрпримера."""

from pathlib import Path

import torch
from torch import nn

from tools.hybrid.gf862.core import net

from .counterexample import CEGAR_DIM


class CegarNetwork(nn.Module):
    """Оболочка над замороженной архитектурой gf862 Network('multi') с 14-канальным входом."""

    def __init__(self, cegar_dim: int = CEGAR_DIM) -> None:
        super().__init__()
        self.method = "multi"
        self.base = net.Network("multi")
        self.cegar_proj = nn.Linear(cegar_dim, net.WIDTH, bias=False)
        nn.init.zeros_(self.cegar_proj.weight)

    def load_multi_backbone(self, weights_path: Path) -> None:
        state = torch.load(weights_path, map_location="cpu", weights_only=True)
        self.base.load_state_dict(state)

    def forward(
        self,
        batch: net.Batch,
        tokens: torch.Tensor,
        cegar: torch.Tensor | None = None,
    ) -> torch.Tensor:
        addr = (tokens + 2) + torch.arange(net.FIELDS) * (net.VOCAB + 2)
        pos = self.base.place(batch.x) * 4 + self.base.niche(batch.niche).unsqueeze(1) * 0.35
        z = pos + self.base.mix(self.base.code(addr).flatten(2))
        if cegar is not None:
            z = z + self.cegar_proj(cegar)
        bias = net.visibility(batch, self.base.method)
        for layer in self.base.layers:
            z = layer(z, bias)
        return self.base.out(self.base.norm(z)).unflatten(-1, (net.FIELDS, net.VOCAB))
