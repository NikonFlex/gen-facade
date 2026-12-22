"""Paired planter interventions and a previously unused set of contours."""

import json

import torch
from torch import nn

from tools.hybrid.gf816 import experiment
from tools.hybrid.gf818 import vision

ROOT = vision.ROOT


class Edges(nn.Module):
    def forward(self, x):
        gray = x.mean(dim=1, keepdim=True)
        delta = torch.diff(gray, dim=2, prepend=gray[:, :, :1])
        return torch.cat([gray, delta, delta.abs()], dim=1)


def load(name):
    return json.loads((ROOT / (name + ".json")).read_text())


def main():
    torch.set_num_threads(1)
    original, pairs = load("train-views"), load("paired")
    if len(pairs) != 48 or [r["key"] for r in original] != [r["key"] for r in pairs]:
        raise ValueError("Unmatched training panels")
    x, y = vision.dataset(original + pairs)
    print("added pairs", len(vision.dataset(pairs)[1]) // 2)
    net = nn.Sequential(Edges(), vision.fit(Edges()(x), y)).eval()
    torch.save(net.state_dict(), ROOT / "paired.pt")
    baseline = vision.fit(*vision.dataset(original))
    seen = {r["key"] for r in original}
    result = {}
    for name in ("diag-views", "eval-views", "reserve"):
        rows = load(name)
        keys = {r["key"] for r in rows}
        if len(keys) != len(rows) or seen & keys:
            raise ValueError("Overlapping contours")
        seen.update(keys)
        data = vision.dataset(rows)
        result[name] = dict(
            houses=len(rows), rgb=vision.evaluate(baseline, data), paired=vision.evaluate(net, data)
        )
        print(name, result[name])
    result["edits"] = vision.interventions(net)
    for row in result["edits"]:
        print(row["id"], [(round(x["before"], 3), round(x["after"], 3)) for x in row["boxes"]])
    experiment.write(ROOT / "second.json", result)


if __name__ == "__main__":
    main()
