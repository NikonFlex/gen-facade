"""Equal-capacity encoders. Only visibility, training task and coordinate code vary."""

from typing import NamedTuple

import torch
from torch import nn
from torch.nn import functional

from .drawing import FIELDS, VOCAB, features, rows

METHODS = ("multi", "box", "single", "ar")
SINGLE = "single"
WIDTH = 64
BUDGET = 135788


class Batch(NamedTuple):
    x: torch.Tensor
    niche: torch.Tensor
    wall: torch.Tensor
    length: torch.Tensor
    count: torch.Tensor


def pack(jobs):
    vectors = [features(p) for p, _ in jobs]
    n = max(map(len, vectors))
    x = torch.zeros(len(jobs), n, 24)
    wall = torch.full((len(jobs), n), -1)
    length = torch.zeros(len(jobs), n)
    for k, (p, _) in enumerate(jobs):
        r = list(rows(p))
        x[k, : len(r)] = torch.tensor(vectors[k])
        wall[k, : len(r)] = torch.tensor([i for i, _, _ in r])
        length[k, : len(r)] = torch.tensor([s["hi"] - s["lo"] if s else 0 for _, _, s in r])
    return Batch(
        x,
        torch.tensor([i for _, i in jobs]),
        wall,
        length,
        torch.tensor([len(p["walls"]) for p, _ in jobs]),
    )


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.norm = nn.LayerNorm(WIDTH)
        self.qkv = nn.Linear(WIDTH, WIDTH * 3)
        self.mix = nn.Linear(WIDTH, WIDTH)
        self.ff = nn.Sequential(
            nn.LayerNorm(WIDTH), nn.Linear(WIDTH, WIDTH * 2), nn.GELU(), nn.Linear(WIDTH * 2, WIDTH)
        )

    def forward(self, x, bias):
        b, n, _ = x.shape
        z = self.qkv(self.norm(x)).view(b, n, 3, 4, WIDTH // 4)
        q, k, v = z.permute(2, 0, 3, 1, 4).unbind()
        y = functional.scaled_dot_product_attention(q, k, v, attn_mask=bias)
        x = x + self.mix(y.transpose(1, 2).reshape(b, n, WIDTH))
        return x + self.ff(x)


def visibility(batch, method):
    w = batch.wall
    delta = (w.unsqueeze(-1) - w.unsqueeze(1)).abs()
    adj = (delta == 1) | (delta == batch.count[:, None, None] - 1)
    bias = (delta == 0) * 1.25 + adj * 0.5
    forbidden = (w[:, None, :] < 0).expand_as(delta)
    if method == "ar":
        forbidden = forbidden | torch.ones_like(delta, dtype=torch.bool).triu(diagonal=1)
    if method == SINGLE:
        forbidden = forbidden | ((delta > 0) & (w[:, :, None] >= 0))
    return bias.masked_fill(forbidden, -torch.inf).unsqueeze(1)


class Network(nn.Module):
    def __init__(self, method):
        super().__init__()
        self.method = method
        self.place = nn.Sequential(nn.Linear(24, WIDTH), nn.GELU(), nn.Linear(WIDTH, WIDTH))
        self.niche = nn.Embedding(8, WIDTH)
        self.code = nn.Embedding(FIELDS * (VOCAB + 2), 12)
        self.mix = nn.Linear(FIELDS * 12, WIDTH)
        self.layers = nn.ModuleList(Block() for _ in range(3))
        self.norm = nn.LayerNorm(WIDTH)
        self.out = nn.Linear(WIDTH, FIELDS * VOCAB)

    def forward(self, batch, t):
        if self.method == "ar":
            t = functional.pad(t[:, :-1], (0, 0, 1, 0), value=-2)
        addr = (t + 2) + torch.arange(FIELDS) * (VOCAB + 2)
        pos = self.place(batch.x) * 4 + self.niche(batch.niche).unsqueeze(1) * 0.35
        z = pos + self.mix(self.code(addr).flatten(2))
        bias = visibility(batch, self.method)
        for layer in self.layers:
            z = layer(z, bias)
        return self.out(self.norm(z)).unflatten(-1, (FIELDS, VOCAB))


def limits(b, box):
    """Inclusive class bounds. Do not mask collisions, misalignment or brief failures."""
    size = b.length + 1e-6
    w = (size * 10 - 9).floor().long().clamp(0, 16)
    n = (size >= 0.9).long() + (size >= 1.7).long() + (size >= 2.7).long()
    t = torch.tensor(
        [0, int(not box), 20, 20, 0, 0, 12, 12, 3, 3, 20 if box else 4, 20 if box else 4]
    )
    bounds = t.expand(*size.shape, FIELDS).clone()
    bounds[:, :, 0] = n
    bounds[:, :, 4] = bounds[:, :, 5] = w
    return torch.where(b.x[:, :, :1].bool(), torch.tensor([5, 5, 8, 5] + [0] * 8), bounds)
