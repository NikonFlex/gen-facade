"""Common hard support and one seeded draw. No target, search or post-hoc geometry."""

import torch

from . import drawing, net
from .drawing import BOX

TEMP = 0.80


def proposal(logits, limits, t, rng):
    mask = torch.arange(21) > limits.unsqueeze(-1)
    mask[:, :, 8, 1] |= t[:, :, 0] == 3
    dist = (logits.masked_fill(mask, -1.0e6) / TEMP).softmax(-1)
    # One common uniform variate per address, regardless of earlier choices.
    u = torch.rand((*t.shape, 1), generator=rng)
    draw = (dist.cumsum(-1) < u).sum(-1).minimum(limits)
    # Span shape is conditional on sampled count in grouped autoregression.
    conditional = (t[:, :, 0] == -2) & (draw[:, :, 0] == 3)
    shape = logits[:, :, 8].masked_fill(torch.arange(drawing.VOCAB) == 1, -1.0e6)
    shape = (shape / TEMP).softmax(-1).cumsum(-1)
    alt = (shape < u[:, :, 8]).sum(-1).clamp_max(3)
    draw[:, :, 8] = torch.where(conditional, alt, draw[:, :, 8])
    prob = dist.gather(-1, draw.unsqueeze(-1)).squeeze(-1)
    return draw, prob


def maskgit(m, b, t, rng):
    hd = b.x[:, :, 0].bool().unsqueeze(-1)
    layout = ~hd & (torch.arange(12) < 2)
    limits = net.limits(b, m.method == BOX)
    for k, threshold in enumerate((0.80, 0.0, 0.80, 0.0, 0.93, 0.84, 0.68, 0.0)):
        guess, prob = proposal(m(b, t), limits, t, rng)
        stage = hd if k < 2 else layout if k < 4 else ~(hd | layout)
        take = stage & (t == -2) & (prob >= threshold)
        t = torch.where(take, guess, t)
        if k == 1:
            t = torch.where(hd & (torch.arange(12) >= 4), -1, t)
        if k == 3:
            t[:, :, 1].masked_fill_(~hd[:, :, 0] & ((t[:, :, 0] != 2) | (m.method == BOX)), -1)
    return t


def autoregressive(m, b, t, rng):
    lim = net.limits(b, False)
    for i in range(t.size(1)):
        sel = slice(i, i + 1)
        z = m(b, t)[:, sel]
        a, _ = proposal(z, lim[:, sel], t[:, sel], rng)
        t[:, sel] = a
        for j in range(len(t)):
            if i >= b.count[j]:
                t[j, i].masked_fill_(~torch.tensor(drawing.active(t[j, i].tolist(), False)), -1)
            else:
                t[j, i, 4:] = -1
    return t


def canonical(b, t, box):
    out = []
    for j in range(len(t)):
        rec = t[j, : int((b.wall[j] >= 0).sum())].tolist()
        for row in rec[int(b.count[j]) :]:
            active = drawing.active(row, box)
            row[:] = [v if on else -1 for v, on in zip(row, active, strict=True)]
        out.append(rec)
    return out


@torch.inference_mode()
def draw(m, jobs, seed, parents=None, masks=None):
    rng = torch.Generator().manual_seed(seed)
    b = net.pack(jobs)
    t = torch.full((*b.wall.shape, 12), -2)
    if parents is not None:
        for i, p in enumerate(parents):
            t[i, : len(p)] = torch.tensor(p)
            t[i, masks[i]] = -2
    sampler = autoregressive if m.method == "ar" else maskgit
    return canonical(b, sampler(m, b, t, rng), m.method == BOX)
