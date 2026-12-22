"""Diagnose shutter additions with aligned full-project and decor-only counterfactuals."""

import json
from pathlib import Path

import torch
from torch import nn

from tools.hybrid.gf816.experiment import write
from tools.hybrid.gf818.vision import decode
from tools.hybrid.gf821 import change

ROOT = Path("outputs/gf822")
CHECKPOINT = change.ROOT / "change.pt"
COUNT = 48


def load(path):
    # GF8.21 saves only weights, so parameter indices must match change.fit.
    net = nn.Sequential(
        nn.Conv2d(1, 8, 3, padding=1),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Conv2d(8, 12, 3, padding=1),
        nn.ReLU(),
        nn.AdaptiveAvgPool2d((5, 5)),
        nn.Flatten(),
        nn.Linear(300, len(change.CLASSES)),
    )
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return net.eval()


def _chips(images, sample):
    if sample["job"] != change.SHUTTERS or sample["yes"] is not True:
        raise ValueError("Expected installed shutters")
    if sample["kind"] not in (change.STANDARD, change.REPAIR) or not sample["pair"]:
        raise ValueError("Invalid installation metadata")
    # Keep neighbouring shutters in the removal control to detect cross-window false alarms.
    for ref in (sample["reference"], sample["source"]):
        for target in (sample["image"], sample["removed"]):
            chip, _ = change.difference(images[ref], images[target], sample)
            yield chip


@torch.inference_mode()
def inspect(doc, net):
    samples = doc["samples"]
    if not samples:
        return []
    images = {key: decode(png) for key, png in doc["images"].items()}
    x = torch.stack([chip for sample in samples for chip in _chips(images, sample)])
    logits = net(x)
    if not torch.isfinite(logits).all():
        raise FloatingPointError("Non-finite visual score")
    labels = logits.argmax(dim=1).reshape(len(samples), 4).tolist()
    rows = []
    for sample, indices in zip(samples, labels, strict=True):
        predictions = [change.CLASSES[i] for i in indices]
        rows.append(
            dict(
                id=doc["id"],
                opening=sample["opening"],
                kind=sample["kind"],
                isolated=predictions[:2],
                direct=predictions[2:],
            )
        )
    return rows


def evaluate(root=ROOT, checkpoint=CHECKPOINT):
    paths = sorted((root / "eyes").glob("*.json"))
    if len(paths) != COUNT:
        raise ValueError("Incomplete panel of shutter checks")
    net = load(checkpoint)
    rows = []
    for path in paths:
        doc = json.loads(path.read_bytes())
        if path.stem != doc["id"]:
            raise ValueError(f"Inconsistent house identifier at {path}")
        rows.extend(inspect(doc, net))
    report = {
        name: change.metrics([(change.SHUTTERS, *row[name]) for row in rows])
        for name in ("isolated", "direct")
    }
    write(root / "vision.json", dict(rows=rows, **report))
    print(json.dumps(report))


if __name__ == "__main__":
    torch.set_num_threads(1)
    evaluate()
