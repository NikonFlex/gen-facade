"""Два независимых дообучения на том же раннере, декодирование фиксировано."""
import json
import sys
from pathlib import Path

import numpy as np
import torch

from genfacade.schema import Source, Split
from genfacade.train import evaluate, fit
from tools.hybrid.gf40 import transfer


def run(root, model):
    for seed in (1, 2):
        out = root/f"seed{seed}"
        cfg, trainer = transfer.setup(out/"input", model)
        if not trainer.cuda:
            raise RuntimeError("повторяем исходное устройство")
        part = trainer.data.parts[Split.VAL]
        cases = evaluate.cases(part, list(range(len(part.sample))), Source.SYNTHETIC, cfg)
        torch.manual_seed(seed)
        rng = np.random.default_rng(seed)
        for epoch in range(transfer.EPOCHS):
            print(seed, epoch, trainer.epoch(rng), flush=True)
        fit._save(trainer, trainer.data, out/"adapted.pt")
        val = trainer.evaluate(Split.VAL)
        rows = transfer.measure(out/"0", cases, 0, (trainer, cfg))
        (out/"metrics.json").write_text(json.dumps(dict(seed=seed, nll=val, rows=rows)))
        print(seed, val, flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
