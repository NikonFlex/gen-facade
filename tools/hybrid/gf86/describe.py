"""Follow-up captioning control with the same original and two recoloured facades."""

import os

from PIL import Image

from tools.hybrid.gf85 import agents
from tools.hybrid.gf86 import critic

PROMPT = (
    " Describe the difference in wall materials between the two pictures. "
    "Focus on the horizontal band below the upper floor. Give one short sentence."
)


def main():
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor

    path = os.environ["GF86_MEM"]
    model = AutoModelForImageTextToText.from_pretrained(path, local_files_only=True).float().eval()
    proc = AutoProcessor.from_pretrained(path, local_files_only=True)
    proc.image_processor.do_image_splitting = False
    proc.image_processor.size = {"longest_edge": 512}
    content = [dict(type="image"), dict(type="image"), dict(type="text", text=PROMPT)]
    prompt = proc.apply_chat_template(
        [dict(role="user", content=content)], add_generation_prompt=True
    )
    hid = critic.cases()[0][0]
    answers = {}
    for idx in (0, 1, 5):
        files = [critic.ROOT / "views" / f"{hid}-{k}.png" for k in (0, idx)]
        images = [Image.open(f).convert("RGB") for f in files]
        inputs = proc(text=prompt, images=images, return_tensors="pt")
        with torch.inference_mode():
            output = model.generate(**inputs, do_sample=False, max_new_tokens=36)
        ids = output[0, inputs["input_ids"].shape[1] :]
        answers[f"{hid}-{idx}"] = proc.decode(ids, skip_special_tokens=True)
    agents.save(critic.ROOT / "captions.json", dict(question=PROMPT, answers=answers))
    print(answers)


if __name__ == "__main__":
    main()
