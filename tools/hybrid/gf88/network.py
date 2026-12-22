"""Small neural controller trained on simulated histories, with shared action weights."""

import copy
import enum
import hashlib
import json
import random
import time

import torch
from torch import nn

from tools.hybrid.gf88 import policy


class Split(enum.Enum):
    TRAIN = "train"
    DEV = "dev"
    TEST = "test"


KEYS = (
    "projected dw up down delta shift grid heads glass edge clear lintel aspect "
    "gap width height count rooms floors level"
).split()
SEEDS = (7821, 7822, 7823)
DATA = policy.ROOT / "controller.pt"
META = policy.ROOT / "training.json"


def state(base, history, target):
    best = policy.value(base, base, target)
    for _, _, t in history:
        v = policy.value(base, t, target)
        if v and v[:2] > best[:2]:
            best = v
    return best


def features(base, x, target, history):
    best = state(base, history, target)
    past = []
    for _, y, t in history:
        diff = sum(abs(x[k] - y[k]) for k in ("up", "dw", "down"))
        response = (t["lux"] / base["lux"] - 1) * 100 if t["ok"] else 0
        past.append((diff, y, t, response))
    feedback = [0.0] * 10
    if past:
        diff, y, t, response = min(past, key=lambda z: z[0])
        reason = t.get("reason", "")
        feedback = [
            len(past),
            sum(z["ok"] for _, _, z, _ in past),
            t["ok"],
            diff,
            x["up"] - y["up"],
            x["dw"] - y["dw"],
            response,
            "перекрытие" in reason,
            "свет" in reason,
            "геометрия" in reason,
        ]
    return [
        float(v)
        for v in (
            *[x[k] for k in KEYS],
            *policy.risks(x),
            target,
            base["lux"],
            base["a"],
            *[int(r is False) for r in base["flags"]],
            policy.estimated(x) - target,
            best.s,
            best.a,
            best.s >= 100,
            *feedback,
        )
    ]


def targets(base, target, t, best):
    v = policy.value(base, t, target)
    if v is None:
        return [0.0, 0.0, 0.0, 0.0]
    improvement = max(0, v.s - best.s) / max(100 - best.s, 1e-6)
    return [
        1.0,
        float(v.s >= 100),
        improvement,
        min(1.0, max(0.0, (v.a - best.a) / 20)) if v.s >= 100 else 0.0,
    ]


def examples(rows):
    rng = random.Random(782)  # noqa: S311 - fixed simulation
    inputs, labels = [], []
    for row in rows:
        base = row["base"]
        options = {a["code"]: (a["x"], a["result"]) for a in row["actions"]}
        for target in policy.TARGETS:
            orders = [policy.QUEUE] + [rng.sample(list(options), 3) for _ in range(3)]
            for order in orders:
                history = []
                for turn in range(policy.BUDGET):
                    best = state(base, history, target)
                    for code, (x, t) in options.items():
                        if code not in order[:turn]:
                            inputs.append(features(base, x, target, history))
                            labels.append(targets(base, target, t, best))
                    if turn + 1 < policy.BUDGET:
                        code = order[turn]
                        history.append((code, *options[code]))
    return torch.tensor(inputs), torch.tensor(labels)


def model(dim):
    return nn.Sequential(
        nn.Linear(dim, 48), nn.SiLU(), nn.Linear(48, 24), nn.SiLU(), nn.Linear(24, 4)
    )


def fit(seed, x, y, dev, truth):
    torch.manual_seed(seed)
    net = model(x.size(1))
    optimizer = torch.optim.AdamW(net.parameters(), lr=0.004)
    loss = nn.BCEWithLogitsLoss()
    best = float("inf")
    for epoch in range(1, 31):
        for ids in torch.randperm(len(x)).split(512):
            optimizer.zero_grad()
            loss(net(x[ids]), y[ids]).backward()
            optimizer.step()
        with torch.no_grad():
            current = loss(net(dev), truth).item()
            if current < best:
                weights = copy.deepcopy(net.state_dict())
                best = current
                selected = epoch
    return weights, dict(seed=seed, epoch=selected, loss=best)


def train():
    if DATA.exists() or META.exists():
        raise FileExistsError("Use a fresh GF8.8 output directory")
    torch.set_num_threads(1)
    start = time.monotonic()
    rows = policy.load([(441, 48), (451, 48)])
    dev = policy.load([(471, 24)])
    if any(Split(r["split"]) is not Split.TRAIN for r in rows) or any(
        Split(r["split"]) is not Split.DEV for r in dev
    ):
        raise ValueError("Invalid training split")
    if len({r["key"] for r in rows + dev}) != len(rows) + len(dev):
        raise ValueError("Shared outline")
    x, y = examples(rows)
    valid, truth = examples(dev)
    mean = x.mean(dim=0)
    scale = x.std(dim=0).clamp(min=1e-4)
    results = [fit(seed, (x - mean) / scale, y, (valid - mean) / scale, truth) for seed in SEEDS]
    torch.save(dict(mean=mean, scale=scale, models=[r[0] for r in results]), DATA)
    details = dict(
        train=len(rows),
        dev=len(dev),
        features=x.size(1),
        examples=len(x),
        greedy=policy.greedy(rows),
        runs=[r[1] for r in results],
        seconds=time.monotonic() - start,
        digest=hashlib.sha256(DATA.read_bytes()).hexdigest(),
    )
    META.write_text(json.dumps(details, indent=2) + "\n")
    print(details)


def controller():
    if hashlib.sha256(DATA.read_bytes()).hexdigest() != json.loads(META.read_text())["digest"]:
        raise ValueError("Unexpected checkpoint")
    archive = torch.load(DATA, map_location="cpu", weights_only=True)
    mean = archive["mean"]
    models = []
    for weights in archive["models"]:
        net = model(len(mean))
        net.load_state_dict(weights)
        models.append(net.eval())

    @torch.inference_mode()
    def choose(base, menu, target, history, *, member=None):
        x = torch.tensor([features(base, v, target, history) for v in menu.values()])
        x = ((x - mean) / archive["scale"]).clamp(-8, 8)
        members = models if member is None else [models[member]]
        probabilities = torch.stack([net(x).sigmoid() for net in members]).mean(0)
        full = state(base, history, target).s >= 100

        def utility(pair):
            _, (ok, hit, gain, architecture) = pair
            return architecture if full else gain + 0.10 * hit + 0.02 * ok

        return max(zip(menu, probabilities.tolist(), strict=True), key=utility)[0]

    return choose


if __name__ == "__main__":
    train()
