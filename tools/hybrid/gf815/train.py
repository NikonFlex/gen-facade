"""Fit the same candidate scorer with and without communication between openings."""

import copy
import hashlib
import json
import random
from pathlib import Path
from typing import NamedTuple

import torch
from torch import nn

from tools.hybrid.gf88 import network, policy
from tools.hybrid.gf815 import graph

ROOT = Path("outputs/gf815")
WEIGHTS = ROOT / "rankers.pt"
META = ROOT / "fit.json"
EPOCHS = 24
BATCH_SIZE = 64
EDGES = "graph"
NONE = "no_edges"


def unique(rows):
    for k in ("id", "key"):
        if len({r[k] for r in rows}) != len(rows):
            raise ValueError(f"Duplicate {k}")


def read(split, expected):
    docs = []
    for path in sorted((ROOT / split.value).glob("*.json")):
        row = json.loads(path.read_text())
        codes = [a["code"] for a in row["actions"]]
        if len(set(codes)) != len(codes) or not codes:
            raise ValueError("Invalid menu")
        if row["split"] != split.value or row["id"] != path.stem:
            raise ValueError(str(path))
        docs.append(row)
    if len(docs) != expected:
        raise ValueError(f"Expected {expected} homes, got {len(docs)}")
    unique(docs)
    return docs


def contexts(doc, index):
    # Histories exclude the candidate. A short menu may exhaust before step four.
    base = doc["base"]
    option = doc["actions"][index]
    others = [
        (a["code"], a["x"], a["result"]) for a in doc["actions"] if a["code"] != option["code"]
    ]
    rng = random.Random(782 + index)  # noqa: S311
    inputs, labels = [], []
    for target in policy.TARGETS:
        rng.shuffle(others)
        for k in range(policy.BUDGET):
            past = others[:k]
            best = network.state(base, past, target)
            inputs.append(network.features(base, option["x"], target, past))
            labels.append(network.targets(base, target, option["result"], best))
    return inputs, labels


class Dataset(NamedTuple):
    data: graph.Batch
    x: torch.Tensor
    y: torch.Tensor

    def scaled(self, mean, scale):
        return self._replace(x=((self.x - mean) / scale).clamp(-8, 8))

    def ablate(self):
        return self._replace(data=self.data.without_edges())


def pack(docs):
    pairs, x, y = [], [], []
    for doc in docs:
        for i, a in enumerate(doc["actions"]):
            pairs.append((doc, a["x"]))
            inputs, labels = contexts(doc, i)
            x.append(inputs)
            y.append(labels)
    return Dataset(graph.batch(pairs), torch.tensor(x), torch.tensor(y))


def objective(net, ds, ids):
    # Encode each graph once for all twelve target and history combinations.
    q = ds.x[ids]
    pooled = net.pool(ds.data.take(ids))
    z = pooled.unsqueeze(1).expand(-1, q.size(1), -1)
    logits = net.head(torch.cat([z, q], -1))
    return nn.functional.binary_cross_entropy_with_logits(logits, ds.y[ids])


def fit(seed, train, dev):
    torch.manual_seed(seed)
    net = graph.Ranker(train.data.nodes.size(-1), train.x.size(-1))
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    best = float("inf")
    history = []
    for epoch in range(1, EPOCHS + 1):
        net.train()
        for ids in torch.randperm(len(train.x)).split(BATCH_SIZE):
            optimizer.zero_grad()
            loss = objective(net, train, ids)
            loss.backward()
            optimizer.step()
        net.eval()
        with torch.no_grad():
            validation = objective(net, dev, slice(None)).item()
        history.append(validation)
        if validation < best:
            best = validation
            selected = epoch
            weights = copy.deepcopy(net.state_dict())
    return weights, dict(seed=seed, epoch=selected, loss=history)


def train_models(train, dev):
    mean = train.x.mean((0, 1))
    scale = train.x.std((0, 1)).clamp_min(1e-4)
    train, dev = train.scaled(mean, scale), dev.scaled(mean, scale)
    state = dict(mean=mean, scale=scale)
    report = dict(
        train=len(train.x), dev=len(dev.x), nodes=train.data.nodes.size(-1), queries=len(mean)
    )
    for mode in (EDGES, NONE):
        if mode == NONE:
            train, dev = train.ablate(), dev.ablate()
        state[mode], report[mode] = [], []
        for seed in network.SEEDS:
            weights, history = fit(seed, train, dev)
            state[mode].append(weights)
            report[mode].append(history)
            print(mode, seed, history["epoch"], min(history["loss"]), flush=True)
    return state, report


def main():
    if WEIGHTS.exists() or META.exists():
        raise FileExistsError("Use a new output directory")
    torch.set_num_threads(1)
    train = read(network.Split.TRAIN, 96)
    dev = read(network.Split.DEV, 24)
    unique(train + dev)
    state, report = train_models(pack(train), pack(dev))
    torch.save(state, WEIGHTS)
    report["digest"] = hashlib.sha256(WEIGHTS.read_bytes()).hexdigest()
    META.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
