"""Два контролируемых изменения входа и разметки F14, без изменения исходных весов."""

import hashlib
import json
from pathlib import Path

import torch

from tools.hybrid.fresh import apertures, completion
from tools.hybrid.fresh.completion import PARAMS, fit, read

METHODS = ["permuted", "masked"]
DIR = apertures.ROOT / "width"


def alter(batch, kind):
    x, y, v = batch
    if kind == "masked":
        plan = x.clone()
        plan[:, :, 5][v] = 1.2
        return plan, y, v
    if kind != "permuted":
        raise ValueError("Неизвестный контроль")
    # Сортировка сначала по ряду, внутри него по исходному либо случайному порядку.
    rows = torch.where(v, x[:, :, 0], 8.0)
    noise = torch.rand(rows.shape, generator=torch.Generator().manual_seed(783143))
    dest = torch.argsort(rows, stable=True)
    src = torch.argsort(rows.double() + noise.double(), stable=True)
    ids = torch.empty_like(src).scatter_(1, dest, src)
    other = y.gather(1, ids[:, :, None].expand_as(y))
    return x, torch.where(v[:, :, None], other, y), v


def train(kind, original):
    batch = alter(original, kind)
    changed = (batch[1] != original[1]).any(dim=-1) | (batch[0] != original[0]).any(dim=-1)
    variant = DIR / kind
    variant.mkdir(exist_ok=True, parents=True)
    # Переназначить только каталог записи замороженного скрипта в этом процессе.
    previous = completion.ROOT
    try:
        completion.ROOT = variant
        runs = [fit("set", seed, batch) for seed in PARAMS["seeds"]]
    finally:
        completion.ROOT = previous
    return dict(
        changed=int(changed.sum()),
        runs=runs,
        inputs=[hashlib.sha256(v.numpy().tobytes()).hexdigest() for v in batch],
    )


def main():
    torch.set_num_threads(PARAMS["threads"])
    torch.use_deterministic_algorithms(True)
    info = json.loads((apertures.ROOT / "fit.json").read_text())
    if info["training"] != apertures.sha(Path(completion.__file__)) or info[
        "config"
    ] != apertures.sha(completion.CONFIG):
        raise ValueError("Не совпадает с исходным обучением")
    data = read(apertures.ROOT / "train.npz", info["dataset"]["splits"]["train"]["sha256"])
    results = {kind: train(kind, data) for kind in METHODS}
    manifest = dict(
        base=apertures.sha(apertures.ROOT / "fit.json"),
        code=apertures.sha(Path(__file__)),
        results=results,
    )
    (DIR / "fit.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    main()
