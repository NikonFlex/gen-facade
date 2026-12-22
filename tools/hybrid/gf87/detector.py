"""Paired facade dataset and a ridge classifier independent of project metadata."""

import hashlib
import json
import shutil
import subprocess
import zipfile

import numpy
from PIL import Image

from tools.hybrid.gf85 import vision
from tools.hybrid.gf85.agents import save
from tools.hybrid.gf86 import critic
from tools.hybrid.gf87.vision import ROOT, metrics

DEST = ROOT / "dataset"
SPLIT = {"471": "train", "481": "validation", "491": "test"}


def index_row(hid, idx, png, missing):
    digest = hashlib.sha256(png).hexdigest()
    (DEST / f"{digest}.png").write_bytes(png)
    return dict(house=hid, split=SPLIT[hid[:3]], index=idx, image=digest, missing=missing)


def check_split(rows):
    seen = {}
    for row in rows:
        for identifier in (row["house"], row["image"]):
            if seen.setdefault(identifier, row["split"]) != row["split"]:
                raise ValueError(f"Data leakage {identifier}")


def collect():
    DEST.mkdir(exist_ok=True)
    cmd = [shutil.which("node"), "tools/hybrid/gf87/pairs.mjs"]
    rows = []
    for line in subprocess.check_output(cmd).splitlines():  # noqa: S603 - fixed generator
        x = json.loads(line)
        rows.append(index_row(x["id"], x["index"], vision.raster(x["svg"]), x["missing"]))
    for t in json.loads((critic.ROOT / "verified.json").read_text()):
        hid, idx = t["house"], t["option"]
        png = (critic.ROOT / "views" / f"{hid}-{idx}.png").read_bytes()
        rows.append(index_row("491-" + hid, idx, png, t["missing"]))
    check_split(rows)
    image = {(r["house"], r["index"]): r["image"] for r in rows}
    if len(image) != 69 or len(rows) != len(image):
        raise ValueError("Incomplete dataset")
    for row in rows:
        row["original"] = image[row["house"], 0]
        if row["missing"] != (row["index"] == 5):
            raise ValueError(row)
    save(DEST / "pairs.json", rows)
    return rows


def features(a, b):
    return numpy.abs(a - b).reshape(8, 28, 8, 28, 3).mean(axis=(1, 3, 4)).reshape(-1)


def load(digest):
    path = DEST / f"{digest}.png"
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError(digest)
    return numpy.asarray(Image.open(path).convert("RGB"), dtype=float) / 255


def fit(x, y):
    center = x.mean(axis=0)
    z = x - center
    w = numpy.linalg.solve(z.T @ z + 0.1 * numpy.eye(z.shape[1]), z.T @ (y - y.mean()))
    mean = x.mean(axis=1)
    candidates = sorted(set([0.0, 1.0, *mean]))
    threshold = max(candidates, key=lambda a: ((mean >= a) == y).sum())
    return dict(weights=w.tolist(), bias=float(y.mean() - center @ w), threshold=float(threshold))


def infer(model, a, b):
    x = features(a, b)
    score = float(x @ model["weights"] + model["bias"])
    return dict(
        score=score,
        learned=score >= 0.5,
        globalDiff=bool(x.mean() >= model["threshold"]),
        white=float(features(numpy.ones_like(b), b) @ model["weights"] + model["bias"]) >= 0.5,
    )


def evaluate(model, rows):
    small = json.loads((critic.ROOT / "critic.json").read_text())
    large = json.loads((ROOT / "large.json").read_text())
    for r in rows:
        r.update(infer(model, load(r["original"]), load(r["image"])))
        if r["split"] != SPLIT["491"]:
            continue
        key = f"{r['house'][4:]}-{r['index']}"
        if [r["original"], r["image"]] != large[key]["images"]:
            raise ValueError(key)
        for label, src in (("small", small), ("large", large)):
            if src[key]["alarm"] != critic.classify(src[key]["scores"]):
                raise ValueError(key)
            r[label] = src[key]["alarm"]
    return rows


def summary(rows):
    result = {}
    for split in SPLIT.values():
        sub = [r for r in rows if r["split"] == split]
        methods = ["learned", "globalDiff", "white"]
        if split == SPLIT["491"]:
            methods += ["small", "large"]
        result[split] = {}
        for label, group in (("changed", [r for r in sub if r["index"]]), ("all", sub)):
            gold = [r["missing"] for r in group]
            result[split][label] = {m: metrics(gold, [r[m] for r in group]) for m in methods}
    return result


def main():
    rows = collect()
    train = [r for r in rows if r["split"] == SPLIT["471"] and r["index"]]
    x = numpy.stack([features(load(r["original"]), load(r["image"])) for r in train])
    model = fit(x, numpy.array([r["missing"] for r in train], dtype=float))
    save(DEST / "model.json", model)
    results = evaluate(json.loads((DEST / "model.json").read_text()), rows)
    save(DEST / "predictions.json", results)
    stats = summary(results)
    save(DEST / "metrics.json", stats)
    print(stats)
    with zipfile.ZipFile(ROOT / "facades.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        names = {r["image"] + ".png" for r in rows}
        for name in sorted(
            names | {"pairs.json", "model.json", "predictions.json", "metrics.json"}
        ):
            z.write(DEST / name, name)


if __name__ == "__main__":
    main()
