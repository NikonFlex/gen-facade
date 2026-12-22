"""Exploratory follow-up after the 551 comparison. No extra engine calls."""

import json

import torch

from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment
from tools.hybrid.gf817.experiment import FIRST, ROOT, compare


def available(menu, step):
    return {k: v for k, v in menu.items() if (k >= FIRST) == (step >= 2)} or menu


def replay(models, doc, targets):
    scene, answers = play.separate(doc)
    structure = {k: doc[k] for k in ("nodes", "edges")}
    graph = experiment.controller(models, train.EDGES, structure, scene[1])

    def choose(base, menu, target, history):
        return graph(base, available(menu, len(history)), target, history)

    return [play.run(scene, t, choose, answers) for t in targets]


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    jobs = json.loads((ROOT / "jobs.json").read_text())
    models = experiment.load()
    for path in sorted((ROOT / "test").glob("*.json")):
        doc = json.loads(path.read_text())
        batch = [j for j in jobs if j["id"] == doc["id"]]
        targets = [j["target"] for j in batch]
        if targets != [5, 10, 15]:
            raise ValueError("Missing request")
        for job, result in zip(batch, replay(models, doc, targets), strict=True):
            job["methods"]["split"] = result
    results = [dict(id=j["id"], target=j["target"], run=j["methods"]["split"]) for j in jobs]
    stats = play.summarize([r["run"] for r in results])
    effects = {k: compare(jobs, "split", k) for k in ("graph", "old")}
    experiment.write(ROOT / "split.json", dict(stats=stats, effects=effects, jobs=results))
    print(stats["full"], stats["s"], stats["a"], effects)


if __name__ == "__main__":
    main()
