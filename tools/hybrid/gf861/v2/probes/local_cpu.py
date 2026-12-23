"""Bound the temporary fp32 allocations for the full-vocabulary INT8 projection."""

import gc
import json
import time
from pathlib import Path

import torch
from torch import nn

from tools.hybrid.gf6 import qwen
from tools.hybrid.gf861.v2.local import QwenJsonGenerator

ROOT = Path("outputs/gf861-v2/probe")


class ChunkedHead(nn.Module):
    def __init__(self, layer, rows=4096):
        super().__init__()
        if layer.bias is not None:
            raise ValueError("Expected no output bias")
        self.blocks = nn.ModuleList()
        for weights in layer.weight.detach().split(rows):
            piece = nn.Linear(layer.in_features, weights.shape[0], bias=False, device="meta")
            piece.weight = nn.Parameter(weights, requires_grad=False)
            self.blocks.append(qwen._quantize_linear(piece, qwen._per_channel_qconfig()))

    def forward(self, inputs):
        return torch.cat([block(inputs) for block in self.blocks], dim=-1)


def load():
    torch.set_num_threads(2)
    tokenizer, model = qwen._load_local_components(qwen.DEFAULT_MODEL_ID)
    model.eval()
    model.set_output_embeddings(ChunkedHead(model.get_output_embeddings()))
    print("Head ready", flush=True)
    qwen._quantize_layers_inplace(model.base_model)
    gc.collect()
    return QwenJsonGenerator(tokenizer=tokenizer, model=model, quantize=False)


def main():
    start = time.monotonic()
    generator = load()
    print("Loaded", time.monotonic() - start, flush=True)
    for topic in ["light", "private"]:
        dest = ROOT / f"local-{topic}.json"
        if dest.exists():
            raise FileExistsError(dest)
        answer = generator.generate((ROOT / f"{topic}.txt").read_text())
        dest.write_text(json.dumps(answer, ensure_ascii=False))
        print(topic, answer["tokens"], answer["seconds"], flush=True)


if __name__ == "__main__":
    main()
