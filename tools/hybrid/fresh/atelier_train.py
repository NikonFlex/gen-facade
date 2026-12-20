"""D29–30. Одна обучающая серия, два вида связей и абляция кода стиля."""

import json
from pathlib import Path

import torch
from torch import nn

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.anchors import paired_targets
from tools.hybrid.fresh.atelier import REPORT, collection, export
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.generate import clearance

SAVE = Path("tmp/hybrid/fresh/atelier_weights")


def pack(h):
    x, g, y = [], [], []
    for o in h["openings"]:
        if o["kind"] != vocab.WINDOW:
            continue
        i = "SENW".index(o["side"])
        length = h["w"] if i % 2 == 0 else h["d"]
        x.append(
            [
                o["width"] / 2,
                o["x"] / length,
                length / 12,
                o["level"],
                h["levels"] - 1,
                h["pitch"] - 3,
                *[int(j == i) for j in range(4)],
                *[0] * 4,
            ]
        )
        g.append([4 * o["level"] + i, 0])
        y.append([o["low"], o["top"]])
    return torch.tensor(x, dtype=torch.float32), torch.tensor(g), torch.tensor(y)


def real(path):
    rows = json.loads((path / "given.json").read_text())
    truth = json.loads((path / "truth.json").read_text())
    items, cap = [], []
    for r, targets in zip(rows, paired_targets(rows, truth), strict=True):
        for gap, t in zip(r["windows"], targets, strict=True):
            items.append(
                dict(
                    side=r["side"],
                    level=r["level"],
                    kind="window",
                    x=gap["offset"],
                    width=gap["width"],
                    low=t["sill"],
                    top=t["sill"] + t["height"],
                )
            )
            cap.append(clearance(r, gap))
    dims = {r["side"]: r["length"] for r in rows}
    if not (
        dims["N"] == dims["S"] and dims["E"] == dims["W"] and len({r["pitch"] for r in rows}) == 1
    ):
        raise ValueError("Ожидался прямоугольный дом")
    return dict(
        id=path.name,
        w=dims["S"],
        d=dims["E"],
        levels=len(rows) // 4,
        pitch=rows[0]["pitch"],
        openings=items,
        cap=cap,
        style=-1,
    )


def coded(x, labels):
    out = x.clone()
    out[:, -4:] = nn.functional.one_hot(labels, num_classes=4).float()
    return out


def batch(items):
    batches = [pack(h) for h in items]
    x = torch.cat([a for a, _, _ in batches])
    g = torch.cat([b + torch.tensor([i * 8, i]) for i, (_, b, _) in enumerate(batches)])
    y = torch.cat([c for _, _, c in batches])
    label = torch.tensor([h["style"] for h in items])[g[:, 1]]
    return x, g, y, label


def pool(x, group):
    count = torch.bincount(group)
    sums = x.new_zeros(len(count), x.size(-1)).index_add_(0, group, x)
    return sums[group] / count[group, None]


class Model(nn.Module):
    def __init__(self, linked):
        super().__init__()
        self.linked = linked
        self.start = nn.Sequential(nn.Linear(14, 32), nn.SiLU(), nn.Linear(32, 32), nn.SiLU())
        self.finish = nn.Sequential(nn.Linear(96, 32), nn.SiLU(), nn.Linear(32, 2))

    def forward(self, x, g):
        z = self.start(x)
        ctx = [pool(z, g[:, i]) for i in range(2)] if self.linked else [z, z]
        return self.finish(torch.cat([z, *ctx], dim=1)) + z.new_tensor([0.8, 2.1])


def control(x, mode):
    out = x.clone()
    if mode == "turn":
        out[:, 6:10] = out[:, 6:10].roll(1, 1)
    if mode in ("masked", "widthless"):
        out[:, 0] = 0
    if mode in ("masked", "compassless"):
        out[:, 6:10] = 0
    return out


def train(batch_data, seed, linked, style, suffix=""):
    torch.manual_seed(seed)
    x, g, y, labels = batch_data
    if style:
        x = coded(x, labels)
    net = Model(linked)
    opt = torch.optim.AdamW(net.parameters(), lr=0.006)
    for _ in range(100):
        for ids in torch.randperm(int(g[:, 1].max()) + 1).split(40):
            keep = torch.isin(g[:, 1], ids)
            p = net(x[keep], g[keep])
            loss = nn.functional.smooth_l1_loss(p, y[keep], beta=0.1)
            opt.zero_grad()
            loss.backward()
            opt.step()
    torch.save(net.state_dict(), SAVE / f"{seed}-{int(linked)}-{int(style)}{suffix}.pt")
    return net.eval()


