"""Estimate single-action utility only on the separate development series."""

import sys
from time import perf_counter

from tools.hybrid.gf5 import budget

from .pilot import ACTIONS, OUT, Engine, atomic, read, score

SEEDS = (7821, 7822, 7823)


def training_row(engine, home):
    if home["split"] != "train" or not home["id"].startswith("series441-"):
        raise ValueError("Not a development example")
    base = engine.query(home, [])
    trials = []
    for action in ACTIONS:
        reply = engine.query(home, [action])
        value = score(base["result"], reply["result"]) if reply["ok"] else 0
        trials.append(
            dict(
                action=action,
                gain=max(value, 0),
                ok=reply["ok"],
                reason=reply.get("reason"),
                seconds=reply["seconds"],
            )
        )
    return dict(id=home["id"], base=base, trials=trials)


def collect(spec):
    i, n = map(int, spec.split("/"))
    with Engine() as engine:
        for home in read(OUT / "index.json")["train"][i::n]:
            dest = OUT / "train" / (home["id"] + ".json")
            if not dest.exists():
                row = training_row(engine, home)
                atomic(dest, row)
                print(home["id"], sum(t["ok"] for t in row["trials"]), flush=True)


def features(base):
    r, inp = base["result"], base["project"]["input"]
    common = [
        r["living"] / 500,
        r["light"] / 500,
        r["privateRays"] / 10,
        max(r["rays"].values(), default=0) / 10,
        inp["floors"] / 2,
        len(inp["rooms"]) / 10,
    ]
    return [
        [float(m["id"] == i) for i in ACTIONS]
        + common
        + [
            float(m["risk"]),
            m["margin"] / 100,
            m["affected"] / 3,
        ]
        for m in base["menu"]
    ]


def network(size):
    from torch import nn

    return nn.Sequential(nn.Linear(size, 24), nn.SiLU(), nn.Linear(24, 1))


def train(x, y, seed):
    import torch

    torch.manual_seed(seed)
    model = network(x.shape[-1])
    opt = torch.optim.AdamW(model.parameters(), lr=0.01)
    for _ in range(120):
        loss = torch.nn.functional.mse_loss(model(x).squeeze(-1), y)
        opt.zero_grad()
        loss.backward()
        opt.step()
    return model.state_dict()


def fit():
    import torch

    start = perf_counter()
    torch.set_num_threads(1)
    homes = read(OUT / "index.json")["train"]
    rows = [read(OUT / "train" / (h["id"] + ".json")) for h in homes]
    if [r["id"] for r in rows] != [h["id"] for h in homes]:
        raise ValueError("Training IDs changed")
    scores = [{t["action"]: t["gain"] for t in r["trials"]} for r in rows]
    order = budget.learn_order(scores, True)
    x = torch.tensor([features(r["base"]) for r in rows], dtype=torch.float32)
    y = torch.tensor([[s[i] / 10 for i in ACTIONS] for s in scores], dtype=torch.float32)
    weights = [train(x, y, seed) for seed in SEEDS]
    torch.save(weights, OUT / "network.pt")
    atomic(OUT / "fit.json", dict(greedy=order, seeds=SEEDS, seconds=perf_counter() - start))


def fixed_orders(base):
    import torch

    x = torch.tensor(features(base), dtype=torch.float32)
    model = network(x.shape[-1])
    with torch.inference_mode():
        preds = []
        for weights in torch.load(OUT / "network.pt", weights_only=True):
            model.load_state_dict(weights)
            preds.append(model(x))
        values = torch.stack(preds).mean(dim=0).squeeze(-1).tolist()
    greedy = read(OUT / "fit.json")["greedy"]
    return dict(
        net=sorted(ACTIONS, key=lambda a: -values[a]),
        greedy=sorted(greedy, key=lambda i: base["menu"][i]["risk"]),
    )


if __name__ == "__main__":
    if len(sys.argv) == 1:
        fit()
    else:
        collect(sys.argv[1])
