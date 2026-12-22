"""One proposal per request, plus a two-proposal diagnostic and an exhaustive reference."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean

import torch

from tools.hybrid.gf816.experiment import write
from tools.hybrid.gf819 import learn

ROOT = Path("outputs/gf819")
NET = ROOT / "finish.pt"
JOBS = ("plaster", "brick", "wood")
SPLITS = ("train", "diag", "test")
COUNTS = dict(train=48, diag=24)
BASE = -1


def unique(docs):
    if len(docs) != len({d["key"] for d in docs}):
        raise ValueError("Repeated contour")


def panel(split):
    docs = []
    for path in sorted((ROOT / split).glob("*.json")):
        d = json.loads(path.read_text())
        if path.stem != d["id"]:
            raise ValueError("Inconsistent house identifier")
        docs.append(d)
    if not docs or len(docs) != COUNTS.get(split, len(docs)):
        raise ValueError("Incomplete panel")
    unique(docs)
    return docs


def menu(doc, allowed):
    acts = [a for a in doc["actions"] if allowed or not a["reduce"]]
    if acts != doc["actions"][: len(acts)]:
        raise ValueError("Unrestricted options must precede reductions")
    return acts


def inputs(acts, job):
    goal = [int(job == j) for j in JOBS]
    return [goal + a["x"] for a in acts]


def utility(doc, job, i):
    row = None if i == BASE else doc["actions"][i]
    r = doc["base"] if row is None else row["result"]
    if i != BASE and not r["ok"]:
        return (-1, -1, -1, -1)
    return (
        r["scores"][job]["s"],
        r["a"],
        -int(bool(row and row["reduce"])),
        -row["edits"] if row else 0,
    )


def choose(doc, job, order):
    idx = max([BASE, *order], key=lambda i: utility(doc, job, i))
    s, a, reduced, _ = utility(doc, job, idx)
    return dict(idx=idx, s=s, a=a, reduce=bool(reduced), attempts=order)


def tasks(docs):
    for doc in docs:
        for allowed in (False, True):
            for job in JOBS:
                yield doc, allowed, job


def training(docs):
    groups = []
    for doc, allowed, job in tasks(docs):
        acts = menu(doc, allowed)
        scores = [utility(doc, job, i) for i in range(len(acts))]
        top = max(scores)
        if top[0] < 0:
            continue
        winners = [i for i, score in enumerate(scores) if score == top]
        groups.append((inputs(acts, job), winners))
    return groups


def digest():
    return hashlib.sha256(NET.read_bytes()).hexdigest()


def fit():
    docs = panel(SPLITS[0])
    groups = training(docs)
    net = learn.fit(groups)
    tmp = NET.with_suffix(".tmp")
    torch.save(net.state_dict(), tmp)
    tmp.replace(NET)
    meta = dict(
        groups=len(groups),
        width=net[0].in_features,
        weights=sum(p.numel() for p in net.parameters()),
        contours=[d["key"] for d in docs],
        digest=digest(),
    )
    write(ROOT / "fit.json", meta)
    print(meta["groups"], meta["weights"], meta["digest"])


def rule_order(acts, job):
    def priority(i):
        a = acts[i]
        # Estimate contact by exposed area. This uses no rendered candidate information.
        match = int(job == a["material"])
        score = 70 * min(1, 2 * a["share"]) + 15 * (a["estimate"] >= 0.25)
        return (match, score, -int(a["reduce"]), -a["edits"], a["estimate"])

    return sorted(range(len(acts)), key=priority, reverse=True)


def simulate(doc, allowed, job, net):
    acts = menu(doc, allowed)
    direct = next(i for i, a in enumerate(acts) if a["material"] == job)
    ranked = learn.predict(net, inputs(acts, job))
    rule = rule_order(acts, job)
    orders = dict(
        base=[],
        direct=[direct],
        net=ranked[:1],
        rule=rule[:1],
        net2=ranked[:2],
        rule2=rule[:2],
        oracle=list(range(len(acts))),
    )
    methods = {k: choose(doc, job, order) for k, order in orders.items()}
    return dict(id=doc["id"], job=job, allowed=allowed, belt=doc["belt"], methods=methods)


def summarize(rows):
    def describe(name):
        values = [r["methods"][name] for r in rows]
        return dict(
            s=mean(v["s"] for v in values),
            a=mean(v["a"] for v in values),
            full=sum(v["s"] == 100 for v in values),
            total=len(rows),
            reduced=sum(v["reduce"] for v in values),
            kept=sum(v["idx"] == BASE for v in values),
        )

    return {method: describe(method) for method in rows[0]["methods"]} if rows else {}


def evaluate(split):
    docs = panel(split)
    meta = json.loads((ROOT / "fit.json").read_text())
    if meta["digest"] != digest() or any(d["key"] in meta["contours"] for d in docs):
        raise ValueError("Checkpoint or training split mismatch")
    if split == SPLITS[-1]:
        unique(docs + panel(SPLITS[1]))
    net = learn.network(meta["width"])
    net.load_state_dict(torch.load(NET, map_location="cpu", weights_only=True))
    net.eval()
    rows = [simulate(*task, net) for task in tasks(docs)]
    stats = summarize(rows)
    belt = [r for r in rows if r["belt"]]
    report = dict(
        cases=rows,
        stats=stats,
        jobs={j: summarize([r for r in rows if r["job"] == j]) for j in JOBS},
        strict=summarize([r for r in belt if not r["allowed"]]),
        allowed=summarize([r for r in belt if r["allowed"]]),
    )
    write(ROOT / f"{split}.json", report)
    for k, v in stats.items():
        print(split, k, v["full"], round(v["s"], 2), round(v["a"], 2), v["reduced"])


if __name__ == "__main__":
    torch.set_num_threads(1)
    p = argparse.ArgumentParser()
    p.add_argument("split", choices=SPLITS)
    part = p.parse_args().split
    if part == SPLITS[0]:
        fit()
    else:
        evaluate(part)
