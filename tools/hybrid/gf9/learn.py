"""Direct conditional decoder. Its only inputs are the house and requested changes."""

import hashlib
import time
from itertools import product

import torch
from torch import nn
from torch.nn import functional

from tools.hybrid.gf9 import policy

SEED = 782
EPOCHS = 100
WEIGHT = policy.ROOT / "decoder.pt"


def scaling(docs):
    def stats(x):
        t = torch.tensor(x, dtype=torch.float32)
        return t.mean(0), t.std(0, unbiased=False).clamp(min=0.01)

    return stats([d["features"] for d in docs]), stats([n for d in docs for n in d["nodes"]])


def inputs(docs, stats):
    def normalize(x, params):
        mu, sd = params
        return ((torch.tensor(x, dtype=torch.float32) - mu) / sd).clamp(-5, 5)

    x = normalize([d["features"] for d in docs], stats[0])
    nodes = [normalize(d["nodes"], stats[1]) for d in docs]
    mask = nn.utils.rnn.pad_sequence([torch.ones(len(n)) for n in nodes], batch_first=True)
    jobs = [
        [j["goal"] / 10, float(j["locked"]), *[float(j["material"] == m) for m in policy.MATERIALS]]
        for j in policy.requests()
    ]
    return x, nn.utils.rnn.pad_sequence(nodes, batch_first=True), mask, torch.tensor(jobs)


class Decoder(nn.Module):
    """Emit distributions for width, top given width, scope given both, material and palette."""

    def __init__(self, features, node_size):
        super().__init__()
        self.windows = nn.Sequential(nn.Linear(node_size, 16), nn.SiLU(), nn.Linear(16, 12))
        self.house = nn.Sequential(nn.Linear(features + 24, 32), nn.SiLU(), nn.Dropout(0.15))
        self.paint = nn.Sequential(nn.Linear(37, 24), nn.SiLU(), nn.Linear(24, 3 + 6))
        self.openings = nn.Sequential(nn.Linear(34, 32), nn.SiLU(), nn.Linear(32, 4 + 16 + 32))

    def forward(self, x, nodes, mask, jobs):
        z = self.windows(nodes)
        mean = (z * mask[..., None]).sum(1) / mask.sum(1, keepdim=True)
        peak = z.masked_fill(mask[..., None] == 0, -torch.inf).amax(1)
        h = self.house(torch.cat((x, mean, peak), 1)).repeat_interleave(len(jobs), dim=0)
        query = jobs.repeat(len(x), 1)
        window = self.openings(torch.cat((h, query[:, :2]), 1))
        paint = self.paint(torch.cat((h, query), 1))
        return (
            window[:, :4],
            window[:, 4:20].reshape(-1, 4, 4),
            window[:, 20:].reshape(-1, 4, 4, 2),
            paint[:, :3],
            paint[:, 3:],
        )


def teacher(doc, job):
    rows = doc["rows"]
    if [r["action"] for r in rows] != policy.GEOMETRY[1:] + [
        dict(policy.GEOMETRY[0], **p) for p in policy.PAINT
    ]:
        raise ValueError("Unexpected action order")
    g = policy.teach_window(doc["base"], rows[:30], job)
    material = job["material"]
    t = policy.teach_color(rows[30:], material)
    return (
        policy.SIZE.index(g["dw"]), policy.SIZE.index(g["up"]), g["scope"],
        policy.MATERIALS.index(material), policy.TONES.index(t) if t is not None else -100,
    )


def objective(out, labels):
    w, u, s, m, t = labels.T
    i = torch.arange(len(w))
    logits = out[0], out[1][i, w], out[2][i, w, u], out[3], out[4]
    return sum(functional.cross_entropy(x, y) for x, y in zip(logits, labels.T, strict=True))


