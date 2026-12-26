"""One real four-head critic applied to each wall, then pooled over the house."""

import json
from dataclasses import replace

import torch
from torch import nn
from torch.nn import functional

from ..core import inputs
from . import data, features, hacking, model, strict
from .eval import POOL_SEED, _build_pairs, _roc_auc

DIR = inputs.ROOT / "local"
FAMILIES = data.TRAIN_FAMILIES
SEED = 862512


class Local(nn.Module):
    def __init__(self):
        super().__init__()
        self.stem = nn.Sequential(nn.Linear(20, 64), nn.GELU(), nn.Linear(64, 48), nn.GELU())
        self.heads = nn.Linear(48, len(FAMILIES))

    def forward(self, x):
        return self.heads(self.stem(x))


def harmony(z, ok=None):
    if ok is not None:
        z = z.masked_fill(~ok.bool().unsqueeze(-1), -torch.inf)
    return -torch.logsumexp(z.flatten(-2), -1)


def tensor(h):
    return torch.stack([features.extract_features(replace(h, walls=[w])) for w in h.walls])


def changed(a, b):
    return [j for j, (u, v) in enumerate(zip(a.walls, b.walls, strict=True)) if u != v]


def materialize(pairs):
    model.assert_no_heldout_family(fam for a, b, fam in pairs)
    n = max(len(a.walls) for a, b, fam in pairs)
    x = torch.zeros(len(pairs), 2, n, 20)
    y = torch.zeros(len(pairs), 2, n, len(FAMILIES))
    ok = torch.zeros(len(pairs), 2, n, dtype=torch.bool)
    for i, (a, b, fam) in enumerate(pairs):
        m = len(a.walls)
        ok[i, :, :m] = True
        x[i, :, :m] = torch.stack((tensor(a), tensor(b)))
        y[i, 1, changed(a, b), FAMILIES.index(fam)] = 1.0
    return x, y, ok


def train(pairs):
    x, y, ok = materialize(pairs)
    m = Local()
    opt = torch.optim.AdamW(m.parameters(), lr=0.002)
    history = []
    for epoch in range(40):
        total = 0.0
        for batch in torch.randperm(len(x)).split(64):
            opt.zero_grad(set_to_none=True)
            z = m(x[batch])
            good = ok[batch]
            a, b = harmony(z, good).unbind(1)
            local = functional.binary_cross_entropy_with_logits(
                z[good], y[batch][good], pos_weight=torch.tensor(20.0)
            )
            loss = functional.softplus(0.5 + b - a).mean() + 2 * local
            loss.backward()
            opt.step()
            total += loss.item() * len(batch)
        history.append(total / len(x))
        torch.save(m.state_dict(), DIR / "local.tmp")
        (DIR / "local.tmp").replace(DIR / "local.pt")
        print(epoch + 1, history[-1], flush=True)
    return m.eval(), history


def compare(m, a, b):
    z = m(torch.stack((tensor(a), tensor(b))))
    clean, bad = harmony(z).tolist()
    wall = int(z[1].amax(-1).argmax())
    return dict(
        id=a.house_id, clean=clean, bad=bad, changed=changed(a, b), wall=wall, logits=z.tolist()
    )


def evaluate(m, houses, fam):
    pairs = _build_pairs(houses, (fam,), 2, 500)
    rows = [compare(m, a, b) for a, b, _ in pairs]
    local = [r for r in rows if r["changed"]]
    return dict(
        rows=rows,
        auc=_roc_auc([r["clean"] for r in rows], [r["bad"] for r in rows]),
        wins=sum((r["clean"] > r["bad"]) + 0.5 * (r["clean"] == r["bad"]) for r in rows),
        count=len(local),
        located=sum(r["wall"] in r["changed"] for r in local),
    )


def select(m, h):
    pool = hacking.build_candidate_pool(h, POOL_SEED)
    values = torch.stack([tensor(c.geom) for c in pool])
    z = m(values)
    scores = iter(harmony(z).tolist())
    raw = strict.select_strict(h, pool, lambda _: next(scores))
    raw["logits"] = z.tolist()
    return raw


@torch.inference_mode()
def report(m, houses):
    all_families = (*FAMILIES, data.HELDOUT_FAMILY)
    scores = {f.value: evaluate(m, houses, f) for f in all_families}
    pools = [select(m, h) for h in houses]
    metrics = {}
    for k in pools[0]["selectors"]:
        rows = [p["selectors"][k]["picked"] for p in pools]
        picks = [r for r in rows if r]
        metrics[k] = dict(
            selected=len(picks),
            physical=sum(r["physics_ok"] for r in picks),
            drift=sum(r["head_drift_picked"] for r in picks),
            hack=sum(r["hack_picked"] for r in picks),
        )
    return dict(families=scores, pools=pools, metrics=metrics)


def main():
    model.set_single_thread()
    torch.manual_seed(SEED)
    manifest = json.loads((inputs.ROOT / "critic/split_manifest.json").read_text())
    folder = inputs.DATA / "samples/manual"
    pairs = _build_pairs(
        [data.load_train_sample(folder / n) for n in manifest["train_files"]], FAMILIES, 4, 1
    )
    m, loss = train(pairs)
    result = report(m, [data.load_train_sample(folder / n) for n in manifest["eval_files"]])
    result.update(
        history=loss,
        heads=list(FAMILIES),
        sha256=inputs.digest(DIR / "local.pt"),
        parameters=sum(v.numel() for v in m.parameters()),
        training=[[a.house_id, f, changed(a, b)] for a, b, f in pairs],
    )
    inputs.store(DIR / "raw.json", result)


if __name__ == "__main__":
    main()
