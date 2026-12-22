"""One independent binary classifier per kind of window ornament."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy
import torch

from tools.hybrid.gf816.experiment import digest, write
from tools.hybrid.gf818 import paired, vision

ROOT = Path("outputs/gf821")
COUNT = 48
FLOWERS, CAPS, SHUTTERS = JOBS = ("flowers", "caps", "shutters")
BASE, STANDARD, REPAIR, NEGATIVE = KINDS = ("base", "standard", "repair", "negative")
TRAIN, DEV, TEST = "train", "dev", "test"
DENSITY, PAD = 40, 20
BANDS = {FLOWERS: ("b", -0.55, 0.05), CAPS: ("t", -0.05, 0.70)}
GRID = range(1, 20)


def crop(image, box):
    x = PAD + DENSITY * box["u"]
    origin = image.height - PAD
    job = box["job"]
    if job == SHUTTERS:
        low, high = box["b"], box["t"]
        radius, height = box["width"], 24
    else:
        edge, start, end = BANDS[job]
        low, high = box[edge] + start, box[edge] + end
        radius, height = box["width"] / 2 + 0.20, 20
    r = radius * DENSITY
    bounds = (x - r, origin - DENSITY * high, x + r, origin - DENSITY * low)
    frame = image.crop(tuple(round(v) for v in bounds))
    return numpy.asarray(frame.resize((48, height)), dtype=numpy.float32).transpose(2, 0, 1) / 255


def edges(x, job):
    # Transposition reuses the same directed edge convention on each axis.
    transform = paired.Edges()
    if job == SHUTTERS:
        return transform(x.transpose(2, 3)).transpose(2, 3).contiguous()
    return transform(x)


def _paths(root, split):
    paths = sorted((root / split).glob("*.json"))
    if len(paths) != COUNT:
        raise ValueError(f"Incomplete panel {split}")
    return paths


def _samples(doc):
    images = {}
    for index, box in enumerate(doc["samples"]):
        name, kind, job = box["image"], box["kind"], box["job"]
        if job not in JOBS or kind not in KINDS or type(box["yes"]) is not bool:
            raise ValueError("Invalid sample labels")
        paired_sample = kind == NEGATIVE or (kind != BASE and box["yes"])
        if not isinstance(box["pair"], str) or bool(box["pair"]) != paired_sample:
            raise ValueError("Invalid pair identifier")
        if name not in images:
            images[name] = vision.decode(doc["images"][name])
        ref = dict(id=doc["id"], index=index, job=job, kind=kind, yes=box["yes"])
        yield ref, crop(images[name], box)


def panel(root, split, seen):
    chips = {job: [] for job in JOBS}
    refs = {job: [] for job in JOBS}
    hashes = {}
    for path in _paths(root, split):
        data = path.read_bytes()
        hashes[str(path)] = hashlib.sha256(data).hexdigest()
        doc = json.loads(data)
        if path.stem != doc["id"] or not doc["key"] or doc["key"] in seen:
            raise ValueError(f"Wrong identifier or repeated contour at {path}")
        seen.add(doc["key"])
        for ref, chip in _samples(doc):
            job = ref["job"]
            refs[job].append(ref)
            chips[job].append(chip)
    pairs = {j: (edges(torch.tensor(numpy.stack(chips[j])), j), refs[j]) for j in JOBS}
    return pairs, hashes


def counts(scores, labels, threshold):
    result = dict(tp=0, fp=0, fn=0, tn=0)
    for score, yes in zip(scores, labels, strict=True):
        if score >= threshold:
            result["tp" if yes else "fp"] += 1
        else:
            result["fn" if yes else "tn"] += 1
    return result


def calibrate(scores, labels):
    if len(set(labels)) != 2:
        raise ValueError("Calibration needs both classes")

    def priority(i):
        c = counts(scores, labels, i / 20)
        hits = 2 * c["tp"]
        f1 = hits / (hits + c["fp"] + c["fn"])
        return f1, -abs(i - 10), -i

    return max(GRID, key=priority) / 20


@torch.inference_mode()
def _predict(net, x):
    scores = torch.cat([net(batch).flatten().sigmoid() for batch in x.split(128)])
    if not torch.isfinite(scores).all():
        raise FloatingPointError("Non-finite visual score")
    return scores.tolist()


def _fit(root, job, train_data, dev_data):
    x, refs = train_data
    y = torch.tensor([float(r["yes"]) for r in refs])
    if len(y.unique()) != 2:
        raise ValueError(f"Training needs both classes for {job}")
    net = vision.fit(x, y)
    # Export the trained graph together with its weights to keep GF8.18 as architecture owner.
    path = root / f"{job}.pt"
    temp = path.with_suffix(".tmp")
    torch.jit.trace(net, x[:1]).save(str(temp))
    temp.replace(path)
    dev_x, dev_refs = dev_data
    labels = [r["yes"] for r in dev_refs]
    scores = _predict(torch.jit.load(str(path), map_location="cpu").eval(), dev_x)
    threshold = calibrate(scores, labels)
    stats = dict(
        train=len(refs),
        positive=int(y.sum()),
        fixed=counts(scores, labels, 0.5),
        calibrated=counts(scores, labels, threshold),
    )
    print(job, threshold, stats, flush=True)
    return threshold, stats


def train(root=ROOT):
    seen = set()
    train_data, hashes = panel(root, TRAIN, seen)
    dev_data, dev_hashes = panel(root, DEV, seen)
    hashes.update(dev_hashes)
    thresholds, stats = {}, {}
    for job in JOBS:
        thresholds[job], stats[job] = _fit(root, job, train_data[job], dev_data[job])
    write(root / "fit.json", dict(thresholds=thresholds, dev=stats, contours=sorted(seen)))
    for path in _artifacts(root):
        hashes[str(path)] = digest(path)
    temp = root / "vision.tmp"
    temp.write_text("".join(f"{h}  {name}\n" for name, h in hashes.items()))
    temp.replace(root / "vision.sha256")


def _artifacts(root):
    return [root / "fit.json", *(root / f"{j}.pt" for j in JOBS)]


def _verify(root):
    paths = _paths(root, TRAIN) + _paths(root, DEV) + _artifacts(root)
    expected = "".join(f"{digest(path)}  {path}\n" for path in paths)
    if expected != (root / "vision.sha256").read_text():
        raise ValueError("Training, development or checkpoint digest mismatch")
    return json.loads((root / "fit.json").read_text())


def _summary(rows, thresholds):
    def group(selected):
        table = dict(tp=0, fp=0, fn=0, tn=0)
        for row in selected:
            found = row["score"] >= thresholds[row["job"]]
            key = ("t" if found == row["yes"] else "f") + ("p" if found else "n")
            table[key] += 1
        return table

    jobs = {j: [r for r in rows if r["job"] == j] for j in JOBS}
    return dict(
        jobs={j: group(jobs[j]) for j in JOBS},
        kinds={k: group(r for r in rows if r["kind"] == k) for k in KINDS},
        byJobKind={
            j: {k: group(r for r in jobs[j] if r["kind"] == k) for k in KINDS} for j in JOBS
        },
    )


def evaluate(root=ROOT):
    meta = _verify(root)
    thresholds = meta["thresholds"]
    data, hashes = panel(root, TEST, set(meta["contours"]))
    rows = []
    for job in JOBS:
        net = torch.jit.load(str(root / f"{job}.pt"), map_location="cpu").eval()
        x, refs = data[job]
        scores = _predict(net, x)
        rows.extend(dict(r, score=s) for r, s in zip(refs, scores, strict=True))
    rows.sort(key=lambda r: (r["id"], r["index"]))
    cases = [
        dict(
            id=r["id"], index=r["index"], score=r["score"], found=r["score"] >= thresholds[r["job"]]
        )
        for r in rows
    ]
    tables = dict(
        fixed=_summary(rows, dict.fromkeys(JOBS, 0.5)), calibrated=_summary(rows, thresholds)
    )
    report = dict(cases=cases, thresholds=thresholds, confusion=tables, inputs=hashes)
    write(root / "predictions.json", report)
    print(len(cases), tables["calibrated"]["jobs"])


if __name__ == "__main__":
    torch.set_num_threads(1)
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=(TRAIN, TEST))
    if parser.parse_args().split == TRAIN:
        train()
    else:
        evaluate()
