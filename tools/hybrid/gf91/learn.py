"""Fit an action scorer across all joint outcomes. Hold out entire houses for policy selection."""

import hashlib
import sys

import numpy
import torch
from torch import nn
from torch.nn import functional

from tools.hybrid.gf9 import results
from tools.hybrid.gf91 import orders

SEED = 782
EPOCHS = 90
RHOS = (0.35, 0.65, 0.90)
WEIGHT = orders.ROOT / "scorer.pt"
TRAIN_JOBS = orders.JOBS[:-1]
PROJECTED_GAIN = 7  # x in data.mjs, immediately after the number of other rooms


def inputs(docs):
    def features(doc, job, group):
        target = job["goal"]
        material = [float(job["material"] == m) for m in orders.THEMES]
        gap = group["x"][PROJECTED_GAIN] - target
        return [*doc["context"], *group["x"], target, *material, gap]

    return numpy.array([[[features(d, j, g) for g in d["groups"]]
                         for j in TRAIN_JOBS] for d in docs], dtype=numpy.float32)


def targets(docs):
    def outcomes(doc, job):
        values = []
        for i, r in enumerate(doc["outcomes"][job["material"]]):
            alias = doc["groups"][i]["alias"]
            if doc["outcomes"][job["material"]][alias] != r:
                raise ValueError("Inconsistent aliases")
            if r["ok"]:
                results.check_result(doc["base"], r, job)
                m = results.metrics(doc["base"], r, job)
                values.append([m["s"] == 100, True, m["light"] == 100, m["finish"] == 100])
            else:
                values.append([False] * 4)
        return values

    return torch.tensor([[outcomes(d, j) for j in TRAIN_JOBS] for d in docs], dtype=torch.float32)


def folds(n):
    permuted = numpy.random.default_rng(SEED).permutation(n)
    for held in numpy.array_split(permuted, 4):
        yield numpy.setdiff1d(permuted, held), held


def scorer(size):
    return nn.Sequential(
        nn.Linear(size, 48), nn.SiLU(), nn.Dropout(.10),
        nn.Linear(48, 24), nn.SiLU(), nn.Linear(24, 4),
    )


def fit(docs):
    torch.manual_seed(SEED)
    unique = torch.tensor([[i == g["alias"] for i, g in enumerate(d["groups"])] for d in docs])
    mask = unique[:, None, :].expand(-1, len(TRAIN_JOBS), -1)
    raw = torch.from_numpy(inputs(docs))[mask]
    y = targets(docs)[mask]
    center = raw.mean(0)
    scale = raw.std(0, unbiased=False).clamp(min=.01)
    x = ((raw - center) / scale).clamp(-5, 5)
    net = scorer(x.shape[-1])
    opt = torch.optim.AdamW(net.parameters(), lr=.009)
    weights = torch.tensor([1., .35, .3, .25])
    for _ in range(EPOCHS):
        opt.zero_grad()
        loss = functional.binary_cross_entropy_with_logits(net(x), y, weight=weights)
        loss.backward()
        opt.step()
    return dict(model=net.state_dict(), center=center, scale=scale, samples=len(x))


@torch.inference_mode()
def predict(state, docs):
    net = scorer(len(state["center"]))
    net.load_state_dict(state["model"])
    raw = torch.from_numpy(inputs(docs))
    x = ((raw - state["center"]) / state["scale"]).clamp(-5, 5)
    prob = net.eval()(x).sigmoid()[..., 0].numpy()
    # Labels and features were fitted once per distinct input.
    for i, doc in enumerate(docs):
        aliases = [g["alias"] for g in doc["groups"]]
        prob[i] = prob[i][:, aliases]
    if not numpy.isfinite(prob).all():
        raise ValueError("Nonfinite predictions")
    # Same +10% plaster job with a different eligibility mask.
    return numpy.concatenate([prob, prob[:, 3:4]], axis=1)


def outcome(doc, job, ids):
    base = doc["base"]
    best = results.proposal(base, job, None, base)
    for i, a in zip(ids, orders.commands(doc, job, ids), strict=True):
        r = doc["outcomes"][job["material"]][i]
        if r["ok"]:
            results.check_result(base, r, job)
            best = max(best, results.proposal(base, job, a, r), key=results.utility)
        if best["s"] == 100:
            break
    full = best["s"] == 100
    return numpy.array([full, full and not best["outside"], best["s"]])


def score_fold(train, held, table):
    forecasts = predict(fit(train), held)
    for j, job in enumerate(orders.JOBS):
        data = orders.evidence(train, job)
        for doc, p in zip(held, forecasts[:, j], strict=True):
            for rho in table:
                ids = orders.sequence(doc, job, p, orders.Selection(data, rho, False))
                table[rho] += outcome(doc, job, ids)


def choose(docs):
    table = {rho: numpy.zeros(3) for rho in (0., *RHOS)}
    for train, held in folds(len(docs)):
        score_fold([docs[i] for i in train], [docs[i] for i in held], table)
    best = max(RHOS, key=lambda x: (*table[x], -x))
    summary = [dict(rho=k, full=int(v[0]), autonomous=int(v[1]), mean_s=v[2] / (len(docs) * 10))
               for k, v in table.items()]
    return best, summary


def train():
    docs = orders.panel("train")
    rho, cv = choose(docs)
    state = fit(docs)
    with WEIGHT.open("xb") as file:
        torch.save(state, file)
    meta = dict(
        rho=rho, cv=cv, seed=SEED, epochs=EPOCHS, samples=state["samples"],
        parameters=sum(t.numel() for t in state["model"].values()),
        sha256=hashlib.sha256(WEIGHT.read_bytes()).hexdigest(),
    )
    orders.save("fit.json", meta)
    print(meta, flush=True)


def plans():
    docs, test = orders.panel("train"), orders.panel("test")
    orders.independent(docs, test)
    meta = orders.read("fit.json")
    if meta["sha256"] != hashlib.sha256(WEIGHT.read_bytes()).hexdigest():
        raise ValueError("Weights differ")
    state = torch.load(WEIGHT, weights_only=True, map_location="cpu")
    probs = predict(state, test)
    orders_by_id = {d["id"]: [] for d in test}
    controls = []
    for j, job in enumerate(orders.JOBS):
        data = orders.evidence(docs, job)
        strategy = orders.Selection(data, meta["rho"], False)
        ids = orders.greedy(data, job)
        controls.append(dict(job=job, order=ids, train_full=data.full.sum(axis=0).tolist()))
        for doc, p in zip(test, probs[:, j], strict=True):
            orders_by_id[doc["id"]].append(orders.plan(doc, job, p, strategy))
    orders.save("fixed.json", controls)
    orders.save("order.json", orders_by_id)
    print("Frozen", len(test), "houses,", len(orders.JOBS), "requests each")


if __name__ == "__main__":
    torch.set_num_threads(1)
    {"train": train, "plans": plans}[sys.argv[1]]()
