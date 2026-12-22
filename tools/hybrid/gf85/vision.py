"""Image-only comparison of four facade elevations with three CLIP text pairs."""

import hashlib
import io
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

from tools.hybrid.gf85.agents import OUT, save

PAIRS = [
    ("a house with a sloping pitched roof", "a flat roofed house"),
    ("a Swedish red wooden house", "a house with grey or white walls"),
    ("a house with wide large windows", "a house with small narrow windows"),
]


def margins(rows):
    if not rows or any(len(row) != 6 or not all(map(math.isfinite, row)) for row in rows):
        raise ValueError("Invalid image similarities")
    return [sum(r[i] - r[i + 1] for r in rows) / len(rows) for i in [0, 2, 4]]


def raster(svg):
    body = svg.replace(
        "<svg ", '<svg width="224" height="224" preserveAspectRatio="xMidYMid meet" ', 1
    )
    data = subprocess.run(
        ["/usr/bin/rsvg-convert", "-b", "white"],
        input=body.encode(),
        capture_output=True,
        check=True,
    ).stdout
    return data


def render(svg):
    return Image.open(io.BytesIO(raster(svg))).convert("RGB")


def export_views(images, keys, dest):
    for key in set(keys):
        if hashlib.sha256(images[key].encode()).hexdigest() != key:
            raise ValueError("SVG hash mismatch")
        (dest / f"{key}.png").write_bytes(raster(images[key]))


def gallery():
    site = OUT / "web"
    dest = site / "views"
    dest.mkdir(exist_ok=True)
    data = json.loads((site / "data.json").read_text())
    ids = [f"h{i:02}" for i in range(1, 31)]
    for hid, source in zip(ids, source_views(*ids), strict=True):
        measured = json.loads((OUT / "vision" / f"{hid}.json").read_text())
        if set(source["images"]) != set(measured["images"]):
            raise ValueError(hid)
        keys = []
        for rec in data["records"]:
            if rec["house"] != hid:
                continue
            choice = rec["runs"]["visual"]
            rows = data["houses"][hid]["groups"][choice["g"]]
            rec["views"] = []
            for idx in [0, choice["third"]]:
                views = measured["projects"][rows[idx]["hash"]]["views"]
                if views != source["projects"][rows[idx]["hash"]]:
                    raise ValueError("View mismatch")
                rec["views"].append(views)
                keys.extend(v["key"] for v in views)
        export_views(source["images"], keys, dest)
    save(site / "data.json", data)


def source_views(*ids):
    node = shutil.which("node")
    if not node or not all(re.fullmatch(r"h(0[1-9]|[12]\d|30)", i) for i in ids):
        raise ValueError(ids)
    cmd = [node, "tools/hybrid/gf85/views.mjs", *ids]
    lines = subprocess.check_output(cmd).splitlines()  # noqa: S603 - fixed path, validated IDs
    return map(json.loads, lines)


def main(ids):
    import torch
    from transformers import CLIPModel, CLIPProcessor

    torch.set_num_threads(1)
    path = Path(os.environ["GF85_MEM"]) / "clip"
    model = CLIPModel.from_pretrained(path, local_files_only=True, weights_only=True).eval()
    proc = CLIPProcessor.from_pretrained(path, local_files_only=True, use_fast=False)
    text = proc(text=[t for pair in PAIRS for t in pair], return_tensors="pt", padding=True)
    directory = OUT / "vision"
    directory.mkdir(exist_ok=True)
    with torch.inference_mode():
        labels = torch.nn.functional.normalize(model.get_text_features(**text))
        for hid in ids:
            if not re.fullmatch(r"h(0[1-9]|[12]\d|30)", hid):
                raise ValueError(hid)
            for _ in range(120):
                if (OUT / "rows" / f"{hid}.json").exists():
                    break
                time.sleep(3)
            dst = directory / f"{hid}.json"
            doc = next(source_views(hid))
            keys = list(doc["images"])
            scores = {}
            for start in range(0, len(keys), 12):
                batch = keys[start : start + 12]
                pixels = proc(images=[render(doc["images"][k]) for k in batch], return_tensors="pt")
                encoded = torch.nn.functional.normalize(model.get_image_features(**pixels))
                scores.update(zip(batch, (encoded @ labels.T).tolist(), strict=True))
            for key, views in doc["projects"].items():
                rows = [scores[v["key"]] for v in views]
                doc["projects"][key] = dict(views=views, margin=margins(rows))
            doc["images"] = scores
            save(dst, doc)
            print(hid, len(keys), flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["--gallery"]:
        gallery()
    else:
        main(sys.argv[1:])