def fit(docs):
    torch.manual_seed(SEED)
    stats = scaling(docs)
    batch = inputs(docs, stats)
    model = Decoder(batch[0].shape[-1], batch[1].shape[-1])
    y = torch.tensor([teacher(d, j) for d in docs for j in policy.requests()])
    opt = torch.optim.AdamW(model.parameters(), lr=0.008)
    for _ in range(EPOCHS):
        opt.zero_grad()
        loss = objective(model(*batch), y)
        loss.backward()
        opt.step()
    model.eval()
    return model, stats, dict(
        loss=float(loss.detach()), parameters=sum(p.numel() for p in model.parameters()),
        examples=len(y), positive=int((y[:, :2].sum(1) > 0).sum()),
        paint=int((y[:, -1] >= 0).sum()), seed=SEED, epochs=EPOCHS,
    )


def decode(logits, job, require_windows=False):
    w, u, s, m, t = logits
    # Decoding combines only output probabilities. No candidate geometry is evaluated here.
    size = w[:, None, None] + u[:, :, None] + s
    size[0, 0, 1] = -torch.inf
    if require_windows:
        size[0, 0, 0] = -torch.inf
    if job["locked"]:
        size[:, :, 1] = -torch.inf
    surface = m.repeat_interleave(2) + t
    scores = size.flatten()[:, None] + surface.flatten()[None, :]
    order = scores.flatten().argsort(descending=True, stable=True)[:policy.BUDGET]
    actions = []
    for index in order.tolist():
        dims, color = divmod(index, surface.numel())
        pair, scope = divmod(dims, 2)
        dw, up = divmod(pair, len(policy.SIZE))
        material, tone = color // 2, color
        actions.append(dict(dw=policy.SIZE[dw], up=policy.SIZE[up], scope=scope,
                            theme=policy.TONES[tone], material=policy.MATERIALS[material]))
    return actions


@torch.inference_mode()
def infer(model, stats, docs, require_windows=False):
    probs = [x.log_softmax(-1) for x in model(*inputs(docs, stats))]
    return [
        decode([x[i] for x in probs], j, require_windows)
        for i, j in enumerate(policy.requests() * len(docs))
    ]


def train():
    docs = policy.panel("train")
    start = time.perf_counter()
    model, stats, meta = fit(docs)
    meta.update(seconds=time.perf_counter() - start, houses=len(docs))
    with WEIGHT.open("xb") as f:
        torch.save((model.state_dict(), stats), f)
    meta["sha256"] = hashlib.sha256(WEIGHT.read_bytes()).hexdigest()
    policy.save("fit.json", meta)
    print(meta)


def restore():
    if policy.read("fit.json")["sha256"] != hashlib.sha256(WEIGHT.read_bytes()).hexdigest():
        raise ValueError("Unexpected weights")
    weights, stats = torch.load(WEIGHT, weights_only=True, map_location="cpu")
    model = Decoder(len(stats[0][0]), len(stats[1][0]))
    model.load_state_dict(weights)
    return model.eval(), stats


def plans():
    train_docs = policy.panel("train")
    docs = policy.panel("test")
    for get in (lambda d: d["key"], lambda d: d["base"]["hash"]):
        if len(set(map(get, train_docs + docs))) != len(train_docs + docs):
            raise ValueError("Duplicate house")
    model, stats = restore()
    net = infer(model.eval(), stats, docs)
    jobs = {}
    for (d, j), order in zip(product(docs, policy.requests()), net, strict=True):
        simple = policy.rule(d, j)
        methods = dict(rule=simple, net=order, hybrid=policy.alternate(order, simple))
        for actions in methods.values():
            policy.validate(actions, j)
        jobs.setdefault(d["id"], []).append(dict(job=j, methods=methods))
    for target, source in zip(jobs, policy.derange(list(jobs)), strict=True):
        for active, other in zip(jobs[target], jobs[source], strict=True):
            active["donor"] = source
            active["methods"]["shuffled"] = other["methods"]["net"]
    policy.save("order.json", jobs)


if __name__ == "__main__":
    torch.set_num_threads(1)
    train()
    plans()
