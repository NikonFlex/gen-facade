"""Обучение на новой геометрии, с журналом отклонённых обучающих примеров."""

import json
import sys
from dataclasses import asdict

import torch
from adaptive import policies, sizes, train_house
from archive import OUT
from train import cases

from lume import contracts, data, model
from lume.data.study import calibrate
from lume.pipeline import learning
from lume.pipeline.jobs import TrainingOptions


def examples(items, policy, options):
    houses = []
    failures = {}
    for x in items:
        try:
            h = train_house(x, policy, options)
        except (ValueError, data.UncertifiedCase) as e:
            failures[x.plan.plan_id] = str(e)
            continue
        houses.append(h)
    return tuple(houses), failures


def main(seed):
    torch.set_num_threads(1)
    directory = OUT / f"v2-{seed}"
    directory.mkdir(exist_ok=True)
    real = cases()
    extra = calibrate(x.record(data.Split.TRAIN) for x in real).balanced(2000)
    plans, nets = policies(real + list(extra), seed)
    options = sizes(real)
    print(options)
    torch.save([n.state_dict() for n in nets], directory / "axes.pt")
    rng = contracts.make_rng(seed)
    net = model.build_model(model.ModelConfig.compact(model.Architecture.MASKGIT), rng)
    log = dict(sizes=options)
    for name, items in (("balanced", extra), ("real", real)):
        sample, failures = examples(items, plans["mlp"], options)
        print(name, len(sample), failures)
        opts = TrainingOptions(output=directory / name, queue=directory, seed=seed, steps=10)
        history = learning.optimize(net, learning.examples(sample, rng), (), opts)
        digest = model.save_checkpoint(net, directory / f"{name}.lume")
        model.load_checkpoint(directory / f"{name}.lume", digest)
        log[name] = dict(**asdict(history), sha256=digest, accepted=len(sample), failures=failures)
        (directory / "fit.json").write_text(json.dumps(log, ensure_ascii=False))
        print(history.losses[0], history.losses[-1])


if __name__ == "__main__":
    main(int(sys.argv[1]))
