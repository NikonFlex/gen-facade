"""Дескриптивный парный бутстрэп домов для E1/E2. Зависимость семейств не устранена."""
import json
from collections import defaultdict
from statistics import mean

import numpy

from tools.hybrid.core import P
from tools.hybrid.e1 import OUT
from tools.hybrid.e2 import counts, selected


def micro(x):
    tp, fp, fn = numpy.moveaxis(x, -1, 0)
    denom = 2 * tp + fp + fn
    return numpy.divide(2 * tp, denom, out=numpy.zeros_like(tp, dtype=float), where=denom != 0)


def compare(a, b, is_count):
    left, right = numpy.asarray(a), numpy.asarray(b)
    if left.shape != right.shape or not len(left):
        raise ValueError('Нужны парные наблюдения')
    rng = numpy.random.default_rng(P['seed'])
    n = len(left)
    weights = rng.multinomial(n, [1 / n] * n, size=P['resamples'])
    if is_count:
        diff = micro(weights @ left) - micro(weights @ right)
        point = micro(left.sum(axis=0)) - micro(right.sum(axis=0))
        paired = micro(left) - micro(right)
    else:
        paired = left - right
        diff = weights @ paired / n
        point = mean(paired)
    signs = numpy.sign(numpy.round(paired * (1 if is_count else -1), 10))
    return dict(n=n, delta=float(point), interval=numpy.percentile(diff, [2.5, 97.5]).tolist(),
                wins_ties_losses=[int(sum(signs == i)) for i in [1, 0, -1]])


def by_home(records, method):
    grouped = defaultdict(list)
    for row in records:
        grouped[row['id']].extend(e[0] for e in row['scores'][method]['raw_errors'])
    return {k: mean(v) for k, v in grouped.items() if v}


def edges(records, one, two):
    a, b = by_home(records, one), by_home(records, two)
    if a.keys() != b.keys():
        raise ValueError('Несовпадение пар')
    return compare(list(a.values()), [b[k] for k in a], False)


def main():
    rows = json.loads((OUT / 'e1-rows.json').read_text())
    homes = json.loads((OUT / 'e2-rows.json').read_text())
    groups = {'all': rows, **{k: [r for r in rows if r[k]] for k in ('pred_var', 'true_var')}}
    pairs = [('constant', 'genplan'), ('center', 'genplan'), ('mean_top', 'center'),
             ('mean_bottom', 'center'), ('mean_free', 'center'), ('constant', 'center')]
    results = {g: {a + '-' + b: edges(sub, a, b) for a, b in pairs} for g, sub in groups.items()}
    for name in ('sparse', 'oracle', 'compact'):
        a, b = [[counts(selected(r, k)) for r in homes] for k in [name, 'grid']]
        results[name + '-grid'] = compare(a, b, True)
    (OUT / 'paired.json').write_text(json.dumps(results, indent=2))
    print(results['all'], results['sparse-grid'])


if __name__ == '__main__':
    main()
