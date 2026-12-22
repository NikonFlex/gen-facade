"""Learn a shared alignment score for a proposed shift, using pixels and the frozen CNN."""

import json

import numpy
import torch
from torch import nn

from tools.hybrid.gf812 import critic
from tools.hybrid.gf813 import rhythm

SHIFTS = numpy.arange(-30, 31, 5)
MODEL = rhythm.ROOT / "match.pt"
TRANSFER = "transfer"


def distance(a, b):
    delta = numpy.abs(a - b)
    centered = delta[:, 8:16]
    dx = numpy.abs(numpy.diff(a, axis=1) - numpy.diff(b, axis=1))
    return [
        v.mean((1, 2))
        for v in [delta, centered, dx, dx[:, 8:16], delta[:, 12:, 12:36], delta[:, :12, 12:36]]
    ]


def candidates(frames, prior):
    ref = frames[:, 0, 12:36].astype(numpy.float32) / 255
    options = []
    for cm in SHIFTS:
        dy = int(cm * critic.PPM / 100)
        patch = frames[:, 1, 12 - dy : 36 - dy].astype(numpy.float32) / 255
        err = numpy.abs(prior - cm) / 5
        cols = distance(ref, patch) + [numpy.minimum(err, 5), numpy.exp(-err)]
        options.append(numpy.stack(cols, axis=1))
    return numpy.stack(options, axis=1).astype(numpy.float32)


def model():
    return nn.Sequential(
        nn.Linear(8, 24), nn.ReLU(), nn.Linear(24, 12), nn.ReLU(), nn.Linear(12, 1), nn.Flatten(1)
    )


def base_net():
    fit = json.loads((rhythm.ROOT / "fit.json").read_text())
    if fit["sha256"] != critic.digest(rhythm.WEIGHTS):
        raise ValueError("unexpected base model")
    net = critic.network()
    net.load_state_dict(torch.load(rhythm.WEIGHTS, weights_only=True))
    return net


def inputs(net, frames):
    prior = critic.predict(net, frames)
    blocks = [
        candidates(frames[i : i + 256], prior[i : i + 256]) for i in range(0, len(prior), 256)
    ]
    return torch.from_numpy(numpy.concatenate(blocks))


def examples(net, data):
    rows, frames = rhythm.unique(data)
    labels = numpy.array([r["target"] for r in rows])
    y = numpy.searchsorted(SHIFTS, labels)
    numpy.testing.assert_allclose(SHIFTS[y], labels)
    return inputs(net, frames), torch.from_numpy(y)


def train(train_set, dev):
    x, y = train_set
    net = model()
    opt = torch.optim.AdamW(net.parameters(), lr=0.01)
    best = float("inf")
    history = []
    for epoch in range(20):
        for ids in torch.randperm(len(x)).split(128):
            loss = nn.functional.cross_entropy(net(x[ids]), y[ids])
            opt.zero_grad()
            loss.backward()
            opt.step()
        with torch.no_grad():
            error = 5 * float((net(dev[0]).argmax(1) - dev[1]).abs().float().mean())
        if error < best:
            best, selected = error, epoch + 1
            torch.save(net.state_dict(), MODEL)
        history.append(error)
    net.load_state_dict(torch.load(MODEL, weights_only=True))
    return net, selected, history


@torch.inference_mode()
def apply(net, base, data):
    rows, frames = data[:2]
    raw = SHIFTS[net(inputs(base, frames)).argmax(1).numpy()]
    raw[numpy.all(frames[:, 0] == frames[:, 1], axis=(1, 2))] = 0
    start = 0
    for row in rows:
        stop = start + len(row["target"])
        before = numpy.array(row["before"])
        row["match"] = rhythm.estimate(before, raw[start:stop])
        row["match_edges"] = raw[start:stop].tolist()
        start = stop
    if start != len(raw):
        raise ValueError("unmatched frames")
    return rows


def fit():
    torch.set_num_threads(2)
    torch.manual_seed(782)
    base = base_net()
    docs = rhythm.read([critic.TRAIN, critic.DEV])
    dev = rhythm.pack(docs, critic.DEV)
    train_set = examples(base, rhythm.pack(docs, critic.TRAIN))
    net, epoch, history = train(train_set, examples(base, dev))
    rows = apply(net, base, dev)
    thresholds = [
        critic.calibrate(
            [r["truth"][j] >= rhythm.LIMIT for r in rows], [r["match"][j] for r in rows]
        )
        for j in range(2)
    ]
    cfg = dict(sha256=critic.digest(MODEL), epoch=epoch, thresholds=thresholds, mae=history)
    (rhythm.ROOT / "match.json").write_text(json.dumps(cfg, indent=2))
    print(cfg)


if __name__ == "__main__":
    fit()
