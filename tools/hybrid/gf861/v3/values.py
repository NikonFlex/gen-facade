"""Multi-target simulator surrogate and a discrete value-based attention policy."""

import json
import time
from pathlib import Path

import torch
from torch import nn
from torch.nn import functional

from tools.hybrid.gf861.v3 import features

ROOT = Path("outputs/gf861-v3")
CHECKPOINT = ROOT / "models"
EPOCHS = 16
BATCH = 128


def dense(width, channels):
    layers = []
    for size in channels:
        layers.extend([nn.Linear(width, size), nn.SiLU()])
        width = size
    return nn.Sequential(*layers, nn.Linear(width, 5))


class SurrogateRanker(nn.Module):
    def __init__(self, width):
        super().__init__()
        self.net = dense(width, [256, 256, 128])

    def forward(self, x):
        return self.net(x)


class PatchPolicy(nn.Module):
    def __init__(self, width, room):
        super().__init__()
        self.query = nn.Linear(width, 64)
        self.encode = nn.Sequential(nn.Linear(room, 64), nn.SiLU(), nn.Linear(64, 128))
        self.output = dense(width + 64, [512, 512, 128])

    def forward(self, x, rooms):
        keys, values = self.encode(rooms).chunk(2, -1)
        logits = (self.query(x).unsqueeze(1) * keys).sum(-1) / 8
        mask = rooms.abs().sum(-1) == 0
        weights = logits.masked_fill(mask, -1e6).softmax(-1)
        attended = (weights.unsqueeze(-1) * values).sum(1)
        return self.output(torch.cat((x, attended), -1))


def loss(pred, truth):
    binary = functional.binary_cross_entropy_with_logits(pred[:, :2], truth[:, :2])
    score = functional.binary_cross_entropy_with_logits(pred[:, 4], truth[:, 4])
    physical = functional.smooth_l1_loss(pred[:, 2:4], truth[:, 2:4], reduction="none")
    return binary + score * 0.45 + (physical.mean(1) * truth[:, 0]).mean()


def examples(doc, repairs):
    g = doc["graph"]
    base = features.geometry(g)
    for row in doc["rows"]:
        context = base + row["intent"]
        if repairs:
            if row["parent"] is None:
                continue
            parent = doc["rows"][row["parent"]]
            inputs = features.revision(g, context, parent, row["changes"])
        else:
            inputs = (features.observation(g, context, row["dsl"]),)
        labels = [
            row["ok"],
            row["eligible"],
            (row["light"] or 0) / 400,
            (row["privacy"] or 0) / 47,
            row["score"],
        ]
        yield (*inputs, labels)


def data(repairs):
    rows = []
    for path in sorted((ROOT / "train").glob("*.json")):
        rows.extend(examples(json.loads(path.read_bytes()), repairs))
    return [torch.tensor(t, dtype=torch.float32) for t in zip(*rows, strict=True)]


def epoch(net, batch, opt):
    total = 0.0
    for ix in torch.randperm(len(batch[0])).split(BATCH):
        *x, y = [t[ix] for t in batch]
        err = loss(net(*x), y)
        opt.zero_grad(set_to_none=True)
        err.backward()
        opt.step()
        total += float(err.detach()) * len(ix)
    return total / len(batch[0])


def fit(name):
    torch.manual_seed(86103)
    start = time.perf_counter()
    batch = data(name == "patch")
    dims = [int(t.shape[-1]) for t in batch[:-1]]
    model = (PatchPolicy if len(dims) == 2 else SurrogateRanker)(*dims)
    opt = torch.optim.AdamW(model.parameters(), lr=0.002, weight_decay=0.002)
    history = []
    checkpoint = CHECKPOINT / f"{name}.pt"
    for i in range(EPOCHS):
        history.append(epoch(model, batch, opt))
        if (i + 1) % 4 == 0:
            tmp = checkpoint.with_suffix(".tmp")
            torch.save(dict(state=model.state_dict(), dims=dims), tmp)
            tmp.replace(checkpoint)
            print(name, i + 1, history[-1], time.perf_counter() - start, flush=True)
    stats = dict(
        parameters=sum(p.numel() for p in model.parameters()),
        seconds=time.perf_counter() - start,
        bytes=checkpoint.stat().st_size,
        losses=history,
        rows=len(batch[0]),
        dims=dims,
    )
    checkpoint.with_suffix(".json").write_text(json.dumps(stats, indent=2))


def load(name):
    payload = torch.load(CHECKPOINT / f"{name}.pt", weights_only=True, map_location="cpu")
    model = (PatchPolicy if name == "patch" else SurrogateRanker)(*payload["dims"])
    model.load_state_dict(payload["state"])
    return model.eval()


def predictions(net, inputs):
    columns = [torch.tensor(t, dtype=torch.float32) for t in zip(*inputs, strict=True)]
    y = net(*columns)
    out = y.sigmoid()
    out[:, 2] = y[:, 2].clamp(0, 3) * 400
    out[:, 3] = y[:, 3].clamp(0, 4.27) * 47
    return out.tolist()


if __name__ == "__main__":
    torch.set_num_threads(1)
    for key in ["rank", "patch"]:
        fit(key)
