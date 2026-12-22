"""A second choice is allowed only after preserving a fully satisfied project."""

import json
from pathlib import Path

import torch
from torch import nn

from tools.hybrid.gf88 import policy
from tools.hybrid.gf815 import play, train
from tools.hybrid.gf816 import experiment
from tools.hybrid.gf817 import trim

ROOT = Path("outputs/gf818")
PREVIOUS = Path("outputs/gf817")
WEIGHT = ROOT / "quality.pt"


def repairs(x):
    return (
        x["edge"] >= 0.52 - 1e-7,
        x["gap"] >= 0.5 - 1e-7,
        x["aspect"] >= -1e-7,
        x["heads"] <= 0.15 + 1e-7,
        x["glass"] == 0,
    )


def potential(base, x):
    return sum(
        base["flags"][i] is False and good
        for i, good in zip((0, 1, 2, 7, 8), repairs(x), strict=True)
    )


def features(base, x, target):
    return [
        potential(base, x),
        *map(int, repairs(x)),
        x["projected"] / 20,
        x["up"] / 30,
        x["dw"] / 50,
        x["down"] / 50,
        x["delta"] / 5,
        x["shift"],
        x["aspect"],
        x["clear"],
        x["lintel"],
        (policy.estimated(x) - target) / 30,
        target / 15,
    ]


def pairs(doc, target):
    base = doc["base"]
    examples = []
    for a in doc["actions"]:
        result = policy.value(base, a["result"], target)
        score = -1 if result is None or result.s < 100 else result.a - base["a"]
        examples.append((score, features(base, a["x"], target)))
    for high, left in examples:
        for low, right in examples:
            if high > low:
                yield left, right, 8.0 if high > 0 else 1.0


def network():
    return nn.Sequential(nn.Linear(17, 24), nn.SiLU(), nn.Linear(24, 1))


def fit():
    docs = []
    for row in json.loads((PREVIOUS / "trim.json").read_text())["data"]:
        doc = json.loads((PREVIOUS / "test" / (row["id"] + ".json")).read_text())
        if row["id"] != doc["id"] or not row["id"].startswith("551-"):
            raise ValueError("Wrong training series")
        docs.append(trim.screen(doc, row["reasons"]))
    train.unique(docs)
    if len(docs) != 48:
        raise ValueError("Missing training homes")
    data = [list(pairs(d, t)) for d in docs for t in policy.TARGETS]
    left, right, weight = zip(*(p for batch in data for p in batch), strict=True)
    torch.manual_seed(782)
    net = network()
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.015)
    loss = nn.MarginRankingLoss(margin=1, reduction="none")
    x, y, w = torch.tensor(left), torch.tensor(right), torch.tensor(weight)
    for _ in range(120):
        optimizer.zero_grad()
        values = loss(net(x).flatten(), net(y).flatten(), torch.ones_like(w))
        ((w * values).sum() / w.sum()).backward()
        optimizer.step()
    torch.save(net.eval().state_dict(), WEIGHT)
    meta = dict(pairs=len(w), positive=int((w > 1).sum()), digest=experiment.digest(WEIGHT))
    experiment.write(ROOT / "fit.json", dict(meta, keys=[d["key"] for d in docs]))
    print(meta)


def improve(scene, start, replies, choose):
    if start["s"] < 100 or start["a"] == 100:
        return start
    base, menu, target = scene
    trace = list(start["trace"])
    tried = {t["code"] for t in trace}
    left = {k: v for k, v in menu.items() if k not in tried}
    edit = {k: v["delta"] + v["shift"] for k, v in menu.items()}
    best = dict(start, trace=trace)
    while left and len(trace) < policy.BUDGET and best["a"] < 100:
        history = [(r["code"], menu[r["code"]], replies[r["code"]]) for r in trace]
        k = choose(left, history)
        if k is None:
            break
        left.pop(k)
        reply = replies[k]
        trace.append(dict(code=k, reason=reply.get("reason", "")))
        value = policy.value(base, reply, target)
        if value is None or value.new or value.s < 100:
            continue
        if (value.a, -edit[k]) > (best["a"], -edit[best["pick"]]):
            best.update(pick=k, a=value.a)
    return best


def policies(base, target, net, graph):
    def rules(menu, _):
        return max(menu, key=lambda k: (potential(base, menu[k]), policy.estimated(menu[k])))

    def learned(menu, _):
        x = torch.tensor([features(base, v, target) for v in menu.values()])
        return list(menu)[net(x).flatten().argmax().item()]

    def focus(choose):
        def select(menu, history):
            shortlist = {k: v for k, v in menu.items() if potential(base, v)}
            return choose(shortlist, history) if shortlist else None

        return select

    def original(menu, history):
        return graph(base, menu, target, history)

    return dict(
        graph=original, rules=rules, learned=learned, focused=focus(learned), simple=focus(rules)
    )


def run(doc, models, net):
    scene, replies = play.separate(trim.screen(doc, doc["reasons"]))
    base, actions = scene
    menu = {a["code"]: a["x"] for a in actions}
    structure = {k: doc[k] for k in ("nodes", "edges")}
    graph = experiment.controller(models, train.EDGES, structure, actions)
    for t in policy.TARGETS:
        start = play.run(scene, t, graph, replies)
        methods = {"stop": start, "ceiling": play.ceiling(scene, t, replies)}
        for name, choose in policies(base, t, net, graph).items():
            result = improve((base, menu, t), start, replies, choose)
            outside = next((a["outside"] for a in actions if a["code"] == result["pick"]), [])
            methods[name] = dict(result, outside=outside)
        yield dict(id=doc["id"], target=t, methods=methods)


if __name__ == "__main__":
    torch.set_num_threads(1)
    fit()
