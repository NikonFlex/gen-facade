"""Independent estimate of head and sill movement from two elevation images."""

import argparse
import copy
import json

import numpy
import torch
from torch import nn

from tools.hybrid.gf88 import network
from tools.hybrid.gf814 import search
from tools.hybrid.gf816 import experiment

SHIFTS = numpy.arange(-20, 61, 5)
RADIUS = 10
WEIGHTS = experiment.ROOT / "sight.pt"
INFO = experiment.ROOT / "sight-fit.json"


def strips(before, after, window, field):
    """Only original geometry is available to place the strips."""
    if before.shape != after.shape:
        raise ValueError("Mismatched images")
    scale = 100 / search.CM_PER_PIXEL
    x = search.PAD + round(window["u"] * scale)
    y = len(before) - search.PAD - round(window[field] * scale)
    width = max(4, round(window["width"] * scale * 0.32))
    left, right = x - width, x + width
    if left < 0 or right > before.shape[1]:
        raise ValueError("Window outside image")
    indices = y + numpy.arange(-RADIUS, RADIUS)
    shifts = numpy.rint(SHIFTS / search.CM_PER_PIXEL).astype(int)
    target = indices[None, :] - shifts[:, None]
    current = after[numpy.clip(target, 0, len(after) - 1), left:right]
    ref = before[indices, left:right]
    mean = current.mean(2)
    diff = numpy.abs(mean - ref.mean(1))
    texture = numpy.abs(current.std(2) - ref.std(1))
    grad = numpy.abs(numpy.diff(mean, axis=1) - numpy.diff(ref.mean(1)))
    return numpy.column_stack(
        [
            diff.mean(1),
            diff[:, 7:13].mean(1),
            texture.mean(1),
            grad.mean(1),
            numpy.abs(current - ref).mean((1, 2)),
            diff,
            grad,
        ]
    ).astype(numpy.float32)


def examples(split, count):
    docs = experiment.read(split, count)
    for d in docs:
        frames = json.loads((experiment.ROOT / "images" / split / (d["id"] + ".json")).read_text())
        if frames["id"] != d["id"] or frames["split"] != split:
            raise ValueError("Wrong house")
        for code, images in frames["shots"].items():
            candidate = next(a for a in d["actions"] if a["code"] == int(code))
            for w, image in images.items():
                source = frames["walls"][w]
                before = search.load_image(source["left"], source["box"])
                after = search.load_image(image, source["box"])
                for node in d["nodes"]:
                    if node["wall"] != int(w):
                        continue
                    for k, field in enumerate(("b", "t"), 1):
                        features = strips(before, after, node, field)
                        # Labels are only used by training and reporting, never to crop an image.
                        pos = candidate["x"]["coords"][int(w)][node["index"]][k]
                        delta = round((pos - node[field]) * 100, 6)
                        tag = dict(
                            id=d["id"],
                            code=int(code),
                            wall=int(w),
                            index=node["index"],
                            field=field,
                        )
                        yield features, delta, tag


def tensors(split, n):
    x, delta, tags = zip(*examples(split.value, n), strict=True)
    truth = numpy.array(delta)[:, None] == SHIFTS
    if not (truth.sum(1) == 1).all():
        raise ValueError("Label outside search grid")
    return torch.from_numpy(numpy.stack(x)), torch.tensor(truth.argmax(1)), tags


def make(width):
    return nn.Sequential(nn.Linear(width, 24), nn.SiLU(), nn.Linear(24, 1))


def fit():
    if WEIGHTS.exists() or INFO.exists():
        raise FileExistsError("Use a new directory")
    torch.manual_seed(782)
    x, y, _ = tensors(network.Split.TRAIN, 96)
    dev, answer, _ = tensors(network.Split.DEV, 24)
    mean = x.mean((0, 1))
    scale = x.std((0, 1)).clamp_min(0.001)
    net = make(x.shape[-1])
    opt = torch.optim.AdamW(net.parameters(), lr=0.01)
    best = float("inf")
    for epoch in range(60):
        for ids in torch.randperm(len(x)).split(64):
            opt.zero_grad()
            loss = nn.functional.cross_entropy(net((x[ids] - mean) / scale).squeeze(-1), y[ids])
            loss.backward()
            opt.step()
        with torch.no_grad():
            pred = net((dev - mean) / scale).squeeze(-1)
            err = nn.functional.cross_entropy(pred, answer).item()
            if err < best:
                best = err
                state = copy.deepcopy(net.state_dict())
                selected = epoch + 1
    torch.save(dict(state=state, mean=mean, scale=scale), WEIGHTS)
    experiment.write(
        INFO,
        dict(
            train=len(x), dev=len(dev), epoch=selected, loss=best, digest=experiment.digest(WEIGHTS)
        ),
    )


@torch.inference_mode()
def evaluate():
    if experiment.digest(WEIGHTS) != json.loads(INFO.read_text())["digest"]:
        raise ValueError("Changed weights")
    data = torch.load(WEIGHTS, weights_only=True, map_location="cpu")
    x, y, tags = tensors(network.Split.TEST, 48)
    net = make(x.shape[-1])
    net.load_state_dict(data["state"])
    net.eval()
    selected = net((x - data["mean"]) / data["scale"]).squeeze(-1).argmax(1)
    rows = [
        dict(tag, truth=int(SHIFTS[j]), prediction=int(SHIFTS[k]), template=int(SHIFTS[m]))
        for tag, j, k, m in zip(tags, y, selected, x[:, :, 0].argmin(1), strict=True)
    ]
    experiment.write(experiment.ROOT / "sight.json", rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit", action="store_true")
    torch.set_num_threads(1)
    if parser.parse_args().fit:
        fit()
    else:
        evaluate()
