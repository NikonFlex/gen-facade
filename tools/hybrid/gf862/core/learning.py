"""Fixed training recipe with epoch checkpoints for all four arms and adaptation."""

import json
import sys
import time

import numpy
import torch
from torch.nn import functional

from . import inputs, net, targets
from .drawing import BOX

OUT = inputs.ROOT / "models"
EPOCHS = 24
BATCH = 32
SEED = 86220


def examples(plans, method):
    return targets.corpus(plans, method == BOX)[0]


def corruption(b):
    h = b.x[:, :, 0].bool()
    level = torch.rand(len(h), 1)
    per = torch.rand(h.shape)
    wall = torch.gather(torch.rand(h.shape), 1, b.wall.clamp_min(0))
    hide = torch.where(level < 0.20, wall < 0.4, per < 0.7)
    hide[:, 0] = True
    hide |= level > 0.72
    hide &= (level < 0.40) | (level > 0.72) | ~h
    geometry = (level > 0.56) & (level <= 0.72) & ~h
    return hide[:, :, None] & (~geometry[:, :, None] | (torch.arange(12) >= 2))


def loss(model, items):
    b = net.pack([(p, i) for p, i, _ in items])
    y = torch.full((*b.wall.shape, 12), -1)
    for k, (_, _, t) in enumerate(items):
        y[k, : len(t)] = torch.tensor(t)
    hidden = corruption(b) if model.method != "ar" else torch.ones_like(y, dtype=torch.bool)
    x = y.masked_fill(hidden, -2) if model.method != "ar" else y
    limits = net.limits(b, model.method == BOX)
    if (y > limits).any():
        raise ValueError("unrepresentable training label")
    z = model(b, x).masked_fill(torch.arange(21) > limits.unsqueeze(-1), -1.0e5)
    scored = hidden & (y >= 0)
    return functional.cross_entropy(z[scored], y[scored])


def epoch(m, data, opt, rng):
    order = rng.permutation(len(data))
    total = 0.0
    for start in range(0, len(order), BATCH):
        batch = [data[i] for i in order[start : start + BATCH]]
        opt.zero_grad(set_to_none=True)
        error = loss(m, batch)
        error.backward()
        torch.nn.utils.clip_grad_norm_(m.parameters(), 1.0)
        opt.step()
        total += error.item() * len(batch)
    return total / len(data)


def train(model, data, name, stats):
    rest = name == "rest"
    n = 4 if rest else EPOCHS
    rng = numpy.random.default_rng(SEED)
    opt = torch.optim.AdamW(model.parameters(), lr=0.00022 if rest else 0.002)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, n, eta_min=0.00008)
    logs = []
    for i in range(n):
        start = time.monotonic()
        ce = epoch(model, data, opt, rng)
        logs.append(dict(epoch=i + 1, loss=ce, elapsed=time.monotonic() - start))
        print(name, logs[-1], flush=True)
        schedule.step()
        torch.save(model.state_dict(), OUT / f"{name}.pt.tmp")
        (OUT / f"{name}.pt.tmp").replace(OUT / f"{name}.pt")
        inputs.store(
            OUT / f"{name}.json",
            dict(
                n=len(data),
                parameters=net.BUDGET,
                stats=stats,
                logs=logs,
                sha256=inputs.digest(OUT / f"{name}.pt"),
            ),
        )


def run(method):
    torch.set_num_threads(1)
    torch.manual_seed(SEED)
    OUT.mkdir(exist_ok=True)
    data, stats = targets.corpus(
        json.loads((inputs.FILES / "base.json").read_text()), method == BOX
    )
    model = net.Network(method)
    if sum(v.numel() for v in model.parameters()) != net.BUDGET:
        raise ValueError("parameter budget")
    train(model, data, method, stats)


if __name__ == "__main__":
    run(sys.argv[1])
