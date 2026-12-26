"""One replacement per failed draft with four different allocations of the same weights."""

import copy
import json

import numpy
import torch

from . import drawing, inputs, net, study, verifier
from .predict import draw

WALL, RANDOM, LOW, CAUSE = STRATEGIES = ("wall", "random", "low", "cause")


def damage(p, samples, seed):
    """Disturb a single row in alternating full drafts. The other full drafts are protected."""
    rng = numpy.random.default_rng(seed)
    out = list(samples)
    ids = [i for i, t in enumerate(out) if t["metrics"]["full"]][::2]
    choices = [i for i, (_, _, s) in enumerate(drawing.rows(p)) if s and s["hi"] - s["lo"] >= 1.7]
    for i in ids:
        t = copy.deepcopy(samples[i]["tokens"])
        if not choices:
            raise ValueError(f"No interval supports two slots {p['id']}")
        j = int(rng.choice(choices))
        t[j] = [2, 0, 10, 10, 0, 0, 4, 4, 0, 0, 2, 2]
        out[i] = dict(study.sample(p, t, study.MULTI), injected=j)
        if out[i]["metrics"]["geo"]:
            raise ValueError("damage not detected")
    return out, ids


@torch.inference_mode()
def confidence(p, m, item, i):
    """Geometric mean probability of the visible fields under leave-one-row-out masking."""
    tokens = item["tokens"]
    n = len(tokens)
    batch = net.pack([(p, i)] * n)
    y = torch.tensor(tokens)
    diag = torch.arange(n)
    t = y.repeat(n, 1, 1)
    t[diag, diag] = -2
    logits = m(batch, t)[diag, diag]
    bound = net.limits(batch, False)[0]
    z = logits.masked_fill(torch.arange(21) > bound.unsqueeze(-1), -1.0e6)
    logp = z.log_softmax(-1).gather(-1, y.clamp_min(0).unsqueeze(-1)).squeeze(-1)
    return ((logp * (y >= 0)).sum(1) / (y >= 0).sum(1)).exp().tolist()


def causes(item):
    return sorted({r for error in item["metrics"]["errors"] for r in error["rows"]})


def masks(owners, cause, prob, seed):
    rng = numpy.random.default_rng(seed)
    touched = {owners[j] for j in cause}
    n = len(owners)
    return {
        CAUSE: cause,
        WALL: [j for j, w in enumerate(owners) if w in touched],
        RANDOM: sorted(rng.choice(n, len(cause), replace=False).tolist()),
        LOW: sorted(sorted(range(n), key=lambda j: (prob[j], j))[: len(cause)]),
    }


def axes(a, row):
    return sorted((round(w["x"] + w["w"] / 2, 7), w["w"]) for w in a["windows"] if w["row"] == row)


def locality(owners, cause, old, new):
    a, b = old["walls"], new["walls"]
    other = set(range(len(a))) - {owners[j] for j in cause}
    axis_rows = [j for j in range(len(a), len(owners)) if j not in cause]
    changed = sum(axes(a[owners[j]], j) != axes(b[owners[j]], j) for j in axis_rows)
    return dict(
        otherWalls=len(other),
        changedWalls=sum(a[j] != b[j] for j in other),
        otherAxes=len(axis_rows),
        changedAxes=changed,
    )


def apply_arm(p, model, ctx, arm):
    items, ids, selected, owners, seed = ctx
    final = list(items)
    accepted = [s for s in items if s["metrics"]["full"]]
    edits = []
    masked = [selected[i][arm] for i in ids]
    parents = [items[i]["tokens"] for i in ids]
    tokens = draw(model, [(p, i) for i in ids], seed, parents, masked) if ids else []
    for i, t, mask in zip(ids, tokens, masked, strict=True):
        child = study.sample(p, t, study.MULTI)
        off = [j for j, v in enumerate(t) if j not in mask and v != items[i]["tokens"][j]]
        if off:
            raise ValueError(f"unmasked edits {off}")
        full = child["metrics"]["full"]
        duplicate = full and any(
            not verifier.different(child["walls"], a["walls"]) for a in accepted
        )
        if full and not duplicate:
            accepted.append(child)
            final[i] = child
        loc = locality(owners, selected[i][CAUSE], items[i], child)
        edits.append(dict(index=i, mask=mask, child=child, duplicate=duplicate, **loc))
    return dict(
        edits=edits, portfolio=verifier.portfolio(final), full=len(accepted), frozenChanges=0
    )


def compare(p, model, items, ids, seed):
    owners = [w for w, _, _ in drawing.rows(p)]
    probabilities = [confidence(p, model, t, i) if i in ids else [] for i, t in enumerate(items)]
    causes_list = [causes(t) if i in ids else [] for i, t in enumerate(items)]
    selected = {i: masks(owners, causes_list[i], probabilities[i], seed + 10 + i) for i in ids}
    ctx = (items, ids, selected, owners, seed)
    arms = {arm: apply_arm(p, model, ctx, arm) for arm in STRATEGIES}
    return dict(
        id=p["id"],
        seed=seed,
        ids=ids,
        parents=items,
        causes=causes_list,
        confidence=probabilities,
        arms=arms,
        portfolio=verifier.portfolio(items),
    )


def run():
    torch.set_num_threads(1)
    model = study.load(study.MULTI)
    for i, p in enumerate(json.loads((inputs.FILES / "exam.json").read_text())):
        path = f"{i:03}.json"
        items = json.loads((study.RAW / study.MULTI / path).read_text())["samples"]
        branch = {
            "natural": (items, [j for j, t in enumerate(items) if not t["metrics"]["full"]]),
            "injected": damage(p, items, 862300 + i),
        }
        for name, (pool, ids) in branch.items():
            dest = study.RAW / name
            dest.mkdir(exist_ok=True)
            if not (dest / path).exists():
                result = compare(p, model, pool, ids, 862400 + i)
                inputs.store(dest / path, result)
        print(i, p["id"], flush=True)


if __name__ == "__main__":
    run()
