"""A graph per proposed action, using only pre-evaluation geometry."""

from typing import NamedTuple

import torch
from torch import nn

EDGES = ("axis", "mirror", "neighbour", "room", "size", "wall")
ROOMS = ("living", "bedroom", "kitchen", "bath")
ROLES = ("garden", "street", "side")
HIDDEN = 16


def node(o, x):
    u, b, t, w = x["coords"][o["wall"]][o["index"]]
    du, db, dt, dw = u - o["u"], b - o["b"], t - o["t"], w - o["width"]
    change = abs(du) + abs(db) + abs(dt) + abs(dw)
    height = t - b
    left, right = u - w / 2, u + w / 2
    return [
        change > 1e-6,
        *[o["use"] == r for r in ROOMS],
        *[o["role"] == r for r in ROLES],
        o["floor"] - 1,
        o["u"] / o["length"],
        o["length"] / 12,
        o["area"] / 25,
        o["panes"] / 3,
        o["width"],
        o["height"],
        5 * du,
        5 * db,
        5 * dt,
        5 * dw,
        min(left, o["length"] - right),
        min(left - o["from"], o["to"] - right),
        o["floor"] * x["level"] - t,
        height / w,
        min(abs(u - a) for a in o["axes"]),
        w * height / (o["width"] * o["height"]) - 1,
    ]


class Batch(NamedTuple):
    nodes: torch.Tensor
    edges: torch.Tensor
    mask: torch.Tensor

    def without_edges(self):
        return self._replace(edges=torch.zeros_like(self.edges))

    def take(self, ids):
        return Batch(*(tensor[ids] for tensor in self))


def adjacency(doc, size):
    n = len(doc["nodes"])
    a = torch.zeros(len(EDGES), size, size)
    for k, relation in enumerate(EDGES):
        pairs = doc["edges"][relation]
        if not pairs:
            continue
        indices = torch.tensor(pairs)
        if indices.min() < 0 or indices.max() >= n or (indices[:, 0] == indices[:, 1]).any():
            raise ValueError("Invalid graph edge")
        i, j = indices.T
        a[k, i, j] = a[k, j, i] = 1
    # Mean separately per relation so common sizes cannot drown out axes.
    return (a / a.sum(-1, keepdim=True).clamp_min(1)).transpose(0, 1).reshape(-1, size)


def batch(items):
    size = max(len(d["nodes"]) for d, _ in items)
    nodes, edges, masks = [], [], []
    cache = {}
    for doc, x in items:
        if id(doc) not in cache:
            cache[id(doc)] = adjacency(doc, size)
        edges.append(cache[id(doc)])
        features = torch.tensor([node(o, x) for o in doc["nodes"]], dtype=torch.float32)
        masks.append(torch.arange(size) < len(features))
        nodes.append(nn.functional.pad(features, (0, 0, 0, size - len(features))))
    return Batch(torch.stack(nodes), torch.stack(edges), torch.stack(masks).unsqueeze(-1))


class Ranker(nn.Module):
    def __init__(self, nodes, queries):
        super().__init__()
        self.encode = nn.Sequential(nn.Linear(nodes, HIDDEN), nn.SiLU())
        self.layers = nn.ModuleList(nn.Linear(HIDDEN * (len(EDGES) + 1), HIDDEN) for _ in range(2))
        self.head = nn.Sequential(
            nn.Linear(queries + HIDDEN * 3, 48),
            nn.SiLU(),
            nn.Linear(48, 24),
            nn.SiLU(),
            nn.Linear(24, 4),
        )

    def pool(self, data):
        x = self.encode(data.nodes) * data.mask
        for layer in self.layers:
            message = torch.bmm(data.edges, x).reshape(*x.shape[:2], -1)
            update = nn.functional.silu(layer(torch.cat([x, message], -1)))
            x = (x + update) * data.mask
        changed = data.nodes[:, :, :1]
        local = (x * changed).sum(1) / changed.sum(1).clamp_min(1)
        mean = x.sum(1) / data.mask.sum(1)
        peak = x.masked_fill(~data.mask, -torch.inf).amax(1)
        return torch.cat([mean, local, peak], -1)

    def forward(self, data, query):
        return self.head(torch.cat([self.pool(data), query], -1))
