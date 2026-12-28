"""Проверка реакции визуальных метрик на контрольных SVG. Только локальные веса."""

import io
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from torch_fidelity import FeatureExtractorInceptionV3


def raster(path):
    command = ["/usr/bin/rsvg-convert", "-w", "480", "-h", "320", "-b", "white", str(path)]
    return np.array(Image.open(io.BytesIO(subprocess.check_output(command))).convert("RGB"))  # noqa: S603 — локальные SVG, без shell


def quality(x, y):
    a = x - x.mean(0)
    b = y - y.mean(0)
    n = len(x)
    term = np.linalg.svd(a @ b.T, compute_uv=False).sum()
    fid = np.square(x.mean(0) - y.mean(0)).sum() + ((a * a).sum() + (b * b).sum() - 2 * term) / (
        n - 1
    )

    def kernel(u, v):
        return (u @ v.T / u.shape[1] + 1) ** 3

    def within(z):
        k = kernel(z, z)
        return (k.sum() - np.trace(k)) / (n * (n - 1))

    return dict(fid=float(max(0, fid)), kid=float(within(x) + within(y) - 2 * kernel(x, y).mean()))


def run(folder, weights):
    net = FeatureExtractorInceptionV3(
        "inception-v3-compat", ["2048"], feature_extractor_weights_path=str(weights)
    ).eval()
    x = np.stack([raster(folder / f"{i}-facade.svg") for i in range(1, 49)])
    damaged = x.copy()
    damaged[:, 80:240, 120:360] = 255
    batches = torch.from_numpy(np.concatenate([x, damaged])).permute(0, 3, 1, 2).split(4)
    with torch.inference_mode():
        vectors = torch.cat([net(chunk)[0] for chunk in batches]).flatten(1).numpy().astype(float)
    ref, bad = np.split(vectors, 2)
    if ref.shape != (48, 2048):
        raise ValueError(ref.shape)
    print(
        json.dumps(
            {
                tag: quality(ref, v)
                for tag, v in [
                    ("same", ref),
                    ("reverse", ref[::-1]),
                    ("occluded", bad),
                    ("repeat", ref[[0] * len(ref)]),
                ]
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
