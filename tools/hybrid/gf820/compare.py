"""Rank decor options per request, charging the same budget for accepted and refused trials."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean

import torch

from tools.hybrid.gf816.experiment import write
from tools.hybrid.gf819 import learn

ROOT = Path("outputs/gf820")
JOBS = ("flowers", "shutters", "caps")
TRAIN, TEST = "train", "test"
COUNT = 48
BASE = -1
RULE_SCALE = 0.75
WEIGHTS = "decor.pt"


def _valid_score(row):
    return all(type(row[k]) in (int, float) and 0 <= row[k] <= 100 for k in ("s", "a"))


def _check_job(task):
    actions = task["actions"]
    if not _valid_score(task["base"]) or not any(a["scale"] == RULE_SCALE for a in actions):
        raise ValueError("Invalid baseline or missing rule scale")
    for action in actions:
        result = action["result"]
        if type(result["ok"]) is not bool or result["ok"] and not _valid_score(result):
            raise ValueError("Invalid trial outcome")
        if not result["ok"] and not result["reason"]:
            raise ValueError("Missing refusal reason")
        if not math.isfinite(action["scale"]) or action["scale"] <= 0:
            raise ValueError("Invalid scale")
        if not action["x"] or not all(map(math.isfinite, action["x"])):
            raise ValueError("Invalid features")


def _tasks(docs):
    for doc in docs:
        for task in doc["jobs"]:
            yield doc, task


def panel(root, split):
    docs = []
    digest = hashlib.sha256()
    for path in sorted((root / split).glob("*.json")):
        data = path.read_bytes()
        digest.update(hashlib.sha256(data).digest())
        doc = json.loads(data)
        if path.stem != doc["id"] or not doc["key"]:
            raise ValueError("Invalid house identifier or contour")
        if sorted(t["job"] for t in doc["jobs"]) != sorted(JOBS):
            raise ValueError("Missing or repeated jobs")
        for task in doc["jobs"]:
            _check_job(task)
        docs.append(doc)
    if len(docs) != COUNT or len({d["key"] for d in docs}) != COUNT:
        raise ValueError("Missing houses or repeated contours")
    if len({len(a["x"]) for _, t in _tasks(docs) for a in t["actions"]}) != 1:
        raise ValueError("Inconsistent feature widths")
    return docs, digest.hexdigest()


def utility(task, idx):
    if idx == BASE:
        row = task["base"]
        return row["s"], row["a"], True, 0
    candidate = task["actions"][idx]
    row = candidate["result"]
    if not row["ok"]:
        return -1, -1, False, 0
    return row["s"], row["a"], False, -abs(candidate["scale"] - 1)


def choose(task, order):
    idx = max([BASE, *order], key=lambda i: (utility(task, i), -i))
    s, a, *_ = utility(task, idx)
    return dict(idx=idx, s=s, a=a, attempts=order)


def inputs(task):
    return [action["x"] for action in task["actions"]]


def training(docs):
    groups = []
    for _, task in _tasks(docs):
        scores = [utility(task, i) for i in range(len(task["actions"]))]
        best = max(scores)
        if best > utility(task, BASE):
            # Equivalent winners share credit, independent of catalogue order.
            groups.append((inputs(task), [i for i, score in enumerate(scores) if score == best]))
    return groups


def fit(root=ROOT):
    docs, digest = panel(root, TRAIN)
    groups = training(docs)
    if not groups:
        raise ValueError("No improvements in the training data")
    net = learn.fit(groups)
    path = root / WEIGHTS
    temp = path.with_suffix(".tmp")
    torch.save(net.state_dict(), temp)
    temp.replace(path)
    meta = dict(
        groups=len(groups),
        width=net[0].in_features,
        weights=sum(p.numel() for p in net.parameters()),
        contours=[d["key"] for d in docs],
        trainingDigest=digest,
        digest=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    write(root / "fit.json", meta)
    print(meta["groups"], meta["weights"], meta["digest"])


def load_model(root, docs):
    meta = json.loads((root / "fit.json").read_text())
    path = root / WEIGHTS
    prior, digest = panel(root, TRAIN)
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta["digest"]:
        raise ValueError("Checkpoint digest mismatch")
    if meta["trainingDigest"] != digest or meta["contours"] != [d["key"] for d in prior]:
        raise ValueError("Training digest mismatch")
    if any(d["key"] in meta["contours"] for d in docs):
        raise ValueError("Training and test contours overlap")
    net = learn.network(meta["width"])
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return net.eval()


def simulate(task, net):
    ranked = learn.predict(net, inputs(task))
    scales = [a["scale"] for a in task["actions"]]
    all_indices = list(range(len(scales)))
    orders = dict(
        base=[],
        direct=[0],
        rule=[scales.index(RULE_SCALE)],
        net=ranked[:1],
        net2=ranked[:2],
        rule2=sorted(all_indices, key=scales.__getitem__)[:2],
        oracle=all_indices,
    )
    return {method: choose(task, order) for method, order in orders.items()}


def _stats(cases, name):
    rows = [c["methods"][name] for c in cases]
    return dict(
        s=mean(r["s"] for r in rows),
        a=mean(r["a"] for r in rows),
        full=sum(r["s"] == 100 for r in rows),
        total=len(rows),
        kept=sum(r["idx"] == BASE for r in rows),
        improved=sum(r["idx"] != BASE for r in rows),
        calls=sum(len(r["attempts"]) for r in rows),
        refused=sum(
            i in c["rejected"] for c, r in zip(cases, rows, strict=True) for i in r["attempts"]
        ),
    )


def summarize(cases):
    return {name: _stats(cases, name) for name in cases[0]["methods"]}


def evaluate(root=ROOT):
    docs, digest = panel(root, TEST)
    net = load_model(root, docs)
    cases = []
    for doc, task in _tasks(docs):
        rejected = [i for i, a in enumerate(task["actions"]) if not a["result"]["ok"]]
        cases.append(
            dict(id=doc["id"], job=task["job"], methods=simulate(task, net), rejected=rejected)
        )
    report = dict(
        cases=cases,
        testDigest=digest,
        stats=summarize(cases),
        jobs={job: summarize([c for c in cases if c["job"] == job]) for job in JOBS},
    )
    write(root / "test.json", report)
    for name, row in report["stats"].items():
        print(name, row["full"], round(row["s"], 2), round(row["a"], 2), row["refused"])


if __name__ == "__main__":
    torch.set_num_threads(1)
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=(TRAIN, TEST))
    if parser.parse_args().split == TRAIN:
        fit()
    else:
        evaluate()
