"""Small cyclic message-passing networks and independent geometry probes."""

import torch
from torch import nn
from torch.nn import functional

from . import data

DIM = 16


def pack(graphs):
    sizes = torch.tensor([len(g) for g in graphs])
    index = torch.arange(int(sizes.max()))[None, :]
    rows = torch.arange(len(graphs))[:, None]
    edges = [(rows, (index + k) % sizes[:, None]) for k in (-1, 1)]
    x = nn.utils.rnn.pad_sequence(
        [torch.tensor(g, dtype=torch.float32) for g in graphs], batch_first=True
    )
    return x, edges, (index < sizes[:, None]).unsqueeze(-1)


class Cycle(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.inp = nn.Linear(width, 48)
        self.hops = nn.ModuleList([nn.Linear(144, 48) for _ in range(2)])
        self.z = nn.Linear(48, DIM)

    def forward(self, graph):
        x, edges, mask = graph
        h = functional.gelu(self.inp(x))
        for layer in self.hops:
            msg = torch.cat([h, *[h[e] for e in edges]], dim=-1)
            h = h + functional.gelu(layer(msg))
        return self.z((h * mask).sum(1) / mask.sum(1))


def reverse(z, scale):
    return z.detach() * (1 + scale) - z * scale


def mlp(width, out):
    return nn.Sequential(nn.Linear(width, 64), nn.GELU(), nn.Linear(64, out))


class Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder = Cycle(16)
        self.adversary = mlp(DIM, 12)
        self.style = nn.Linear(DIM, 8)

    def forward(self, x, scale):
        z = self.encoder(x)
        return self.style(z), self.adversary(reverse(z, scale))


class Contrast(nn.Module):
    def __init__(self):
        super().__init__()
        self.plan = Cycle(9)
        self.side = Cycle(8)

    def forward(self, p, s):
        a = functional.normalize(self.plan(p))
        b = functional.normalize(self.side(s))
        return a @ b.T / 0.1


def pair_batch(rows, mode, shift=False):
    a, b = [], []
    for r in rows:
        p, w = data.views(r["plan"], r["walls"], mode)
        if shift:
            p = [left[:-4] + right[-4:] for left, right in zip(p, p[1:] + p[:1], strict=True)]
        a.append(p)
        b.append(w)
    return pack(a), pack(b)


def norms(z, g):
    return z.mean(0), z.std(0).clamp_min(1e-6), g.mean(), g.std().clamp_min(1e-6)


def controls(z, g, stats):
    mu, sd, m, s = stats
    return dict(
        none=torch.zeros_like(z), glass=((g - m) / s)[:, None].expand_as(z), z=(z - mu) / sd
    )


def targets(rows):
    y = {k: torch.tensor([a[k] for a in rows]) for k in ("label", "form", "corners", "dimensions")}
    return y


def multi_loss(out, y, stats):
    m, s = stats
    err = functional.mse_loss(out[:, :9], (y["dimensions"] - m) / s)
    return err + functional.cross_entropy(out[:, 9:12], y["corners"])


def probe_loss(out, y, stats):
    return (
        multi_loss(out, y, stats)
        + functional.cross_entropy(out[:, 12:18], y["form"])
        + functional.cross_entropy(out[:, 18:], y["label"])
    )


def decode_probe(out, stats):
    m, s = stats
    return dict(
        dimensions=(out[:, :9] * s + m).tolist(),
        corners=out[:, 9:12].argmax(1).tolist(),
        form=out[:, 12:18].argmax(1).tolist(),
        label=out[:, 18:].argmax(1).tolist(),
    )