def metrics(p, y, g, cap):
    a, b = p.T
    c, d = y.T
    iou = (torch.minimum(b, d) - torch.maximum(a, c)).clamp_min(0) / (
        torch.maximum(b, d) - torch.minimum(a, c)
    )
    invalid = (a < 0) | (b > cap + 1e-6) | (a >= b)

    def average(values):
        group = g[:, 1]
        return float(
            (torch.bincount(group, weights=values.double()) / torch.bincount(group)).mean()
        )

    return dict(
        mae=average(abs(p - y).mean(1)) * 1000,
        v75=average(iou >= 0.75 - 1e-6),
        invalid=int(invalid.sum()),
        valid75=average((iou >= 0.75 - 1e-6) & ~invalid),
    )


@torch.no_grad()
def assess(items, nets, means):
    x, g, y, labels = batch(items)
    actual = bool((labels < 0).all())
    cap = torch.tensor(items[0]["cap"]) if actual else x[:, 5] + 3
    variants = {
        "fixed": y.new_tensor([0.9, 2.1]).expand_as(y),
        "prop": (x[:, 5, None] + 3) * y.new_tensor([0.3, 0.75]),
        "average": means[-1].expand_as(y),
    }
    if not actual:
        variants["by_style"] = means[labels]
    for name, p in variants.items():
        yield dict(
            method=name,
            seed=0,
            code="none" if name != "by_style" else "right",
            **metrics(p, y, g, cap),
        )
    for (name, seed, style), net in nets.items():
        if not style:
            preds = {"none": net(x, g)}
        elif actual:
            preds = {str(i): net(coded(x, labels * 0 + i), g) for i in range(4)}
            preds["avg"] = torch.stack(list(preds.values())).mean(0)
        else:
            preds = {"right": net(coded(x, labels), g), "wrong": net(coded(x, (labels + 1) % 4), g)}
        for code, p in preds.items():
            yield dict(method=name, seed=seed, code=code, **metrics(p, y, g, cap))


def run():
    homes = collection()
    data = batch([h for h in homes if h["split"] == vocab.TRAIN])
    _, _, y, s = data
    means = torch.stack([y[s == i].mean(0) for i in range(4)] + [y.mean(0)])
    nets = {
        (name, seed, style): train(data, seed, name == "group", style)
        for name in ("point", "group")
        for seed in (28, 128, 228)
        for style in (False, True)
    }
    tasks = {"heldout": [h for h in homes if h["split"] == vocab.TEST]}
    tasks.update({p.name: [real(p)] for p in inputs() if "-" not in p.name})
    for key, items in tasks.items():
        for row in assess(items, nets, means):
            yield dict(
                dataset=key, houses=len(items), windows=sum(len(pack(h)[0]) for h in items), **row
            )


def controls():
    homes = collection()
    x, g, y, labels = batch([h for h in homes if h["split"] == vocab.TRAIN])
    tasks = {"heldout": [h for h in homes if h["split"] == vocab.TEST]}
    tasks.update({p.name: [real(p)] for p in inputs() if "-" not in p.name})
    for mode in ("turn", "widthless", "compassless", "masked"):
        for name in ("point", "group"):
            linked = name == "group"
            for seed in (28, 128, 228):
                if mode == "turn":
                    net = Model(linked)
                    net.load_state_dict(
                        torch.load(SAVE / f"{seed}-{int(linked)}-0.pt", weights_only=True)
                    )
                else:
                    net = train((control(x, mode), g, y, labels), seed, linked, False, mode)
                for key, items in tasks.items():
                    a, b, c, _ = batch(items)
                    with torch.no_grad():
                        p = net(control(a, mode), b)
                    cap = a[:, 5] + 3 if key == "heldout" else torch.tensor(items[0]["cap"])
                    yield dict(
                        dataset=key, method=name, seed=seed, control=mode, **metrics(p, c, b, cap)
                    )


if __name__ == "__main__":
    SAVE.mkdir(exist_ok=True)
    torch.set_num_threads(1)
    export(list(run()), REPORT / "atelier-transfer.tsv")
    export(list(controls()), REPORT / "atelier-controls.tsv")
