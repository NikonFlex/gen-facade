"""D13. Общие схемы дома и слепое ранжирование по пролётам."""
import random
from itertools import product

import numpy as np
import torch

from tools.hybrid.fresh.apertures import regime, sample
from tools.hybrid.fresh.bays import OPTIONS, WIDTHS, box, corpus, features, fit, layouts
from tools.hybrid.fresh.completion import PARAMS
from tools.hybrid.fresh.generate import runs, violations

SCHEMES = list(product((2.6, 3., 3.6, 4.2), WIDTHS))
SIDES = 'SENW'


def plans(size, seed=783131):
    rng = random.Random(seed)  # noqa: S311
    for _ in range(size):
        lengths = [rng.uniform(6., 15.) for _ in range(2)]*2
        rows, varied, dense = [], [], []
        for side, length in zip(SIDES, lengths, strict=True):
            rows.append(dict(side=side, windows=[], doors=[], length=length, peak=3., edge=3.))
            empty = rng.random() < .15
            varied.append([] if empty else [box(x, w) for x, w, *_ in
                                             sample(rng, 3., length, regime(rng))])
            n = round(length/2.6)
            dense.append([] if empty else [box(length*(j+.5)/n, rng.choice([.85, 1., 1.1]))
                                          for j in range(n) if j == 0 or rng.random() > .2])
        yield rows, dict(varied=varied, dense=dense,
                         mixed=[(dense if i % 2 else varied)[i] for i in range(4)])


def spans(rows):
    return [(i, lo, hi) for i, row in enumerate(rows) for lo, hi in runs(row)]


def catalog(rows):
    if any(row['windows'] for row in rows):
        raise ValueError('Окна раскрыты')
    parts = spans(rows)
    ids = np.zeros((len(SCHEMES), len(parts)), dtype=int)
    for k, (i, lo, hi) in enumerate(parts):
        groups = layouts(lo, hi)
        for j, (step, width) in enumerate(SCHEMES):
            n = min(6, int((hi-lo)/step+.5))
            if n:
                index = OPTIONS.index((n, width))
                if groups[index] and not any(violations(rows[i], b) for b in groups[index]):
                    ids[j, k] = index
    return ids


def train():
    for source in ('varied', 'dense'):
        data = corpus(source, 4096, 783121)
        yield [fit(data, 'rank', seed) for seed in PARAMS['seeds']]


@torch.no_grad()
def estimates(rows, ids, nets):
    parts = spans(rows)
    x = features([hi-lo for _, lo, hi in parts])
    # Источник × запуск × схема × пролёт
    return np.array([[net(x).numpy()[np.arange(len(parts)), ids] for net in family]
                     for family in nets])


def order(ids, scores, reverse):
    result = {}
    for j in sorted(range(len(scores)), key=lambda i: (-scores[i], -i if reverse else i)):
        result.setdefault(tuple(ids[j]), j)
    return list(result.values())


def trio(avg, varied, dense):
    return list(dict.fromkeys([avg[0], varied[0], dense[0], *avg]))[:3]


def ranked(ids, values, reverse):
    a, b = [order(ids, v, reverse) for v in values]
    avg = order(ids, values.mean(0), reverse)
    return dict(varied=a[:3], dense=b[:3], blend=avg[:3], spread=trio(avg, a, b))
