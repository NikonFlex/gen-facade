"""Exploratory screen with local geometry generation before the four full evaluations."""

import json

import torch

from tools.hybrid.gf88 import policy
from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment
from tools.hybrid.gf817.experiment import ROOT, compare, control


def screen(doc, reasons):
    kept = [a for a in doc["actions"] if str(a["code"]) not in reasons]
    # The mask is built solely from render geometry in trim.mjs. Abort on any
    # contradictory simulator label instead of adapting the mask to the labels.
    if len(kept) + len(reasons) != len(doc["actions"]) or any(
        a["result"]["ok"] and str(a["code"]) in reasons for a in doc["actions"]
    ):
        raise ValueError("Invalid trim mask")
    return dict(doc, actions=kept)


def simulate(models, batch, doc, reasons):
    structure = {k: doc[k] for k in ("nodes", "edges")}
    for label, src in (("prior", control(doc)), ("extended", doc)):
        mask = {k: reasons[k] for a in src["actions"] if (k := str(a["code"])) in reasons}
        scene, answers = play.separate(screen(src, mask))
        graph = experiment.controller(models, train.EDGES, structure, scene[1])
        for job in batch:
            for name, choose in (("graph", graph), ("geometry", policy.geometry)):
                key = label + "_" + name
                job["methods"][key] = play.run(scene, job["target"], choose, answers)


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    jobs = json.loads((ROOT / "jobs.json").read_text())
    masks = json.loads((ROOT / "trim.json").read_text())["data"]
    models = experiment.load()
    before = set(jobs[0]["methods"])
    for row in masks:
        path = ROOT / "test" / (row["id"] + ".json")
        batch = [j for j in jobs if j["id"] == row["id"]]
        simulate(models, batch, json.loads(path.read_text()), row["reasons"])
    names = sorted(set(jobs[0]["methods"]) - before)
    stats = {k: play.summarize([j["methods"][k] for j in jobs]) for k in names}
    effects = {k: compare(jobs, "extended_graph", k) for k in ("old", "graph", *names)}
    for j in jobs:
        j["methods"] = {k: j["methods"][k] for k in names}
    experiment.write(ROOT / "screened.json", dict(stats=stats, effects=effects, jobs=jobs))
    for k, row in stats.items():
        print(k, row["full"], round(row["s"], 3), round(row["a"], 3), row["calls"])


if __name__ == "__main__":
    main()
