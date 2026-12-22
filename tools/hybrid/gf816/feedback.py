"""Post-hoc probe, only the two most recent replies can trigger a dimension change."""

import json

import torch

from tools.hybrid.gf88 import network, policy
from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment

DECOR = "декор"
RETRY = "retry"
GARDEN = 5


def details(reply):
    if reply.get("reason") != DECOR:
        return set()
    return {(r["wall"], r["id"], r["kind"], r.get("opening")) for r in reply["flags"]}


def retry(menu, history, has_garden):
    if len(history) < 2 or any(t["ok"] for _, _, t in history):
        return menu
    (_, x, a), (_, y, b) = history[-2:]
    if not details(a).intersection(details(b)):
        return menu
    if x["dw"] and y["dw"]:
        alt = {k: v for k, v in menu.items() if not v["dw"] and (v["up"] or v["down"])}
    elif x["up"] and y["up"]:
        alt = {k: v for k, v in menu.items() if not v["up"] and v["dw"]}
    else:
        return menu
    if alt:
        return alt
    if len(history) == policy.BUDGET - 1 and not has_garden and GARDEN in menu:
        return {GARDEN: menu[GARDEN]}
    return menu


def simulate(models, d):
    scene, answers = play.separate(d)
    structure = {k: d[k] for k in ("nodes", "edges")}
    choose = experiment.controller(models, train.EDGES, structure, scene[1])

    def alternative(base, menu, target, history):
        return choose(base, retry(menu, history, base["garden"]), target, history)

    for target in policy.TARGETS:
        methods = {
            train.EDGES: play.run(scene, target, choose, answers),
            RETRY: play.run(scene, target, alternative, answers),
        }
        yield dict(id=d["id"], target=target, methods=methods)


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    models = experiment.load()
    prior = json.loads((experiment.ROOT / "jobs.json").read_text())
    for split in (network.Split.TEST.value, "diagnosis"):
        jobs = [j for d in experiment.read(split, 48) for j in simulate(models, d)]
        if split == network.Split.TEST.value:
            for j, ref in zip(jobs, prior, strict=True):
                if (j["id"], j["target"], j["methods"][train.EDGES]) != (
                    ref["id"],
                    ref["target"],
                    ref["methods"][train.EDGES],
                ):
                    raise ValueError("Primary run mismatch")
        experiment.write(
            experiment.ROOT / (split + "-feedback.json"),
            dict(jobs=jobs, results=experiment.summarize(jobs)),
        )


if __name__ == "__main__":
    main()
