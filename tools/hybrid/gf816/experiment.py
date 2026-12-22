"""Evaluate the effect of more proposals separately from training on those proposals."""

import argparse
import hashlib
import json
from pathlib import Path

import torch

from tools.hybrid.gf88 import network, policy
from tools.hybrid.gf815 import graph, play, train

ROOT = Path("outputs/gf816")
MODEL = ROOT / "rankers.pt"
META = ROOT / "fit.json"
FIRST = 1000
OLD = "old"
FROZEN = "frozen"
EXHAUSTIVE = "exhaustive"
CONTROL = "geometry"
LEGACY_CONTROL = "old_geometry"
HINTS = 6


def prefix(doc):
    n = doc["oldCount"]
    actions = doc["actions"]
    if not 0 < n <= len(actions) or any(
        (i < n) != (a["code"] < FIRST) for i, a in enumerate(actions)
    ):
        raise ValueError("Invalid old menu")
    return dict(doc, actions=actions[:n])


def read(split, count):
    docs = []
    for p in sorted((ROOT / split).glob("*.json")):
        d = json.loads(p.read_text())
        if d["id"] != p.stem or d["split"] != split:
            raise ValueError(str(p))
        prefix(d)
        if len({a["code"] for a in d["actions"]}) != len(d["actions"]):
            raise ValueError("Duplicate action")
        docs.append(d)
    if len(docs) != count:
        raise ValueError(f"{split} incomplete")
    train.unique(docs)
    return docs


def hints(action):
    v = torch.tensor(action["hint"], dtype=torch.float32)
    if v.shape != (HINTS,) or not torch.isfinite(v).all():
        raise ValueError("Invalid decoration features")
    return v


def features(base, action, target, history):
    plain = torch.tensor(network.features(base, action["x"], target, history))
    return torch.cat([plain, hints(action)])


def pack(docs):
    ds = train.pack(docs)
    extra = torch.stack([hints(a) for d in docs for a in d["actions"]])
    return ds._replace(x=torch.cat([ds.x, extra[:, None, :].expand(-1, ds.x.size(1), -1)], 2))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fit():
    if MODEL.exists() or META.exists():
        raise FileExistsError("Use a fresh directory")
    learn = read(network.Split.TRAIN.value, 96)
    dev = read(network.Split.DEV.value, 24)
    train.unique(learn + dev)
    state, info = train.train_models(pack(learn), pack(dev))
    torch.save(state, MODEL)
    write(META, dict(info, digest=digest(MODEL)))


def load():
    meta = json.loads(META.read_text())
    if meta["digest"] != digest(MODEL):
        raise ValueError("Wrong model")
    weights = torch.load(MODEL, map_location="cpu", weights_only=True)
    for mode in (train.EDGES, train.NONE):
        ensemble = []
        for state in weights[mode]:
            net = graph.Ranker(meta["nodes"], meta["queries"])
            net.load_state_dict(state)
            ensemble.append(net.eval())
        weights[mode] = ensemble
    return weights


def controller(models, mode, structure, actions):
    by_code = {a["code"]: a for a in actions}
    matrices = graph.batch([(structure, a["x"]) for a in actions])
    if mode == train.NONE:
        matrices = matrices.without_edges()
    index = {k: i for i, k in enumerate(by_code)}
    blocks = [(net.head, net.pool(matrices)) for net in models[mode]]

    def choose(base, menu, target, history):
        raw = torch.stack([features(base, by_code[k], target, history) for k in menu])
        q = ((raw - models["mean"]) / models["scale"]).clamp(-8, 8)
        ids = [index[k] for k in menu]
        probs = [head(torch.cat((z[ids], q), 1)).sigmoid() for head, z in blocks]
        ok, hit, gain, _ = torch.stack(probs).mean(0).T
        return list(menu)[int((gain + 0.10 * hit + 0.02 * ok).argmax())]

    return choose


def simulate(doc, models, previous):
    old, prior = play.separate(prefix(doc))
    full, answers = play.separate(doc)
    structure = {k: doc[k] for k in ("nodes", "edges")}
    original = play.controller(previous, train.EDGES, structure, old[1])
    policies = {
        CONTROL: policy.geometry,
        FROZEN: play.controller(previous, train.EDGES, structure, full[1]),
        **{
            mode: controller(models, mode, structure, full[1]) for mode in (train.EDGES, train.NONE)
        },
    }
    for target in policy.TARGETS:
        methods = {k: play.run(full, target, choose, answers) for k, choose in policies.items()}
        methods[OLD] = play.run(old, target, original, prior)
        methods[LEGACY_CONTROL] = play.run(old, target, policy.geometry, prior)
        methods[EXHAUSTIVE] = play.ceiling(old, target, prior)
        methods[play.CEILING] = play.ceiling(full, target, answers)
        yield dict(id=doc["id"], target=target, methods=methods)


def write(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2))
    temp.replace(path)


def summarize(jobs):
    stats = {}
    compared = {}
    for mode in jobs[0]["methods"]:
        results = [j["methods"][mode] for j in jobs]
        diff = [j["methods"][train.EDGES]["s"] - r["s"] for j, r in zip(jobs, results, strict=True)]
        stats[mode] = dict(
            **play.summarize(results), extra=sum(r["pick"] >= FIRST for r in results)
        )
        compared[mode] = dict(
            **play.paired(diff), wins=sum(v > 0 for v in diff), losses=sum(v < 0 for v in diff)
        )
    return dict(n=len(jobs), stats=stats, compared=compared)


@torch.inference_mode()
def evaluate():
    docs = read(network.Split.TEST.value, 48)
    train.unique(read(network.Split.TRAIN.value, 96) + read(network.Split.DEV.value, 24) + docs)
    models, previous = load(), play.weights()
    jobs = [j for d in docs for j in simulate(d, models, previous)]
    write(ROOT / "jobs.json", jobs)
    write(ROOT / "results.json", summarize(jobs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--fit", action="store_true")
    torch.set_num_threads(1)
    if parser.parse_args().fit:
        fit()
    else:
        evaluate()
