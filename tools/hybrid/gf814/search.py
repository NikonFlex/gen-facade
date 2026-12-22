"""Find windows across the facade by comparing both jambs on a ground-truth-free grid."""

import base64
import enum
import io
import json
from pathlib import Path

import numpy
import torch
from PIL import Image
from torch import nn

from tools.hybrid.gf812 import critic

ROOT = Path("outputs/gf814")
WEIGHTS = ROOT / "wall.pt"
CM_PER_PIXEL = 2.5
PAD = 20
WIDTHS = (-20, -10, 0, 10, 20, 30)
FEATURES = 18


class Kind(enum.Enum):
    WINDOW = "window"


def candidates(edges, length):
    shifts = numpy.arange(-int(length // 5), int(length // 5) + 1) * 5
    starts = numpy.asarray(edges) + shifts[:, None]
    pairs = (
        starts[:, None, :] + numpy.asarray(WIDTHS)[None, :, None] * numpy.array([-0.5, 0.5])
    ).reshape(-1, 2)
    left, right = pairs.T
    valid = (left >= 0) & (right <= length + 1e-6) & (right > left)
    return pairs[valid]


def align(options, scores):
    """Prefix maxima on right endpoints give the best non-intersecting chain."""
    value = scores[0]
    back = []
    for a, b, score in zip(options[:-1], options[1:], scores[1:], strict=True):
        order = a[:, 1].argsort()
        ordered = value[order]
        best = numpy.maximum.accumulate(ordered)
        indices = numpy.maximum.accumulate(
            numpy.where(ordered == best, numpy.arange(len(order)), 0)
        )
        end = numpy.searchsorted(a[order, 1], b[:, 0] + 1e-6, side="right") - 1
        back.append(order[indices[end]])
        value = score + numpy.where(end >= 0, best[end], -numpy.inf)
    if not numpy.isfinite(value.max()):
        raise ValueError("no ordered assignment")
    path = [int(value.argmax())]
    for parents in reversed(back):
        path.append(int(parents[path[-1]]))
    return list(reversed(path))


def load_image(encoded, box):
    with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True))) as im:
        if list(im.size) != box:
            raise ValueError("wrong scale")
        return numpy.asarray(im.convert("L"), dtype=numpy.float32) / 255


def edges(o):
    return numpy.round([100 * o["u"] - 50 * o["width"], 100 * o["u"] + 50 * o["width"]], 6)


def grid(wall, window):
    pairs = candidates(edges(window), wall["wall"]["length"] * 100)
    for o in wall["before"]:
        if o["kind"] == Kind.WINDOW.value or o["t"] <= window["b"] or o["b"] >= window["t"]:
            continue
        lo, hi = edges(o)
        pairs = pairs[(pairs[:, 0] >= hi - 1e-6) | (pairs[:, 1] <= lo + 1e-6)]
    return pairs


def strips(image, o):
    bottom = len(image) - PAD
    a = bottom - round(o["t"] * 40)
    b = bottom - round(o["b"] * 40)
    if a < 4 or b + 4 > len(image):
        raise ValueError("window outside frame")
    return numpy.stack(
        [
            image[a - 4 : a + 4].mean(0),
            image[b - 4 : b + 4].mean(0),
            *[part.mean(0) for part in numpy.array_split(image[a:b], 6)],
        ]
    )


def side(source, target, x, offsets):
    idx = PAD + int(numpy.floor(x / CM_PER_PIXEL + 0.500001)) + numpy.arange(-9, 9)
    shifts, inv = numpy.unique(numpy.rint(offsets / CM_PER_PIXEL).astype(int), return_inverse=True)
    ref = source[:, idx][None, :, :]
    obs = target[:, idx + shifts[:, None]].transpose(1, 0, 2)
    diff = numpy.abs(obs - ref)
    grad = numpy.abs(numpy.diff(obs, axis=2) - numpy.diff(ref, axis=2))
    parts = [
        diff,
        diff[:, :, :9],
        diff[:, :, 9:],
        diff[:, :2],
        diff[:, 2:, 6:12],
        grad,
        grad[:, 2:, 6:12],
    ]
    return numpy.stack([p.mean((1, 2)) for p in parts], 1)[inv]


