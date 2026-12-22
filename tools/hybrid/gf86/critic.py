"""Measure the signal about a lost belt, separate from the repair decision."""

import hashlib
import json
import os
import sys

from PIL import Image

from tools.hybrid.gf85 import agents, vision
from tools.hybrid.gf86.review import ROOT

QUESTION = (
    " First image: original facade. Second image: proposed facade. "
    "Ignore the door and the paint color. Did the horizontal band of cladding "
    "across the lower part of the wall disappear in the second image? "
    "Answer Yes or No first, then briefly explain what you see."
)


def repair(alarm, missing, before, after):
    return alarm and missing and all(b >= a for a, b in zip(before, after, strict=True))


def cases():
    ids = [f"h{i:02}" for i in range(1, 31)]
    return [
        (hid, idx)
        for hid in ids
        if agents.load(f"rows/{hid}.json")["groups"][1][0]["facts"]["hasBelt"]
        for idx in (0, 1, 5)
    ]


def export():
    ids = list(dict.fromkeys(h for h, _ in cases()))
    dest = ROOT / "views"
    dest.mkdir(exist_ok=True)
    for hid, doc in zip(ids, vision.source_views(*ids), strict=True):
        house = agents.load(f"rows/{hid}.json")
        fixed = house["project"]["input"]["fixed"]
        walls = [i for i, xs in enumerate(fixed) if any(o["kind"] == "entry" for o in xs)]
        for idx in (0, 1, 5):
            item = house["groups"][1][idx]
            views = doc["projects"][item["hash"]]
            (key,) = [v["key"] for v in views if v["wall"] in walls]
            svg = doc["images"][key]
            if hashlib.sha256(svg.encode()).hexdigest() != key:
                raise ValueError(hid)
            (dest / f"{hid}-{idx}.png").write_bytes(vision.raster(svg))


def classify(scores):
    yes, no, spaced_yes, spaced_no = scores
    return max(yes, spaced_yes) > max(no, spaced_no)


def answer(model, processor, images):
    content = [dict(type="image"), dict(type="image"), dict(type="text", text=QUESTION)]
    prompt = processor.apply_chat_template(
        [dict(role="user", content=content)], add_generation_prompt=True
    )
    inputs = processor(text=prompt, images=images, return_tensors="pt")
    out = model.generate(
        **inputs,
        do_sample=False,
        max_new_tokens=28,
        return_dict_in_generate=True,
        output_scores=True,
    )
    ids = [
        processor.tokenizer.encode(x, add_special_tokens=False)
        for x in ("Yes", "No", " Yes", " No")
    ]
    if any(len(i) != 1 for i in ids):
        raise ValueError("Unexpected tokenization")
    scores = [float(out.scores[0][0, i[0]]) for i in ids]
    text = processor.decode(
        out.sequences[0, inputs["input_ids"].shape[1] :], skip_special_tokens=True
    )
    return dict(scores=scores, alarm=classify(scores), text=text)


def run():
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    path = os.environ["GF86_MEM"]
    processor = AutoProcessor.from_pretrained(path, local_files_only=True)
    processor.image_processor.do_image_splitting = False
    processor.image_processor.size = {"longest_edge": 512}
    model = AutoModelForImageTextToText.from_pretrained(path, local_files_only=True).float().eval()
    dst = ROOT / "critic.json"
    records = json.loads(dst.read_text()) if dst.exists() else {}
    for hid, idx in cases():
        key = f"{hid}-{idx}"
        files = [ROOT / "views" / f"{hid}-{i}.png" for i in [0, idx]]
        digest = [hashlib.sha256(f.read_bytes()).hexdigest() for f in files]
        if key in records:
            if records[key]["images"] != digest or records[key]["question"] != QUESTION:
                raise ValueError(key)
            continue
        with torch.inference_mode():
            result = answer(model, processor, [Image.open(f).convert("RGB") for f in files])
        records[key] = dict(question=QUESTION, images=digest, **result)
        agents.save(dst, records)
        print(key, result, flush=True)


if __name__ == "__main__":
    export() if "--export" in sys.argv else run()
