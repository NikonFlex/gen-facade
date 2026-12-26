"""One fixed seed per plan. Per-plan records are the source for every statistic."""

import copy
import json
import sys
import time

import numpy
import torch

from . import drawing, inputs, net, predict, verifier

RAW = inputs.ROOT / "raw"
WEIGHTS = inputs.ROOT / "models"
MULTI = "multi"
REST = "rest"


def load(name):
    file = WEIGHTS / f"{name}.pt"
    info = json.loads(file.with_suffix(".json").read_text())
    if inputs.digest(file) != info["sha256"] or len(info["logs"]) != (4 if name == REST else 24):
        raise ValueError(f"unfinished {name}")
    m = net.Network(MULTI if name == REST else name)
    m.load_state_dict(torch.load(file, map_location="cpu", weights_only=True))
    return m.eval()


def sample(p, tokens, method):
    walls = drawing.decode(p, tokens, method)
    return dict(tokens=tokens, walls=walls, metrics=verifier.verify(p, walls))


def series(p, model, seed):
    start = time.monotonic()
    t = predict.draw(model, [(p, i) for i in range(8)], seed)
    latency = time.monotonic() - start
    samples = [sample(p, u, model.method) for u in t]
    return dict(
        id=p["id"],
        seed=seed,
        seconds=latency,
        samples=samples,
        portfolio=verifier.portfolio(samples),
    )


def sensitivity(p, model, raw, field):
    modified = copy.deepcopy(p)
    for w in modified["walls"]:
        for n in w["neighbours"]:
            n[field] += 3
    diff = numpy.array(drawing.features(p)) - numpy.array(drawing.features(modified))
    new = series(modified, model, raw["seed"])
    return dict(
        rows=int((numpy.abs(diff).sum(1) > 0).sum()),
        tokens=[s["tokens"] for s in new["samples"]],
        changed=[
            windows(a) != windows(b) for a, b in zip(raw["samples"], new["samples"], strict=True)
        ],
    )


def windows(s):
    return [w["windows"] for w in s["walls"]]


def pseudo(plans, records):
    return [
        (p, i, rec["samples"][i]["tokens"])
        for p, rec in zip(plans, records, strict=True)
        for i in rec["portfolio"]
    ]


def adapt(plans, records):
    # The only labelling import in the experiment is confined to this training branch.
    from . import learning

    torch.manual_seed(learning.SEED)
    labels = pseudo(plans, records)
    if not labels:
        raise ValueError("No complete pseudo-labels")
    base = learning.examples(json.loads((inputs.FILES / "base.json").read_text()), MULTI)
    mix = numpy.random.default_rng(learning.SEED).permutation(len(base))[: len(labels)].tolist()
    learner = load(MULTI).train()
    stats = dict(mix=mix, pseudo=[[p["id"], n] for p, n, _ in labels])
    learning.train(learner, labels + [base[i] for i in mix], REST, stats)


def run(arm):
    torch.set_num_threads(1)
    panel = {"adapt": "adapt", "before": "resval", REST: "resval"}.get(arm, "exam")
    model = load(arm if arm in (*net.METHODS, REST) else MULTI)
    plans = json.loads((inputs.FILES / f"{panel}.json").read_text())
    folder = RAW / arm
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for i, p in enumerate(plans):
        path = folder / f"{i:03}.json"
        if path.exists():
            records.append(json.loads(path.read_text()))
            continue
        r = series(p, model, 862000 + i)
        if arm == MULTI:
            r["stress"] = {k: sensitivity(p, model, r, k) for k in ("height", "distance")}
        inputs.store(path, r)
        records.append(r)
        print(arm, i, p["id"], flush=True)
    if panel == "adapt":
        adapt(plans, records)


if __name__ == "__main__":
    run(sys.argv[1])
