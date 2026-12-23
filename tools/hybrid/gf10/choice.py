"""Secondary comparison on frozen alternatives, conditional on training-set feasibility."""

import sys

import torch

from tools.hybrid.gf10 import report

ROOT = report.ROOT
SEED = 782


def enabled(summary):
    return summary["useful"] >= 12 and summary["full"].get("new", 0) >= 5


def greedy(rows):
    remaining = list(range(max(map(len, rows))))
    sets = [{h for h, row in enumerate(rows) if len(row) > k and row[k]} for k in remaining]
    order, covered = [], set()
    while remaining:
        i = max(remaining, key=lambda k: (len(sets[k] - covered), len(sets[k]), -k))
        remaining.remove(i)
        order.append(i)
        covered.update(sets[i])
    return order


def play(labels, order):
    calls = 0
    for i in order:
        if i >= len(labels):
            continue
        calls += 1
        if labels[i]:
            return int(calls == 1), 1, calls
        if calls == 4:
            break
    return 0, 0, calls


def features(d, job):
    target = d["base"]["lux"] * (1 + job["goal"] / 100)
    material = [int(job["material"] == m) for m in report.policy.MATERIALS]
    out = []
    for i in d["groups"]["design"]:
        opt = d["options"][i]
        family = [int(opt["index"] == j) for j in range(7)]
        out.append([*opt["x"], *family, int(opt.get("extra", False)), *material, target])
    return out


def labels(d, job):
    return [report.success(d["base"], r, job) for _, r in report.choices(d, job, "design")]


def scorer(size):
    return torch.nn.Sequential(
        torch.nn.Linear(size, 32), torch.nn.SiLU(), torch.nn.Linear(32, 16),
        torch.nn.SiLU(), torch.nn.Linear(16, 1),
    )


def fit(train):
    torch.manual_seed(SEED)
    xs, ys, fixed = [], [], []
    for job in report.JOBS:
        hits = [labels(d, job) for d in train]
        fixed.append(greedy(hits))
        for d, row in zip(train, hits, strict=True):
            xs.extend(features(d, job))
            ys.extend(row)
    x = torch.tensor(xs, dtype=torch.float32)
    y = torch.tensor(ys, dtype=torch.float32)
    center, scale = x.mean(0), x.std(0).clamp(min=1e-6)
    x = (x - center) / scale
    model = scorer(x.size(1))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.01)
    for _ in range(80):
        optimizer.zero_grad()
        loss = torch.nn.functional.binary_cross_entropy_with_logits(model(x).flatten(), y)
        loss.backward()
        optimizer.step()
    return dict(model=model.state_dict(), center=center, scale=scale, fixed=fixed, samples=len(y))


@torch.no_grad()
def ranks(state, docs):
    center = state["center"]
    model = scorer(len(center))
    model.load_state_dict(state["model"])
    plans = []
    for d in docs:
        cases = []
        for j, job in enumerate(report.JOBS):
            x = torch.tensor(features(d, job), dtype=torch.float32).reshape(-1, len(center))
            scores = model((x - center) / state["scale"]).flatten()
            if not torch.isfinite(scores).all():
                raise ValueError("Invalid prediction")
            net = torch.argsort(scores, descending=True, stable=True).tolist()
            fixed = state["fixed"][j]
            cases.append(dict(net=net, fixed=fixed + list(range(len(fixed), len(net)))))
        plans.append(cases)
    return plans


def compare(docs, plans):
    totals = {}
    deltas = []
    for name in ("net", "fixed"):
        table = [[play(labels(d, job), plan[name])
                  for job, plan in zip(report.JOBS, cases, strict=True)]
                 for d, cases in zip(docs, plans, strict=True)]
        values = torch.tensor(table)
        first, full, calls = values.sum((0, 1)).tolist()
        totals[name] = dict(first=first, full=full, calls=calls)
        deltas.append(values)
    delta = (deltas[0] - deltas[1]).numpy()
    return dict(**totals, pairs=report.paired(delta[:, :, 1]), first=report.paired(delta[:, :, 0]))


def main(stage):
    torch.set_num_threads(1)
    meta = report.read(ROOT / "gate.json")["train"]
    if not enabled(meta):
        print("Training gate not met")
        return
    if stage == "fit":
        state = fit(report.load("train"))
        torch.save(state, ROOT / "model.pt")
        print("Training examples", state["samples"])
        return
    if stage != "evaluate":
        raise ValueError(stage)
    state = torch.load(ROOT / "model.pt", weights_only=True, map_location="cpu")
    scores = {}
    for split in ("main", "repeat"):
        docs = report.load(split)
        plans = ranks(state, docs)
        report.store(ROOT / f"{split}-plans.json", plans)
        scores[split] = compare(docs, plans)
    report.store(ROOT / "choice.json", scores)
    print(scores)


if __name__ == "__main__":
    main(sys.argv[1])
