"""One resident CPU model server. The strict input boundary contains no test id or score."""

import json
import sys
import time

import torch

from tools.hybrid.gf861.v3 import features, intent, policy, values


def utility(y, aim):
    ok, eligible, lux, visible, score = y
    return 0.6 * ok + eligible + 0.8 * score + 0.2 * (aim[0] * lux / 400 - aim[1] * visible / 47)


def predict(model, rows, goal):
    return [dict(y=y, utility=utility(y, goal)) for y in values.predictions(model, rows)]


def elapsed(start):
    return round((time.perf_counter() - start) * 1000, 5)


def proposals(models, req):
    g = req["graph"]
    start = time.perf_counter()
    goal = models["intent"](req["text"]) if "text" in req else req["oracle"]
    times = {"intent": elapsed(start) if "text" in req else 0}
    start = time.perf_counter()
    dsls = models["policy"](g, goal, req["seed"])
    times["policy"] = elapsed(start)
    start = time.perf_counter()
    base = features.geometry(g) + goal
    rows = [(features.observation(g, base, p),) for p in dsls]
    rank = predict(models["rank"], rows, goal)
    times["rank"] = elapsed(start)
    return dict(dsls=dsls, intent=goal, times=times, rank=rank)


def greedy(preds, menu):
    weights = torch.tensor([p["utility"] for p in preds])
    selected = []
    for _ in range(3):
        probs = torch.softmax(weights / 0.15, 0)
        sel = int(probs.argmax())
        preds[sel]["probabilityAtPick"] = float(probs[sel])
        selected.append(sel)
        winner = menu[sel]
        for i, item in enumerate(menu):
            weights[i] -= 0.2 * (item["base"] == winner["base"])
            weights[i] -= 0.12 * (item["axis"] == winner["axis"])
        weights[sel] = -torch.inf
    return selected


def repairs(model, req):
    start = time.perf_counter()
    g, goal = req["graph"], req["intent"]
    base = features.geometry(g) + goal
    parents = {p["slot"]: p for p in req["parents"]}
    menu = req["actions"]
    inputs = [features.revision(g, base, parents[a["base"]], a["changes"]) for a in menu]
    preds = predict(model, inputs, goal)
    chosen = greedy(preds, menu)
    return dict(choices=chosen, predictions=preds, ms=elapsed(start))


def main():
    torch.set_num_threads(1)
    models = dict(
        intent=intent.load_intent(),
        policy=policy.load_policy(),
        rank=values.load("rank"),
        patch=values.load("patch"),
    )
    with torch.inference_mode():
        for line in sys.stdin:
            req = json.loads(line)
            result = repairs(models["patch"], req) if "parents" in req else proposals(models, req)
            print(json.dumps(result, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
