"""Малое парное сравнение DEV82. Один запуск на семя."""

import json
import sys
from dataclasses import asdict
from pathlib import Path

import torch
from dev import load, rows

from lume import contracts, data, model
from lume.data.study import calibrate
from lume.pipeline import corpus, learning, training
from lume.pipeline.jobs import TrainingOptions


def cases():
    return [load(k, s) for k, s in rows() if s == "train" and k not in {"st-48320", "st-53372"}]


def main(seed):
    torch.set_num_threads(1)
    out = Path(f"outputs/gf934/fit-{seed}")
    out.mkdir(exist_ok=True)
    real = [x.record(data.Split.TRAIN) for x in cases()]
    generator = calibrate(real)
    fake = [generator.generate(1000 + i).record(data.Split.TRAIN) for i in range(len(real))]
    pools = {}
    for name, records in [("real", real), ("synthetic", fake)]:
        pools[name] = corpus.prepare(records)[0]
        print(name, len(pools[name]))
    log = {}
    for name, arch, stages in [
        ("mix", "maskgit", [("synthetic", 10), ("real", 10)]),
        ("real", "maskgit", [("real", 20)]),
        ("synthetic", "maskgit", [("synthetic", 20)]),
        ("ar", "ar", [("synthetic", 10), ("real", 10)]),
    ]:
        rng = contracts.make_rng(seed)
        net = model.build_model(model.ModelConfig.compact(model.Architecture(arch)), rng)
        log[name] = []
        for source, steps in stages:
            batch = learning.examples(pools[source], rng if arch == "maskgit" else None)
            opts = TrainingOptions(output=out / name, queue=out, seed=seed, steps=steps)
            h = learning.optimize(net, batch, (), opts)
            print(name, source, h.losses[0], h.losses[-1])
            log[name].append(dict(source=source, **asdict(h)))
        digest = model.save_checkpoint(net, out / (name + ".lume"))
        model.load_checkpoint(out / (name + ".lume"), digest)
        log[name][-1]["sha256"] = digest
        (out / "loss.json").write_text(json.dumps(log))
    opts = TrainingOptions(output=out / "rest", queue=out, seed=seed, steps=4, particles=8, k=3)
    report = training.run_portfolio_rest_em(real, out / "mix.lume", opts)
    print("rest", report.losses)


if __name__ == "__main__":
    main(int(sys.argv[1]))
