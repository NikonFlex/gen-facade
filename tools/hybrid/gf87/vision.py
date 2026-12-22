"""Larger VLM on the same recorded inputs as GF8.6."""

import hashlib
import json
import os
from pathlib import Path

from PIL import Image

from tools.hybrid.gf85.agents import save
from tools.hybrid.gf86 import critic

ROOT = Path("outputs/gf87")


def metrics(labels, predicted):
    pairs = list(zip(labels, predicted, strict=True))
    return dict(
        tp=pairs.count((1, 1)),
        tn=pairs.count((0, 0)),
        fp=pairs.count((0, 1)),
        fn=pairs.count((1, 0)),
    )


def run():
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    path = os.environ["GF87_MEM"]
    processor = AutoProcessor.from_pretrained(path, local_files_only=True)
    processor.image_processor.do_image_splitting = False
    processor.image_processor.size = {"longest_edge": 512}
    model = AutoModelForImageTextToText.from_pretrained(path, local_files_only=True).float().eval()
    old = json.loads((critic.ROOT / "critic.json").read_text())
    dst = ROOT / "large.json"
    records = json.loads(dst.read_text()) if dst.exists() else {}
    for hid, idx in critic.cases():
        key = f"{hid}-{idx}"
        files = [critic.ROOT / "views" / f"{hid}-{i}.png" for i in [0, idx]]
        digest = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
        if old[key]["images"] != digest or old[key]["question"] != critic.QUESTION:
            raise ValueError(key)
        if key in records:
            if records[key]["images"] != digest:
                raise ValueError(key)
            continue
        with torch.inference_mode():
            result = critic.answer(model, processor, [Image.open(f).convert("RGB") for f in files])
        records[key] = dict(images=digest, **result)
        save(dst, records)
        print(key, result, flush=True)


if __name__ == "__main__":
    run()
