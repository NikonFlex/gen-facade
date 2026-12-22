"""Measure jamb displacement from paired drawings and compare two row statistics."""

import base64
import collections
import hashlib
import io
import json
from pathlib import Path

import numpy
import torch
from PIL import Image

from tools.hybrid.gf812 import critic

ROOT = Path("outputs/gf813")
WEIGHTS = ROOT / "rhythm.pt"
AXES, GAPS = "axes", "gaps"
RULES = (AXES, GAPS)
LIMIT = 10
MENU = "menu"


def metrics(edges):
    if edges.ndim != 2 or edges.shape[1] != 2 or len(edges) < 3 or not numpy.isfinite(edges).all():
        raise ValueError("need a complete row")
    steps = numpy.diff(edges.mean(axis=1))
    gaps = edges[1:, 0] - edges[:-1, 1]
    if steps.min() <= 0 or (edges[:, 1] <= edges[:, 0]).any():
        raise ValueError("invalid width or order")
    return numpy.ptp(steps) / steps.mean(), numpy.ptp(gaps), steps.mean()


def change(base, after):
    a, b, mean = metrics(base)
    x, y, _ = metrics(after)
    return numpy.round([(x - a) * mean, y - b], 6)


def decode(values):
    if not numpy.isfinite(values).all():
        raise ValueError("nonfinite shift")
    return values.reshape(-1, 2) * [1, -1]


def tiles(data, n):
    size = critic.SIZE
    with Image.open(io.BytesIO(base64.b64decode(data, validate=True))) as im:
        if im.size != (2 * n * size, size):
            raise ValueError("wrong number of crops")
        parts = numpy.stack(numpy.hsplit(numpy.asarray(im.convert("L")), 2 * n))
    # Positive displacement points into the glass on either side of the opening.
    parts[1::2] = parts[1::2, :, ::-1]
    return numpy.rot90(parts, axes=(1, 2))


def label(sample, row):
    before = numpy.array(sample["before"], float)
    after = numpy.array(row["after"], float)
    delta = change(before, after)
    check = {v["rule"]: v for v in row["issues"]}
    for index, key in enumerate(["шаг осей", "простенки"]):
        if (delta[index] > 1e-4) != (key in check):
            raise ValueError(f"{key} mismatch with GF8.10")
        if key in check:
            diff = check[key]["after"] - check[key]["before"]
            scale = metrics(before)[2] if index == 0 else 100
            if abs(diff * scale - delta[index]) > 1e-4:
                raise ValueError("wrong units")
    return delta, ((after - before) * [1, -1]).flatten()


def read(splits):
    docs = []
    for split in splits:
        paths = sorted((ROOT / split).glob("*.json"))
        if not paths:
            raise ValueError(f"empty {split}")
        for p in paths:
            d = json.loads(p.read_text())
            if d["id"] != p.stem or d["split"] != split:
                raise ValueError(str(p))
            docs.append(d)
    critic.guard(docs)
    return docs


def cases(doc, stats):
    for sample in doc["samples"]:
        first = tiles(sample["source"], len(sample["ids"]))
        for row in sample["rows"]:
            if "skip" in row:
                stats[row["skip"]] += 1
                continue
            delta, y = label(sample, row)
            after = tiles(row["image"], len(sample["ids"]))
            if (
                numpy.array_equal(first, after)
                and not y.any()
                and doc["split"] in (critic.TRAIN, critic.DEV, critic.HOLD)
            ):
                stats["identical"] += 1
                continue
            info = dict(
                id=doc["id"],
                wall=sample["w"] + 1,
                floor=sample["floor"],
                name=row["name"],
                before=sample["before"],
                after=row["after"],
                truth=delta.tolist(),
                target=y.tolist(),
            )
            yield info, numpy.stack([first, after], axis=1)


def pack(docs, split):
    items = [d for d in docs if d["split"] == split]
    stats = collections.Counter()
    rows, frames = zip(*(case for d in items for case in cases(d, stats)), strict=True)
    used = {r["id"] for r in rows}
    keys = {hashlib.sha256(v.tobytes()).digest() for v in frames}
    info = dict(
        total=len(items),
        used=len(used),
        no_row=[d["id"] for d in items if not d["samples"]],
        skipped=stats,
        examples=len(rows),
        unique=len(keys),
    )
    return list(rows), numpy.concatenate(frames), info, keys


def unique(data):
    rows, frames = data[:2]
    targets = numpy.concatenate([r["target"] for r in rows])
    seen = {}
    for i, frame in enumerate(frames):
        stamp = hashlib.sha256(frame.tobytes()).digest()
        if stamp not in seen:
            seen[stamp] = i
    idx = list(seen.values())
    return [dict(target=float(y)) for y in targets[idx]], frames[idx]


def estimate(base, signed):
    metrics(base)
    proposed = base + decode(signed)
    if (proposed[:, 1] <= proposed[:, 0]).any() or (numpy.diff(proposed.mean(axis=1)) <= 0).any():
        return None
    return change(base, proposed).tolist()


def predict(net, data):
    rows, frames = data[:2]
    same = numpy.all(frames[:, 0] == frames[:, 1], axis=(1, 2))
    predictions = dict(cnn=critic.predict(net, frames), template=critic.register(frames))
    offset = 0
    for row in rows:
        stop = offset + len(row["target"])
        base = numpy.array(row["before"], float)
        for k, raw in predictions.items():
            signed = numpy.where(same[offset:stop], 0, raw[offset:stop])
            row[k] = estimate(base, signed)
            row[k + "_edges"] = signed.tolist()
        offset = stop
    if offset != len(frames):
        raise ValueError("unmatched frames")
    return rows


def calibrate(rows):
    truth = numpy.array([r["truth"] for r in rows]) >= LIMIT
    return {
        k: [critic.calibrate(truth[:, j], [r[k][j] for r in rows]) for j in range(2)]
        for k in critic.METHODS
    }


def fit():
    torch.set_num_threads(2)
    torch.manual_seed(782)
    docs = read([critic.TRAIN, critic.DEV])
    train = pack(docs, critic.TRAIN)
    dev = pack(docs, critic.DEV)
    if (train[2]["total"], dev[2]["total"]) != (96, 24):
        raise ValueError("incomplete learning data")
    examples = unique(train)
    net, epoch, history = critic.train(examples, unique(dev))
    thresholds = calibrate(predict(net, dev))
    torch.save(net.state_dict(), WEIGHTS)
    config = dict(
        sha256=critic.digest(WEIGHTS),
        epoch=epoch,
        thresholds=thresholds,
        train=train[2],
        dev=dev[2],
        edges=len(examples[0]),
        mae_cm=history,
    )
    (ROOT / "fit.json").write_text(json.dumps(config, indent=2, ensure_ascii=False))
    print(config)


if __name__ == "__main__":
    fit()
