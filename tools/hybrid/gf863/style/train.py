"""One fixed run on fresh source only. No evaluation data loaded by this module."""

import time

import numpy
import torch
from torch import nn
from torch.nn import functional

from tools.hybrid.gf862.core import inputs, learning, net

from . import data, models

OUT = data.OUT


def step(optimizer, err):
    optimizer.zero_grad(set_to_none=True)
    err.backward()
    optimizer.step()


def save(name, m, log):
    path = OUT / f"{name}.pt"
    torch.save(m.state_dict(), path.with_suffix(".tmp"))
    path.with_suffix(".tmp").replace(path)
    inputs.store(
        OUT / f"{name}.json",
        dict(
            sha256=inputs.digest(path), log=log, parameters=sum(v.numel() for v in m.parameters())
        ),
    )
    if len(log) % 10 == 0 or len(log) == 1:
        print(name, len(log), log[-1], flush=True)


def train_encoder(rows, name, scale, ds):
    torch.manual_seed(8632)
    m = models.Encoder()
    opt = torch.optim.AdamW(m.parameters(), lr=0.003)
    rng = numpy.random.default_rng(8632)
    log = []
    for _ in range(60):
        total = 0.0
        order = rng.permutation(len(rows))
        for i in range(0, len(rows), 64):
            r = [rows[j] for j in order[i : i + 64]]
            y = models.targets(r)
            style, geo = m(models.pack([a["style"] for a in r]), scale)
            err = functional.cross_entropy(style, y["label"]) + models.multi_loss(geo, y, ds)
            step(opt, err)
            total += err.item() * len(r)
        log.append(total / len(rows))
        if len(log) % 20 == 0:
            save(name, m, log)
    with torch.no_grad():
        return m.encoder(models.pack([a["style"] for a in rows]))


def head(name):
    return models.mlp(models.DIM, 26) if name.endswith("mlp") else nn.Linear(models.DIM, 26)


def train_probe(name, z, y, ds):
    torch.manual_seed(8633)
    m = head(name)
    opt = torch.optim.AdamW(m.parameters(), lr=0.01)
    log = []
    for _ in range(180):
        err = models.probe_loss(m(z), y, ds)
        step(opt, err)
        log.append(err.item())
    save(name, m, log)


def train_pair(rows, mode):
    torch.manual_seed(8634)
    m = models.Contrast()
    opt = torch.optim.AdamW(m.parameters(), lr=0.003)
    batches = [models.pair_batch(rows[j::8], mode) for j in range(8)]
    labels = torch.arange(len(rows) // 8)
    log = []
    for _ in range(60):
        total = 0.0
        for pair in batches:
            logits = m(*pair)
            err = (
                functional.cross_entropy(logits, labels)
                + functional.cross_entropy(logits.T, labels)
            ) / 2
            step(opt, err)
            total += err.item()
        log.append(total / 8)
        if len(log) % 20 == 0:
            save("pair_" + mode, m, log)


def generator():
    m = net.Network("multi")
    m.niche = nn.Linear(models.DIM, net.WIDTH)
    return m


def train_generator(rows, name, c):
    torch.manual_seed(8635)
    m = generator()
    rng = numpy.random.default_rng(8635)
    pool = [(r["plan"], v, r["tokens"]) for r, v in zip(rows, c.tolist(), strict=True)]
    opt = torch.optim.AdamW(m.parameters(), lr=0.002)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, 20, eta_min=0.00008)
    log = []
    for _ in range(20):
        log.append(learning.epoch(m, pool, opt, rng))
        sched.step()
        save("gen_" + name, m, log)


def train_features(rows):
    y = models.targets(rows)
    dim = y["dimensions"]
    ds = dim.mean(0), dim.std(0).clamp_min(0.01)
    g = torch.tensor([r["glass"] for r in rows])
    stats = {"ds": [v.tolist() for v in ds]}
    for name, scale in [("plain", 0.0), ("grl", 0.5)]:
        z = train_encoder(rows, name, scale, ds)
        ns = models.norms(z, g)
        stats[name] = [v.tolist() for v in ns]
        cond = models.controls(z, g, ns)
        for probe in ("linear", "mlp"):
            train_probe(name + "_" + probe, cond["z"], y, ds)
    inputs.store(OUT / "stats.json", stats)
    return cond


def main():
    torch.set_num_threads(1)
    if (OUT / "train.json").exists():
        raise FileExistsError("Training already started")
    start = time.monotonic()
    plans = data.load("base")
    rows = data.records(plans)
    if len(plans) != 151 or len(rows) != 1208:
        raise ValueError("Invalid training panel")
    inputs.store(
        OUT / "train.json",
        dict(
            ids=[inputs.identify(p) for p in plans],
            samples=[
                {
                    k: r[k]
                    for k in (
                        "id",
                        "label",
                        "style",
                        "glass",
                        "form",
                        "corners",
                        "dimensions",
                        "tokens",
                    )
                }
                for r in rows
            ],
        ),
    )
    cond = train_features(rows)
    for name, c in cond.items():
        train_generator(rows, name, c)
    for mode in data.MODES:
        train_pair(rows, mode)
    paths = sorted(OUT.glob("*.pt")) + [OUT / "stats.json", OUT / "train.json"]
    inputs.store(OUT / "trained.json", {p.name: inputs.digest(p) for p in paths})
    print("seconds", time.monotonic() - start, flush=True)


if __name__ == "__main__":
    main()
