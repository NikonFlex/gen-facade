"""Replay with a common engine and only the visible action previews at each step."""

import functools
import hashlib
import json
from collections import Counter

import numpy
import torch

from tools.hybrid.gf88 import network, policy, second
from tools.hybrid.gf89 import compare
from tools.hybrid.gf811 import staged
from tools.hybrid.gf815 import graph, train, vision

CONTROLS = ("geometry", "mlp", "staged")
VISION = "visual"
CEILING = "ceiling"


def weights():
    meta = json.loads(train.META.read_text())
    if meta["digest"] != hashlib.sha256(train.WEIGHTS.read_bytes()).hexdigest():
        raise ValueError("Unexpected graph weights")
    data = torch.load(train.WEIGHTS, map_location="cpu", weights_only=True)
    for mode in (train.EDGES, train.NONE):
        models = []
        for state in data[mode]:
            net = graph.Ranker(meta["nodes"], meta["queries"])
            net.load_state_dict(state)
            models.append(net.eval())
        data[mode] = models
    return data


def controller(models, mode, doc, actions):
    data = graph.batch([(doc, a["x"]) for a in actions])
    if mode == train.NONE:
        data = data.without_edges()
    index = {a["code"]: i for i, a in enumerate(actions)}
    heads = [(net.head, net.pool(data)) for net in models[mode]]

    def choose(base, menu, target, history):
        query = torch.tensor([network.features(base, x, target, history) for x in menu.values()])
        query = ((query - models["mean"]) / models["scale"]).clamp(-8, 8)
        ids = [index[c] for c in menu]
        probs = [head(torch.cat([features[ids], query], 1)).sigmoid() for head, features in heads]
        ok, hit, gain, _ = torch.stack(probs).mean(0).T
        return list(menu)[int((gain + 0.10 * hit + 0.02 * ok).argmax())]

    return choose


def run(scene, target, choose, answers, *, vision=None, local_first=False):
    base, actions = scene
    checks = {}

    def engine(code):
        t = answers[code]
        if vision and t["ok"]:
            check = vision(code)
            checks[code] = check
            if check["veto"]:
                return dict(ok=False, reason="визуальная проверка"), []
        return t, []

    if not local_first:
        actions = [dict(a, modes=["linked"]) for a in actions]
    r = staged.decide(base, actions, target, choose, engine)
    for step in r["trace"]:
        if step["code"] in checks:
            step["vision"] = checks[step["code"]]
    return r


def separate(row):
    actions = [{k: v for k, v in a.items() if k != "result"} for a in row["actions"]]
    answers = {a["code"]: a["result"] for a in row["actions"]}
    return (row["base"], actions), answers


def ceiling(scene, target, answers):
    base, actions = scene
    scores = [(policy.value(base, base, target), 0)]
    for a in actions:
        v = policy.value(base, answers[a["code"]], target)
        if v and not v.new:
            scores.append((v, a["code"]))
    best, code = max(scores, key=lambda item: item[0][:2])
    return dict(pick=code, **best._asdict())


def simulate(doc, models, mlp, critic):
    scene, answers = separate(doc)
    graph_input = {k: doc[k] for k in ("nodes", "edges")}
    hybrid = compare.filtered(functools.partial(second.propose, first=mlp))
    agents = dict(geometry=policy.geometry, mlp=mlp, staged=hybrid)
    for mode in (train.EDGES, train.NONE):
        agents[mode] = controller(models, mode, graph_input, scene[1])
    jobs = []
    for target in policy.TARGETS:
        results = {
            k: run(scene, target, v, answers, local_first=k == CONTROLS[-1])
            for k, v in agents.items()
        }
        results[VISION] = run(
            scene, target, agents[train.EDGES], answers, vision=functools.partial(critic, doc["id"])
        )
        results[CEILING] = ceiling(scene, target, answers)
        jobs.append(dict(id=doc["id"], target=target, methods=results))
    return jobs


def paired(values):
    if not values or len(values) % 3:
        raise ValueError("Incomplete home")
    houses = numpy.asarray(values).reshape(-1, 3).mean(1)
    rng = numpy.random.default_rng(782)
    draws = rng.choice(houses, (10000, len(houses))).mean(1)
    low, high = numpy.quantile(draws, [0.025, 0.975])
    return dict(mean=float(houses.mean()), low=float(low), high=float(high))


def summarize(rows):
    steps = [t for r in rows for t in r.get("trace", [])]
    reasons = Counter(t["reason"] for t in steps if t["reason"])
    return dict(
        s=sum(r["s"] for r in rows) / len(rows),
        a=sum(r["a"] for r in rows) / len(rows),
        full=sum(r["s"] == 100 for r in rows),
        outside=sum(bool(r.get("outside")) for r in rows),
        calls=len(steps),
        refused=sum(reasons.values()),
        reasons=reasons,
    )


def report(jobs):
    methods = list(jobs[0]["methods"])
    stats = {m: summarize([j["methods"][m] for j in jobs]) for m in methods}
    comparisons = {}
    for m in methods:
        diffs = [j["methods"][train.EDGES]["s"] - j["methods"][m]["s"] for j in jobs]
        comparisons[m] = dict(
            **paired(diffs), wins=sum(d > 0 for d in diffs), losses=sum(d < 0 for d in diffs)
        )
    visits = [t["vision"] for j in jobs for t in j["methods"][VISION]["trace"] if "vision" in t]
    checked = dict(
        visits=len(visits),
        covered=sum(t["walls"] > 0 for t in visits),
        walls=sum(t["walls"] for t in visits),
        veto=sum(t["veto"] for t in visits),
        skipped=Counter(v["kind"] for t in visits for v in t["skips"]),
    )
    return dict(n=len(jobs), stats=stats, compared=comparisons, visual=checked)


@torch.inference_mode()
def main():
    torch.set_num_threads(1)
    models = weights()
    mlp = network.controller()
    docs = train.read(network.Split.TEST, 48)
    train.unique(train.read(network.Split.TRAIN, 96) + train.read(network.Split.DEV, 24) + docs)
    jobs = []
    with vision.evaluator() as judge:
        for doc in docs:
            jobs.extend(simulate(doc, models, mlp, judge))
            print(doc["id"], flush=True)
    for name, value in [("jobs", jobs), ("results", report(jobs))]:
        p = train.ROOT / f"{name}.json"
        p.with_suffix(".tmp").write_text(
            json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
        )
        p.with_suffix(".tmp").replace(p)


if __name__ == "__main__":
    main()
