"""Exploratory one-relation deletion at fixed weights, before engine feedback."""

import json

import torch

from tools.hybrid.gf88 import network, policy
from tools.hybrid.gf815 import graph, play, train


def remove(doc, key):
    if key not in graph.EDGES:
        raise KeyError(key)
    return dict(doc, edges={**doc["edges"], key: []})


def first(models, visible, scene):
    base, actions = scene
    choose = play.controller(models, train.EDGES, visible, actions)
    menu = {a["code"]: a["x"] for a in actions}
    return [choose(base, menu, t, []) for t in policy.TARGETS]


def probe(models, doc):
    scene, _ = play.separate(doc)
    visible = {k: doc[k] for k in ("nodes", "edges")}
    initial = first(models, visible, scene)
    tests = {k: first(models, remove(visible, k), scene) for k in graph.EDGES}
    return dict(id=doc["id"], initial=initial, removed=tests)


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    docs = train.read(network.Split.TEST, 48)
    models = play.weights()
    rows = [probe(models, d) for d in docs]
    summary = {}
    for k in graph.EDGES:
        eligible = sum(bool(d["edges"][k]) for d in docs)
        changes = [
            sum(a != b for a, b in zip(r["initial"], r["removed"][k], strict=True)) for r in rows
        ]
        summary[k] = dict(eligible=eligible, homes=sum(x > 0 for x in changes), jobs=sum(changes))
    (train.ROOT / "probe.json").write_text(json.dumps(dict(summary=summary, rows=rows), indent=2))
    print(summary)


if __name__ == "__main__":
    main()
