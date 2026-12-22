"""A crop-only test of planter recognition, with a matched intervention check."""

import base64
import io
import json

import numpy
import torch
from PIL import Image
from torch import nn

from tools.hybrid.gf816 import experiment
from tools.hybrid.gf818.policy import ROOT


def decode(data):
    return Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")


def crop(image, box):
    x = 20 + 40 * box["u"]
    y = image.height - 20 - 40 * box["b"]
    r = 20 * box["width"] + 6
    frame = image.crop((round(x - r), round(y - 2), round(x + r), round(y + 14)))
    return numpy.asarray(frame.resize((48, 16)), dtype=numpy.float32).transpose(2, 0, 1) / 255


def dataset(rows):
    images, labels = [], []
    for row in rows:
        for wall in row["walls"]:
            image = decode(wall["image"])
            for box in wall["boxes"]:
                images.append(crop(image, box))
                labels.append(float(box["yes"]))
    return torch.tensor(numpy.stack(images)), torch.tensor(labels)


def fit(x, y):
    torch.manual_seed(782)
    net = nn.Sequential(
        nn.Conv2d(3, 8, 3, padding=1),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Conv2d(8, 12, 3, padding=1),
        nn.ReLU(),
        nn.AdaptiveAvgPool2d((4, 4)),
        nn.Flatten(),
        nn.Linear(192, 1),
    )
    opt = torch.optim.AdamW(net.parameters(), lr=0.005)
    loss = nn.BCEWithLogitsLoss(pos_weight=(1 - y).sum() / y.sum())
    for _ in range(50):
        for idx in torch.randperm(len(x)).split(64):
            opt.zero_grad()
            loss(net(x[idx]).flatten(), y[idx]).backward()
            opt.step()
    return net.eval()


@torch.inference_mode()
def evaluate(net, data):
    x, y = data
    found = net(x).flatten() >= 0
    true = y.bool()
    return {
        "tp": int((found & true).sum()),
        "fp": int((found & ~true).sum()),
        "fn": int((~found & true).sum()),
        "tn": int((~found & ~true).sum()),
        "always_absent": float((~true).double().mean()),
    }


@torch.inference_mode()
def interventions(net):
    output = []
    for row in json.loads((ROOT / "edits.json").read_text()):
        left, right = map(decode, row["images"])
        diff = numpy.abs(numpy.asarray(left, dtype=int) - numpy.asarray(right, dtype=int)).max(
            axis=2
        )
        mask = numpy.zeros_like(diff, dtype=bool)
        results = []
        for box in row["boxes"]:
            if not box["yes"]:
                continue
            x, y = 20 + 40 * box["u"], left.height - 20 - 40 * box["b"]
            r = 20 * box["width"] + 6
            area = numpy.s_[round(y - 2) : round(y + 14), round(x - r) : round(x + r)]
            mask[area] = True
            chips = numpy.stack([crop(im, box) for im in (left, right)])
            a, b = torch.sigmoid(net(torch.tensor(chips))).flatten().tolist()
            results.append(dict(before=a, after=b, pixels=int((diff[area] >= 8).sum())))
        output.append(dict(id=row["id"], boxes=results, outside=int((diff[~mask] >= 8).sum())))
    return output


def main():
    torch.set_num_threads(1)
    panels = {}
    seen = set()
    for name, count in (("train", 48), ("diag", 24), ("eval", 24)):
        rows = json.loads((ROOT / f"{name}-views.json").read_text())
        keys = {r["key"] for r in rows}
        if len(keys) != count or len(rows) != count or keys & seen:
            raise ValueError("Missing or repeated contours")
        seen.update(keys)
        panels[name] = dataset(rows)
    net = fit(*panels["train"])
    torch.save(net.state_dict(), ROOT / "planters.pt")
    results = {name: evaluate(net, pair) for name, pair in panels.items()}
    for name, table in results.items():
        print(name, table)
    results["edits"] = interventions(net)
    for result in results["edits"]:
        print(result)
    experiment.write(ROOT / "vision.json", results)


if __name__ == "__main__":
    main()