def features(images, window, pairs):
    a, b = edges(window)
    source, target = (strips(im, window) for im in images)
    left, right = pairs.T
    left_side = side(source, target, a, left - a)
    right_side = side(source, target, b, right - b)
    movement = numpy.abs((right - b) + (left - a)) / 2
    resize = numpy.abs((right - b) - (left - a))
    extra = numpy.stack([numpy.log1p(movement / 5), resize / 10, movement == 0, resize == 0], 1)
    return numpy.column_stack([left_side, right_side, extra]).astype(numpy.float32)


def template(x):
    return -(x[:, 0] + x[:, 7]) - 1e-6 * (x[:, 14] + x[:, 15])


def scan(wall, images):
    for i, window in enumerate(wall["before"]):
        if window["kind"] == Kind.WINDOW.value:
            pairs = grid(wall, window)
            yield i, pairs, features(images, window, pairs)


def examples(docs):
    for doc in docs:
        for wall in doc["samples"]:
            source = load_image(wall["source"], wall["box"])
            for index, row in enumerate(wall["rows"]):
                if "skip" in row:
                    continue
                target = load_image(row["image"], wall["box"])
                yield (doc["id"], wall["w"], index), wall, row, (source, target)


def read(split, count):
    docs = []
    for path in sorted((ROOT / split).glob("*.json")):
        d = json.loads(path.read_text())
        if path.stem != d["id"] or d["split"] != split:
            raise ValueError(str(path))
        docs.append(d)
    if len(docs) != count:
        raise ValueError(f"{split} incomplete")
    critic.guard(docs)
    return docs


def training(docs):
    out = []
    for _, wall, row, images in examples(docs):
        for i, pairs, x in scan(wall, images):
            truth = edges(row["after"][i])
            indices = numpy.flatnonzero(numpy.max(abs(pairs - truth), axis=1) < 1e-5)
            if len(indices) != 1:
                raise ValueError(f"unreachable label {truth}")
            j = indices.item()
            scores = template(x)
            scores[j] = -numpy.inf
            # Only the training loss sees the positive and the strongest false matches.
            out.append(x[numpy.r_[j, numpy.argsort(-scores)[:31]]])
    return torch.from_numpy(numpy.stack(out))


def network():
    return nn.Sequential(
        nn.Linear(FEATURES, 32), nn.ReLU(), nn.Linear(32, 16), nn.ReLU(), nn.Linear(16, 1)
    )


def fit():
    torch.manual_seed(782)
    torch.set_num_threads(2)
    train, dev = read(critic.TRAIN, 96), read(critic.DEV, 24)
    critic.guard(train + dev)
    x, y = training(train), training(dev)
    net = network()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.004)
    history = []
    best = float("inf")
    for epoch in range(20):
        net.train()
        for idx in torch.randperm(len(x)).split(128):
            loss = nn.functional.cross_entropy(
                net(x[idx]).squeeze(-1), torch.zeros(len(idx), dtype=torch.long)
            )
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        with torch.no_grad():
            scores = net(y).squeeze(-1)
            rate = float((scores[:, 0] <= scores[:, 1:].amax(1)).float().mean())
        if rate < best:
            selected, best = epoch + 1, rate
            torch.save(net.state_dict(), WEIGHTS)
        history.append(rate)
    config = dict(
        train=len(x), dev=len(y), epoch=selected, errors=history, sha256=critic.digest(WEIGHTS)
    )
    (ROOT / "fit.json").write_text(json.dumps(config, indent=2))
    print(config)


if __name__ == "__main__":
    fit()
