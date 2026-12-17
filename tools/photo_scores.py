"""Растровые оценки для парных троек из photo_dev. Все веса локальные или публичные."""
import gc
import json
import sys
import traceback
from pathlib import Path

from PIL import Image


def aesthetic(features):
    import torch
    from huggingface_hub import hf_hub_download

    path = hf_hub_download("camenduru/improved-aesthetic-predictor",
                           "sac+logos+ava1-l14-linearMSE.pth")
    state = torch.load(path, weights_only=True, map_location="cpu")
    # LAION linearMSE uses dropout between linear layers only during training.
    for index in (0, 2, 4, 6, 7):
        key = f"layers.{index}"
        features = features @ state[key + ".weight"].T + state[key + ".bias"]
    return features.flatten().tolist()


def clip(images, prompts, pick=False):
    import torch
    from transformers import CLIPModel, CLIPProcessor

    name = "yuvalkirstain/PickScore_v1" if pick else "openai/clip-vit-large-patch14"
    processor = CLIPProcessor.from_pretrained(name)
    model = CLIPModel.from_pretrained(name, use_safetensors=True).eval().cuda()
    with torch.inference_mode():
        batch = processor(images=images, text=prompts, padding=True, return_tensors="pt")
        result = model(**batch.to("cuda"))
        cosine = (result.image_embeds * result.text_embeds).sum(-1)
        if pick:
            logits = cosine.view(-1, 3) * model.logit_scale.exp()
            return {"pick_probability": logits.softmax(-1).flatten().tolist()}
        return {"clipscore": (100 * cosine.clamp_min(0)).tolist(),
                "aesthetic": aesthetic(result.image_embeds.cpu())}


def hps(images, prompts):
    import open_clip
    import torch
    from huggingface_hub import hf_hub_download

    path = hf_hub_download("xswu/HPSv2", "HPS_v2_compressed.pt")
    model, _, transform = open_clip.create_model_and_transforms("ViT-H-14", pretrained=None)
    model.load_state_dict(torch.load(path, weights_only=True, map_location="cpu")["state_dict"])
    model.eval().cuda()
    with torch.inference_mode(), torch.autocast("cuda"):
        x = model.encode_image(torch.stack([transform(i) for i in images]).cuda(), normalize=True)
        y = model.encode_text(open_clip.tokenize(prompts).cuda(), normalize=True)
        return {"hpsv2": (x * y).sum(-1).tolist()}


def run(out):
    import torch

    prompts = json.loads((out / "prompts.json").read_text())
    rows = {f"{name}-{method}": {"prompt": text} for name, text in prompts.items()
            for method in ("sdxl", "control", "gpt")}
    images = [Image.open(out / f"{key}.png").convert("RGB") for key in rows]
    texts = [row["prompt"] for row in rows.values()]
    failed = []
    for scorer in (clip, lambda x, y: clip(x, y, True), hps):
        try:
            scores = scorer(images, texts)
            for metric, values in scores.items():
                for row, value in zip(rows.values(), values, strict=True):
                    row[metric] = value
            (out / "scores.json").write_text(json.dumps(rows, indent=2))
        except Exception:
            traceback.print_exc()
            failed.append(scorer.__name__)
        gc.collect()
        torch.cuda.empty_cache()
    if failed:
        raise RuntimeError(f"missing scores: {failed}")


if __name__ == "__main__":
    run(Path(sys.argv[1]))
