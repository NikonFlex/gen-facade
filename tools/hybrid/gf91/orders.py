"""A common action table, training-only coverage counts and five frozen selectors."""

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import numpy

from tools.hybrid.gf9 import policy, results

ROOT = Path("outputs/gf91")
JOBS = policy.requests()
SIZES = [(10, 0), (20, 0), (30, 0), (0, 10), (0, 20)]
THEMES = dict(plaster=3, brick=7, wood=17)
N = len(SIZES) * 4
LABELS = {
    "fixed": "Единый порядок",
    "net": "Сеть · набор",
    "top": "Сеть · топ-4",
    "global": "Сеть · без выбора стен",
    "old": "Порядок GF9",
}


def read(name):
    return json.loads((ROOT / name).read_text())


def save(name, value):
    with (ROOT / name).open("x") as file:
        json.dump(value, file, ensure_ascii=False, allow_nan=False)


def panel(split):
    items = read(split + ".json")
    docs = [read(f"{split}/{i['id']}.json") for i in items]
    if split not in ("train", "test") or not 96 <= len(docs) <= (96 if split == "train" else 120):
        raise ValueError("Incomplete panel")
    for item, doc in zip(items, docs, strict=True):
        if (doc["id"], doc["key"]) != (item["id"], item["key"]):
            raise ValueError("Wrong house")
        if ("outcomes" in doc) != (split == "train"):
            raise ValueError("Outcome leakage or missing labels")
        if len(doc["groups"]) != N or not doc["walls"]:
            raise ValueError("Incomplete input")
        for i, g in enumerate(doc["groups"]):
            if (g["dw"], g["up"]) != SIZES[i // 4] or g["scope"] != i % 4:
                raise ValueError("Different catalogue")
            if not 4 * (i // 4) <= g["alias"] <= i:
                raise ValueError("Bad alias")
    return docs


def independent(train, test):
    history = policy.panel("test") + [
        policy.read(f"reserve/{d['id']}.json") for d in policy.read("reserve.json")
    ]
    docs = train + history + test
    for get in (lambda d: d["key"], lambda d: d["base"]["hash"], lambda d: d["id"]):
        if len(set(map(get, docs))) != len(docs):
            raise ValueError("Overlapping samples")


def allowed(job, global_only=False):
    return [i for i in range(N) if not (global_only and i % 4 >= 2)
            and not (job["locked"] and i % 4 == 1)]


def unique(doc, ranking):
    chosen = {}
    for i in ranking:
        chosen[doc["groups"][i]["alias"]] = None
        if len(chosen) == policy.BUDGET:
            return list(chosen)
    raise ValueError("Insufficient unique projects")


def catalogue(job):
    m = job["material"]
    return [dict(dw=w, up=u, scope=s, material=m, theme=THEMES[m])
            for w, u in SIZES for s in range(4)]


def commands(doc, job, ids):
    options = catalogue(job)
    actions = [options[i] for i in ids]
    validate(doc, job, actions)
    return actions


def validate(doc, job, actions):
    options = catalogue(job)
    ids = [options.index(a) for a in actions]
    if len(ids) != policy.BUDGET or not set(ids) <= set(allowed(job)) or unique(doc, ids) != ids:
        raise ValueError("Invalid budget, group, duplicate or lock")


@cache
def old_ids(n):
    plan = policy.read("fixed-order.json")[n]
    if plan["job"] != JOBS[n]:
        raise ValueError("Unexpected job order")
    return [catalogue(plan["job"]).index(a) for a in plan["order"]]


def legacy(doc, job, rank):
    return unique(doc, old_ids(JOBS.index(job)) + [i for i in rank if i % 4 < 2])


@dataclass
class Evidence:
    full: numpy.ndarray
    scores: numpy.ndarray
    rooms: numpy.ndarray
    base: numpy.ndarray


@dataclass
class Selection:
    evidence: Evidence
    rho: float
    global_only: bool


def evidence(docs, job):
    def score(doc, r):
        if not r["ok"]:
            return 0.0, 0
        return results.metrics(doc["base"], r, job)["s"], len(r["outside"])

    values = numpy.array([[score(d, r) for r in d["outcomes"][job["material"]]] for d in docs])
    base = numpy.array([results.metrics(d["base"], d["base"], job)["s"] for d in docs])
    scores = values[:, :, 0]
    return Evidence(scores == 100, scores, values[:, :, 1], base)


def greedy(data, job):
    best = data.base.copy()
    ranked = []
    remaining = allowed(job)
    while remaining:
        def key(i, previous=best):
            new = (previous < 100) & data.full[:, i]
            return (new.sum(), numpy.maximum(previous, data.scores[:, i]).sum(),
                    -data.rooms[new, i].sum(), data.full[:, i].sum(), -i)

        winner = max(remaining, key=key)
        best = numpy.maximum(best, data.scores[:, winner])
        ranked.append(winner)
        remaining.remove(winner)
    return ranked


def sequence(doc, job, probs, strategy):
    full = strategy.evidence.full
    counts = full.sum(axis=0)
    uncovered = numpy.ones(len(full), dtype=bool)
    remaining = [i for i in allowed(job, strategy.global_only) if doc["groups"][i]["alias"] == i]
    chosen = []
    for _ in range(policy.BUDGET):
        fraction = (full[uncovered].sum(axis=0) + 2) / (counts + 2)
        value = probs * (1 - strategy.rho + strategy.rho * fraction)
        i = max(remaining, key=lambda a: (value[a], -a))
        chosen.append(i)
        uncovered &= ~full[:, i]
        remaining.remove(i)
    return chosen


def by_risk(doc, rank):
    def risk(i):
        x = doc["groups"][i]["x"]
        keys = ["projected", "edge", "clear", "lintel", "aspect",
                "gap", "grid", "heads", "glass", "delta"]
        preview = dict(zip(keys, x[7:17], strict=True))
        return -policy.predicted_gain(doc["groups"][i], preview, 0)[0]

    return sorted(rank, key=risk)


def plan(doc, job, probs, strategy):
    data = strategy.evidence
    rank = greedy(data, job)
    ids = {
        "fixed": unique(doc, rank),
        "net": sequence(doc, job, probs, strategy),
        "top": sequence(doc, job, probs, Selection(data, 0, False)),
        "global": sequence(doc, job, probs, Selection(data, strategy.rho, True)),
        "old": legacy(doc, job, rank),
        "risk": unique(doc, by_risk(doc, rank)),
    }
    methods = {m: commands(doc, job, order) for m, order in ids.items()}
    return dict(job=job, methods=methods, probabilities=probs.tolist())
