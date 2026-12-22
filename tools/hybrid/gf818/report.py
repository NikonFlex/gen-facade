"""Compare five continuations of the exact same first successful trace."""

import json
import sys

import torch

from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment
from tools.hybrid.gf818 import policy

CEILING = "ceiling"


def choices(d, job):
    start = job["methods"]["stop"]
    if start["s"] < 100 or len(start["trace"]) == 4:
        return []
    tried = {t["code"] for t in start["trace"]}
    return [
        a["code"]
        for a in d["actions"]
        if a["code"] not in tried
        and a["result"]["ok"]
        and a["result"]["garden"]
        and a["result"]["a"] > start["a"]
        and 100 * (a["result"]["lux"] / d["base"]["lux"] - 1) >= job["target"] - 1e-8
    ]


def summarize(jobs, mode):
    start = [j["methods"]["stop"] for j in jobs]
    rows = [j["methods"][mode] for j in jobs]
    delta = [x["a"] - y["a"] for x, y in zip(rows, start, strict=True)]
    for x, y in zip(rows, start, strict=True):
        if mode == CEILING:
            continue
        if x["s"] != y["s"] or x["a"] < y["a"] or len(x["trace"]) > 4:
            raise ValueError("Lower score or over budget")
        if x["trace"][: len(y["trace"])] != y["trace"]:
            raise ValueError("Changed the initial choice")
    return dict(
        **play.summarize(rows),
        better=sum(v > 0 for v in delta),
        paired_a=play.paired(delta),
        extra=sum(
            len(x.get("trace", [])) - len(y["trace"]) for x, y in zip(rows, start, strict=True)
        )
        if mode != CEILING
        else None,
    )


def load_model(docs):
    path = policy.WEIGHT
    meta = json.loads((policy.ROOT / "fit.json").read_text())
    if experiment.digest(path) != meta["digest"] or any(d["key"] in meta["keys"] for d in docs):
        raise ValueError("Wrong weights or overlapping contours")
    net = policy.network()
    net.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"))
    return net.eval()


@torch.inference_mode()
def evaluate(folder):
    torch.set_num_threads(1)
    docs = [json.loads(p.read_text()) for p in sorted((folder / "rows").glob("*.json"))]
    train.unique(docs)
    if len(docs) != 24:
        raise ValueError("Incomplete panel")
    models, net = experiment.load(), load_model(docs)
    jobs = []
    for doc in docs:
        for j in policy.run(doc, models, net):
            jobs.append(dict(j, available=choices(doc, j)))
    if folder != policy.ROOT:
        prior = json.loads((folder / "report.json").read_text())["jobs"]
        for j, old in zip(jobs, prior, strict=True):
            if (j["id"], j["target"], j["methods"]["stop"]) != (
                old["id"],
                old["target"],
                old["methods"]["extended_graph"],
            ):
                raise ValueError("Baseline mismatch")
    stats = {k: summarize(jobs, k) for k in jobs[0]["methods"]}
    return dict(jobs=jobs, stats=stats, available=sum(bool(j["available"]) for j in jobs))


if __name__ == "__main__":
    test = "--test" in sys.argv
    result = evaluate(policy.ROOT if test else policy.PREVIOUS / "confirm")
    experiment.write(policy.ROOT / ("test.json" if test else "diagnosis.json"), result)
    print("available", result["available"])
    for name, row in result["stats"].items():
        print(
            name, row["full"], round(row["s"], 3), round(row["a"], 3), row["better"], row["extra"]
        )
