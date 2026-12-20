"""D12. Классификация и оценка одного каталога оконных рядов."""
import random
from statistics import mean

import numpy

from tools.hybrid.fresh.apertures import regime, sample
from tools.hybrid.fresh.generate import runs, violations

WIDTHS = (.9, 1.2, 1.8)
OPTIONS = [(0, 0.)]+[(n, w) for n in range(1, 7) for w in WIDTHS]


def box(x, w):
    return dict(offset=x, width=w, sill=.9, height=1.2)


def corpus(kind, size, seed):
    data = []
    rng = random.Random(seed)  # noqa: S311
    for i in range(size):
        length = rng.uniform(1.5, 16.)
        gen = random.Random((seed << 32)+i)  # noqa: S311
        if rng.random() < .15:
            truth = []
        elif kind == 'varied':
            truth = [box(x, w) for x, w, *_ in sample(gen, 3., length, regime(gen))]
        elif kind == 'dense':
            n = round(length/2.6)
            truth = [box(length*(j+.5)/n, gen.choice([.85, 1., 1.1]))
                     for j in range(n) if j == 0 or gen.random() > .2]
        else:
            raise ValueError(kind)
        data.append((length, truth))
    return data


def layouts(lo, hi):
    return [[box(lo+(hi-lo)*(j+.5)/n, w) for j in range(n)] if n*w <= hi-lo else []
            for n, w in OPTIONS]


def targets(data):
    # У целей строго положительные зазоры. Два попадания IoU >= 1/2
    # для одной цели возможны лишь при точном делении пополам без зазора.
    length = numpy.array([x for x, _ in data])[:, None]
    count = numpy.array([len(y) for _, y in data])[:, None]
    x, w = numpy.zeros((2, len(data), int(count.max())+1))
    for i, (_, group) in enumerate(data):
        for j, b in enumerate(group):
            x[i, j], w[i, j] = b['offset'], b['width']
    result = []
    for n, width in OPTIONS:
        valid = length >= n*width
        hits = numpy.zeros_like(length)
        for j in range(n):
            dist = abs(x-length*(j+.5)/n)
            common = numpy.minimum(numpy.minimum(width, w), numpy.maximum(0, (width+w)/2-dist))
            iou = common/(width+w-common)
            for cut in (.5, .75):
                hits[:, 0] += (iou+1e-10 >= cut).sum(1)
        denom = count+n*valid
        result.append(numpy.where(denom, hits*valid/denom.clip(1), 1.))
    return numpy.hstack(result).astype('float32')


def classes(data):
    import torch

    def label(group):
        if not group:
            return 0
        width = mean(o['width'] for o in group)
        return OPTIONS.index((min(len(group), 6), min(WIDTHS, key=lambda w: abs(w-width))))
    return torch.tensor([label(group) for _, group in data])


def features(lengths):
    import torch

    return torch.tensor(lengths, dtype=torch.float32).reshape(-1, 1)/8-1


def fit(data, method, seed):
    import torch
    from torch import nn

    from tools.hybrid.fresh.completion import PARAMS

    torch.manual_seed(seed)
    gen = torch.Generator().manual_seed(seed+5000)
    net = nn.Sequential(nn.Linear(1, 32), nn.SiLU(), nn.Linear(32, 32), nn.SiLU(),
                        nn.Linear(32, len(OPTIONS)))
    opt = torch.optim.AdamW(net.parameters(), lr=PARAMS['lr'], weight_decay=PARAMS['decay'])
    x = features([length for length, _ in data])
    if method == 'direct':
        y, loss = classes(data), nn.CrossEntropyLoss()
    else:
        valid = numpy.array([[length >= n*w for n, w in OPTIONS] for length, _ in data])
        y, loss = torch.from_numpy(targets(data)*valid), nn.MSELoss()
    for _ in range(PARAMS['epochs']):
        for ids in torch.randperm(len(x), generator=gen).split(PARAMS['batch']):
            opt.zero_grad(set_to_none=True)
            loss(net(x[ids]), y[ids]).backward()
            opt.step()
    return net.eval()


def choose(row, scores, constrained):
    raw, rejected = [], 0
    for (lo, hi), pref in zip(runs(row), scores, strict=True):
        candidates = layouts(lo, hi)
        for index in numpy.argsort(-pref, kind='stable'):
            options = candidates[index]
            invalid = len(options) != OPTIONS[index][0]
            if constrained and (invalid or any(violations(row, b) for b in options)):
                continue
            if invalid:
                rejected += OPTIONS[index][0]
            raw.extend(options)
            break
    return dict(raw=raw, rejected=rejected, boxes=[b for b in raw if not violations(row, b)])
