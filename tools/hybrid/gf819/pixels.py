"""Compare rendered entry walls independently of finish geometry and colour metadata."""

import base64
import io
import json
from functools import cache
from pathlib import Path

from PIL import Image, ImageChops

GALLERY = Path("outputs/gf819/gallery.json")
THRESHOLD = 8


def _decode(data):
    with Image.open(io.BytesIO(base64.b64decode(data, validate=True)), formats=("PNG",)) as image:
        return image.convert("RGB")


def compare(source, target):
    left, right = _decode(source), _decode(target)
    if left.size != right.size:
        raise ValueError("Разные размеры изображений входной стены")
    red, green, blue = ImageChops.difference(left, right).split()
    maximum = ImageChops.lighter(red, ImageChops.lighter(green, blue))
    pixels = sum(maximum.histogram()[THRESHOLD:])
    return {"pixels": pixels, "fraction": pixels / (left.width * left.height)}


def _totals(rows):
    improved = [row for row in rows if row["gain"] > 0]
    return {
        "changed": sum(row["pixels"] > 0 for row in rows),
        "improved": len(improved),
        "improvedUnchanged": sum(row["pixels"] == 0 for row in improved),
        "minImprovedPercent": min((100 * row["fraction"] for row in improved), default=None),
    }


def _case(case, pair):
    net = case["net"]
    row = {key: case[key] for key in ("id", "job", "allowed")}
    row.update(reduce=net["reduce"], netS=net["s"])
    for name in ("base", "direct"):
        ref = case[name]
        diff = pair(*sorted((ref["image"], net["image"])))
        row[name] = dict(diff, gain=net["s"] - ref["s"])
    return row


def summarize(gallery):
    images = gallery["images"]

    @cache
    def pair(left, right):
        return compare(images[left], images[right])

    rows = [_case(case, pair) for case in gallery["cases"]]
    reduced = [row for row in rows if row["reduce"]]
    totals = {
        "cases": len(rows),
        "pairs": pair.cache_info().currsize,
        "reduced": len(reduced),
        "reducedChanged": sum(row["direct"]["pixels"] > 0 for row in reduced),
        "base": _totals([row["base"] for row in rows]),
        "direct": _totals([row["direct"] for row in rows]),
    }
    return {"threshold": THRESHOLD, "totals": totals, "cases": rows}


def main():
    report = summarize(json.loads(GALLERY.read_text()))
    print(json.dumps(report, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
