"""Ослеплённая проверка фасада в ракурсе смотрелки. Никаких имён файлов в запросе."""
import json
import sys
import time
from pathlib import Path

import torch
from PIL import Image

from genfacade.models.step1_reference import DEFAULT_VLM_MODEL, load_vlm_4bit
from tools.hybrid.gf40.transfer import DEV

IMAGES = Path(__file__).with_name("panels")
QUESTION = ("Inspect the wall immediately above the ground-floor front door. "
            "Is there a tall vertical strip of brown timber cladding directly above the door? "
            "The door itself is brown in every picture. Do not count the door itself. ")


def label(raw, flip):
    answer = raw.strip().upper()
    if answer not in ("A", "B"):
        return None
    return answer == ("B" if flip else "A")


def stack(top, bottom):
    image = Image.new("RGB", (top.width, top.height * 2))
    image.paste(top, (0, 0))
    image.paste(bottom, (0, top.height))
    return image


def pairs(ordered, out, model, processor):
    rows = []
    text = ("Two pictures of the same house, one above the other. "
            "Which picture has a brown vertical timber strip aligned with the door "
            "instead of a window? A = top, B = bottom. Reply only A or B.")
    for path in ordered:
        if not path.stem.endswith("-entry"):
            continue
        name = path.stem.split("-")[0]
        with Image.open(path) as a, Image.open(IMAGES/f"{name}-shift.png") as b:
            for flip in (False, True):
                pair = stack(b, a) if flip else stack(a, b)
                row = infer(model, processor, pair, flip, text)
                rows.append(dict(name=name, **row))
        print(name, rows[-2:])
        (out/"pairs.json").write_text(json.dumps(rows))
        if len(rows) == 4 and all(r["answer"] is None for r in rows):
            raise ValueError("нет ответов в парном сравнении")


def infer(model, processor, image, flip, override=None):
    text = QUESTION + ("A = no, B = yes." if flip else "A = yes, B = no.") + " Reply only A or B."
    text = override or text
    content = [dict(type="image", image=image), dict(type="text", text=text)]
    prompt = processor.apply_chat_template([dict(role="user", content=content)],
                                           tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[prompt], images=[image], return_tensors="pt").to("cuda")
    n = inputs["input_ids"].shape[1]
    with torch.inference_mode():
        out = model.generate(**inputs, max_new_tokens=8, do_sample=False)
    raw = processor.decode(out[0][n:], skip_special_tokens=True).strip()
    return dict(flip=flip, raw=raw, answer=label(raw, flip))


def run(out):
    out.mkdir(parents=True)
    if not torch.cuda.is_available():
        raise RuntimeError("нужна CUDA")
    processor, model = load_vlm_4bit(DEFAULT_VLM_MODEL)
    print(model.config.name_or_path, model.config._commit_hash, flush=True)
    ordered = sorted(IMAGES.glob("*.png"), key=lambda f: (f.stem.split("-")[0] not in DEV, f.name))
    if len(ordered) != 28:
        raise ValueError("ожидались 14 пар")
    if "--pairs" in sys.argv:
        return pairs(ordered, out, model, processor)
    rows = []
    start = time.monotonic()
    for path in ordered:
        with Image.open(path) as image:
            for flip in (False, True):
                row = infer(model, processor, image.convert("RGB"), flip)
                rows.append(dict(name=path.stem, elapsed=time.monotonic()-start, **row))
        (out/"vision.json").write_text(json.dumps(rows, ensure_ascii=False))
        print(path.stem, [r["raw"] for r in rows[-2:]], flush=True)
        if len(rows) == 8 and all(r["answer"] is None for r in rows):
            raise ValueError("ни одного ответа на двух проверочных домах, серия остановлена")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
