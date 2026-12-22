"""Recognize additions from aligned before/after elevations, without a request label."""

import json

import numpy
import torch
from PIL import Image, ImageChops
from torch import nn

from tools.hybrid.gf816.experiment import write
from tools.hybrid.gf818.vision import decode
from tools.hybrid.gf821.vision import (
    CAPS,
    DENSITY,
    DEV,
    FLOWERS,
    JOBS,
    NEGATIVE,
    PAD,
    REPAIR,
    ROOT,
    SHUTTERS,
    STANDARD,
    TEST,
    TRAIN,
    _paths,
)

SAME = "same"
CLASSES = (SAME, *JOBS)


def difference(before, after, box):
    if before.size != after.size:
        raise ValueError("Unaligned renderings")
    x = PAD + DENSITY * box["u"]
    origin = before.height - PAD
    top, bottom = (origin - DENSITY * box[key] for key in ("t", "b"))
    width = DENSITY * box["width"]
    radius = width + DENSITY * 0.20
    bounds = tuple(
        round(v) for v in (x - radius, top - DENSITY * 0.70, x + radius, bottom + DENSITY * 0.55)
    )
    diff = ImageChops.difference(before.crop(bounds), after.crop(bounds))
    mask = numpy.asarray(diff).max(axis=2) >= 8
    yy, xx = numpy.nonzero(mask)
    yy, xx = yy + bounds[1], xx + bounds[0]
    areas = {
        CAPS: numpy.sum(yy < top),
        FLOWERS: numpy.sum(yy >= bottom),
        SHUTTERS: numpy.sum((yy >= top) & (yy < bottom) & (abs(xx - x) >= width / 2)),
    }
    label = max(areas, key=areas.get)
    chip = Image.fromarray(mask.astype(numpy.float32)).resize((40, 40), Image.Resampling.BILINEAR)
    return torch.tensor(numpy.asarray(chip)).unsqueeze(0), label if areas[label] >= 40 else SAME


def metrics(rows):
    return dict(
        total=len(rows),
        correct=sum(y == p for y, p, _ in rows),
        wrong=sum(p not in (y, SAME) for y, p, _ in rows),
        missed=sum(p == SAME for _, p, _ in rows),
        false_alarm=sum(n != SAME for _, _, n in rows),
        both=sum(y == p and n == SAME for y, p, n in rows),
    )


def dataset(split, seen):
    features, targets, pairs = [], [], []
    for path in _paths(ROOT, split):
        doc = json.loads(path.read_bytes())
        if path.stem != doc["id"] or not doc["key"] or doc["key"] in seen:
            raise ValueError(f"Bad or repeated contour at {path}")
        seen.add(doc["key"])
        negatives = {s["pair"]: s["image"] for s in doc["samples"] if s["kind"] == NEGATIVE}
        images = {key: decode(png) for key, png in doc["images"].items()}
        for s in doc["samples"]:
            if not (s["pair"] and s["yes"]):
                continue
            if negatives.pop(s["pair"]) != s["removed"]:
                raise ValueError("Mismatched negative")
            original = images[s["image"].rsplit("-", 2)[0] + "-base"]
            row = {key: s[key] for key in ("job", "opening", "kind", "image")}
            row.update(id=doc["id"], rule=[])
            for key, label in ((s["image"], s["job"]), (s["removed"], SAME)):
                chip, rule = difference(original, images[key], s)
                features.append(chip)
                targets.append(CLASSES.index(label))
                row["rule"].append(rule)
            pairs.append(row)
        if negatives:
            raise ValueError("Orphan negatives")
    return torch.stack(features), torch.tensor(targets), pairs


def fit(x, y):
    model = nn.Sequential(
        nn.Conv2d(1, 8, 3, padding=1),
        nn.ReLU(),
        nn.MaxPool2d(2),
        nn.Conv2d(8, 12, 3, padding=1),
        nn.ReLU(),
        nn.AdaptiveAvgPool2d((5, 5)),
        nn.Flatten(),
        nn.Linear(300, len(CLASSES)),
    )
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.005)
    loss = nn.CrossEntropyLoss(
        weight=torch.bincount(y, minlength=len(CLASSES)).float().reciprocal()
    )
    for _ in range(30):
        for idx in torch.randperm(len(x)).split(64):
            optimizer.zero_grad()
            loss(model(x[idx]), y[idx]).backward()
            optimizer.step()
    return model.eval()


def summarize(pairs, method):
    def group(rows):
        return metrics([(r["job"], *r[method]) for r in rows])

    return dict(
        all=group(pairs),
        by_kind={k: group([r for r in pairs if r["kind"] == k]) for k in (STANDARD, REPAIR)},
        by_job={j: group([r for r in pairs if r["job"] == j]) for j in JOBS},
        confusion={
            job: {
                answer: sum(r["job"] == job and r[method][0] == answer for r in pairs)
                for answer in CLASSES
            }
            for job in JOBS
        },
    )


def main():
    torch.set_num_threads(1)
    torch.manual_seed(782)
    seen = set()
    x, y, train = dataset(TRAIN, seen)
    model = fit(x, y)
    torch.save(model.state_dict(), ROOT / "change.pt")
    result = dict(training_pairs=len(train), classes=CLASSES)
    changes = {}
    with torch.inference_mode():
        result["identical"] = CLASSES[model(torch.zeros_like(x[:1])).argmax().item()]
        for split in (DEV, TEST, "extra"):
            x, _, pairs = dataset(split, seen)
            predictions = model(x).argmax(1).reshape(-1, 2).tolist()
            for r, labels in zip(pairs, predictions, strict=True):
                r["net"] = [CLASSES[label] for label in labels]
                if split == TEST:
                    changes.setdefault(r["image"], {})[r["opening"]] = r["net"][0]
            result[split] = dict(
                net=summarize(pairs, "net"), rule=summarize(pairs, "rule"), pairs=pairs
            )
            print(split, result[split]["net"]["all"], result[split]["rule"]["all"])
    write(ROOT / "change.json", result)
    write(ROOT / "changes.json", changes)


if __name__ == "__main__":
    main()
