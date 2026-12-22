"""Estimate window head motion from two registered raster crops, in centimetres."""

import base64
import copy
import hashlib
import io
import json
from pathlib import Path

import numpy
import torch
from PIL import Image
from torch import nn

ROOT = Path("outputs/gf812")
SIZE = 48
PPM = SIZE / 1.2
TRAIN, DEV, HOLD, REPLAY = "train", "dev", "hold", "replay"
METHODS = ("cnn", "template")
WEIGHTS = ROOT / "head.pt"


def guard(docs):
    seen = set()
    for doc in docs:
        for key in ("id", "key"):
            marker = (key, doc[key])
            if marker in seen:
                raise ValueError(f"duplicate {marker}")
            seen.add(marker)


def docs_for(splits):
    docs = []
    for split in splits:
        paths = sorted((ROOT / split).glob("*.json"))
        if not paths:
            raise ValueError(f"missing {split}")
        for path in paths:
            doc = json.loads(path.read_text())
            if doc["split"] != split or doc["id"] != path.stem:
                raise ValueError(str(path))
            docs.append(doc)
    guard(docs)
    return docs


def pixels(value):
    with Image.open(io.BytesIO(base64.b64decode(value, validate=True))) as image:
        if image.size != (SIZE, SIZE):
            raise ValueError("unexpected crop")
        return numpy.asarray(image.convert("L"))


def examples(doc):
    for sample in doc["samples"]:
        before = list(map(pixels, sample["source"]))
        for row in sample["rows"]:
            if "skip" in row:
                continue
            frames = numpy.stack([before, list(map(pixels, row["after"]))], axis=1)
            meta = dict(
                id=doc["id"],
                wall=sample["wall"],
                pair=sample["pair"],
                name=row["name"],
                target=row["target"],
                split=doc["split"],
            )
            yield meta, frames


def dataset(docs, split):
    rows, images = zip(
        *(ex for d in docs if d["split"] == split for ex in examples(d)), strict=True
    )
    return list(rows), numpy.stack(images).reshape(-1, 2, SIZE, SIZE)


def register(frames):
    """Match the middle strip with a fixed overlap. Prefer zero for a flat patch."""
    frames = frames.astype(numpy.float32)
    offsets = sorted(range(-12, 13), key=abs)
    ref = frames[:, 0, 12:36]
    costs = [numpy.abs(ref - frames[:, 1, 12 - i : 36 - i]).mean((1, 2)) for i in offsets]
    return numpy.take(offsets, numpy.argmin(costs, axis=0)) * (100 / PPM)


def gap(pred):
    return numpy.abs(pred[:, 0] - pred[:, 1])


def counts(truth, predicted, cutoff):
    truth = numpy.asarray(truth, dtype=bool)
    alert = numpy.asarray(predicted) >= cutoff
    tp = int((truth & alert).sum())
    fp = int((~truth & alert).sum())
    fn = int((truth & ~alert).sum())
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=int((~truth & ~alert).sum()),
        precision=tp / max(1, tp + fp),
        recall=tp / max(1, tp + fn),
        f1=2 * tp / max(1, 2 * tp + fp + fn),
    )


def calibrate(truth, predicted):
    return max(range(4, 11), key=lambda t: (counts(truth, predicted, t)["f1"], t))


def network():
    return nn.Sequential(
        nn.Conv2d(3, 8, 5, stride=2, padding=2),
        nn.ReLU(),
        nn.Conv2d(8, 16, 3, stride=2, padding=1),
        nn.ReLU(),
        nn.Conv2d(16, 24, 3, stride=2, padding=1),
        nn.ReLU(),
        nn.AvgPool2d((1, 3)),
        nn.Flatten(),
        nn.Linear(24 * 6 * 2, 32),
        nn.ReLU(),
        nn.Linear(32, 1),
        nn.Flatten(0),
    )


def features(frames):
    if frames.ndim != 4 or frames.shape[1:] != (2, SIZE, SIZE) or frames.dtype != numpy.uint8:
        raise ValueError("expected uint8 [N, 2, 48, 48]")
    x = torch.from_numpy(frames).float() / 255
    return torch.cat([x - 0.5, x[:, 1:] - x[:, :1]], 1)


@torch.inference_mode()
def predict(net, frames):
    net.eval()
    return torch.cat([net(x) for x in features(frames).split(128)]).numpy() * 20


def train(data, dev):
    rows, frames = data
    x = features(frames)
    y = torch.tensor([r["target"] for r in rows]).flatten() / 20
    gold = numpy.asarray([r["target"] for r in dev[0]]).flatten()
    net = network()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.003)
    best = float("inf")
    history = []
    for epoch in range(20):
        net.train()
        for ids in torch.randperm(len(x)).split(64):
            loss = nn.functional.smooth_l1_loss(net(x[ids]), y[ids], beta=0.15)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
        mae = float(numpy.abs(predict(net, dev[1]) - gold).mean())
        if mae < best:
            best, state, selected = mae, copy.deepcopy(net.state_dict()), epoch + 1
        history.append(mae)
    net.load_state_dict(state)
    return net, selected, history


def predictions(net, frames):
    return dict(cnn=predict(net, frames).reshape(-1, 2), template=register(frames).reshape(-1, 2))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit():
    torch.manual_seed(782)
    torch.set_num_threads(2)
    docs = docs_for([TRAIN, DEV])
    data, dev = dataset(docs, TRAIN), dataset(docs, DEV)
    net, epoch, history = train(data, dev)
    truth = gap(numpy.array([r["target"] for r in dev[0]])) >= 10
    thresholds = {k: calibrate(truth, gap(v)) for k, v in predictions(net, dev[1]).items()}
    torch.save(net.state_dict(), WEIGHTS)
    config = dict(
        epoch=epoch,
        dev_mae_cm=history,
        thresholds=thresholds,
        sha256=digest(WEIGHTS),
        parameters=sum(p.numel() for p in net.parameters()),
        train=len(data[0]),
        dev=len(dev[0]),
    )
    (ROOT / "fit.json").write_text(json.dumps(config, indent=2))
    print(config)


if __name__ == "__main__":
    fit()
