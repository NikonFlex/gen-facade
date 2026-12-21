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


def infer(model, processor, image, flip):
    text = QUESTION + ("A = no, B = yes." if flip else "A = yes, B = no.") + " Reply only A or B."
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
