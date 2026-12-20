"""D22–23. Изменяем политику автора при одном и том же графе четырёх комнат."""

from itertools import product

import numpy

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.generate import DATA
from tools.hybrid.fresh.room_choice import OUT, export

SEEDS = (22, 122, 222)
MODELS = DATA.parent / "joint"
WALLS = numpy.array([0, 3, 1, 0, 2, 1, 3, 2])


def plans(n, seed):
    rng = numpy.random.default_rng(seed)
    size = rng.uniform(7, 14, (n, 2))
    part = size * rng.uniform(0.3, 0.7, (n, 2))
    a, b = part.T
    c, d = (size - part).T
    lengths = numpy.stack([a, b, b, c, c, d, d, a], axis=1)
    return numpy.stack([lengths, size[:, WALLS % 2]], axis=-1).reshape(n, 4, 2, 2)


def features(x, mode):
    if mode not in (vocab.LOCAL_FEATURES, "linked", "shuffle"):
        raise ValueError(mode)
    other = x[..., ::-1, 0]
    if mode == vocab.LOCAL_FEATURES:
        other = numpy.zeros_like(other)
    if mode == "shuffle":
        # Противоположная комната, другая часть той же смежной стены.
        other = numpy.roll(other, 2, axis=1)
    return numpy.stack([x[..., 0], x[..., 1], other], axis=-1) / 10


def balanced(lengths, walls, groups):
    keep = numpy.zeros(len(groups), dtype=bool)
    for k in numpy.unique(groups):
        idx = numpy.flatnonzero(groups == k)
        keep[idx[lengths[idx].argmax()]] = True

    def variants():
        for bits in product([False, True], repeat=int((~keep).sum())):
            y = keep.copy()
            y[~keep] = bits
            counts = numpy.bincount(walls[y], minlength=4)
            yield (int((counts == 0).sum()), sum(bits), counts @ counts, -lengths[y].sum()), y

    return min(variants(), key=lambda z: z[0])[1]


def author(x):
    w = x[..., 0]
    return w >= 0.75 * w.max(-1, keepdims=True)


def strategies(x, raw):
    w = x[..., 0]
    long = w == w.max(-1, keepdims=True)
    mask = raw > 0
    return dict(
        long=long,
        short=~long,
        both=numpy.ones_like(mask),
        protected=mask | (~mask.any(-1, keepdims=True) & long),
    )


def network():
    from torch import nn

    return nn.Sequential(
        nn.Linear(3, 16), nn.ReLU(), nn.Linear(16, 16), nn.ReLU(), nn.Linear(16, 1)
    )


def train(x, mode, seed):
    import torch
    from torch import nn

    torch.manual_seed(seed)
    model = nn.Linear(3, 1, bias=False) if mode == "linear" else network()
    opt = torch.optim.Adam(model.parameters(), lr=0.01)
    data = torch.tensor(features(x, "linked" if mode == "linear" else mode), dtype=torch.float32)
    y = torch.tensor(author(x), dtype=torch.float32)
    for _ in range(12):
        for idx in torch.randperm(len(x)).split(128):
            loss = nn.functional.binary_cross_entropy_with_logits(
                model(data[idx]).squeeze(-1), y[idx]
            )
            opt.zero_grad()
            loss.backward()
            opt.step()
    torch.save(model.state_dict(), MODELS / f"{mode}-{seed}.pt")
    return model.eval()


def predict(net, data):
    import torch

    return net(torch.tensor(data, dtype=torch.float32)).squeeze(-1).detach().numpy()


def score(y, p):
    ok = (y == p).all(-1)
    return dict(
        f1=2 * int((y & p).sum()) / int(y.sum() + p.sum()),
        rooms=ok.mean(),
        houses=ok.all(-1).mean(),
        dark=int((~p.any(-1)).sum()),
        windows=int(p.sum()),
    )


def experiment():
    train_x, x = plans(4096, 78322), plans(512, 78323)
    if set(map(tuple, train_x.reshape(len(train_x), -1))) & set(map(tuple, x.reshape(len(x), -1))):
        raise ValueError("Дубль плана")
    base = strategies(x, numpy.zeros_like(x[..., 0]))
    truth = dict(mixed=author(x), **{k: base[k] for k in ("long", "short", "both")})
    del base["protected"]
    base["balance"] = numpy.stack(
        [balanced(u[..., 0].flatten(), WALLS, numpy.repeat(numpy.arange(4), 2)) for u in x]
    ).reshape(len(x), 4, 2)
    for seed in SEEDS:
        options = base.copy() if seed == SEEDS[0] else {}
        for mode in ("local", "linked"):
            net = train(train_x, mode, seed)
            for view in ("linked", "shuffle") if mode == "linked" else ("local",):
                logits = predict(net, features(x, view))
                options[view] = logits > 0
                protected = strategies(x, logits)["protected"]
                options[view + "_safe"] = protected
                options[view + "_reverse"] = numpy.where(
                    protected.all(-1, keepdims=True), True, base["short"]
                )
                rank = x[..., 0].reshape(len(x), 8).argsort(kind="stable").argsort()
                k = protected.sum((1, 2))[:, None]
                options[view + "_shortest"] = (rank < k).reshape(protected.shape)
                options[view + "_longest"] = (rank >= 8 - k).reshape(protected.shape)
        for mode, view in (("shuffle", "shuffle"), ("linear", "linked")):
            options[mode + "_trained"] = predict(train(train_x, mode, seed), features(x, view)) > 0
        for label, y in truth.items():
            for method, p in options.items():
                yield dict(
                    author=label, method=method, seed=0 if method in base else seed, **score(y, p)
                )


if __name__ == "__main__":
    import torch

    torch.set_num_threads(1)
    MODELS.mkdir(exist_ok=True)
    export(list(experiment()), OUT / "joint-synthetic.tsv")
