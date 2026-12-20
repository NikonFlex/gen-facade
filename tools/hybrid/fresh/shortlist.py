"""F13. Согласованные варианты дома из замороженных рядов. Без чтения целей."""
import itertools
import json

import numpy

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.diversity import areas
from tools.hybrid.fresh.format_scores import read
from tools.hybrid.fresh.formats import PARAMS, digest, inputs

BUDGETS = (1, 3, 5)
EPS = 1e-10


def local(group, name):
    choices = {}
    for variant in group['variants']:
        for recipe in variant['origins']:
            if recipe['source'] != name:
                continue
            key = recipe['dx'], recipe['width'], tuple(recipe['z'] or ())
            choices[key] = variant['id'], not variant['boxes']
    return choices


def combine(groups, name):
    maps = [local(group, name) for group in groups]
    base = (0., None, ())
    steps = [0., *PARAMS['shifts']]
    widths = [None, *PARAMS['widths']]
    fractions = [(), *map(tuple, PARAMS['fractions'])]
    for key in itertools.product(steps, widths, fractions):
        result = [m[base] if m[base][1] else m.get(key) for m in maps]
        if None in result:
            yield key, None
        elif all(empty for _, empty in result):
            yield key, ()
        else:
            yield key, tuple(i for i, _ in result)


def signature(row):
    return tuple(sorted((b['offset'], b['width'], b['sill'], b['height']) for b in row))


def paths(groups, names):
    rejected = empty = accepted = 0
    schemes = {}
    for name in names:
        for key, path in combine(groups, name):
            if path is None:
                rejected += 1
            elif not path:
                empty += 1
            else:
                accepted += 1
                schemes.setdefault(path, []).append([name, *key])

    def order(path):
        return tuple(signature(g['variants'][i]['boxes'])
                     for g, i in zip(groups, path, strict=True))
    ordered = sorted(schemes, key=order)
    return dict(attempts=accepted+rejected+empty, rejected=rejected, empty=empty,
                duplicates=accepted-len(ordered), houses=list(map(list, ordered)),
                schemes=[schemes[k] for k in ordered])


def matrix(variants, houses):
    n = len(houses)
    common, union = numpy.zeros((n, n)), numpy.zeros((n, n))
    for pool, indices in zip(variants, zip(*houses, strict=True), strict=True):
        ids, inverse = numpy.unique(indices, return_inverse=True)
        a, b = areas([pool[i] for i in ids])
        index = numpy.ix_(inverse, inverse)
        common += a[index]
        union += b[index]
    return numpy.clip(
        1 - numpy.divide(common, union, out=numpy.ones_like(common), where=union > 0), 0.0, 1.0
    )


def rank(m, method, reverse):
    chosen = []
    center = m.mean(axis=1)
    for _ in range(min(len(m), max(BUDGETS))):
        loss = center.copy()
        if chosen and method != 'center':
            closest = m[:, chosen].min(axis=1)
            loss = -closest if method == 'far' else numpy.minimum(m, closest).mean(axis=1)
        loss[chosen] = numpy.inf
        tied = numpy.flatnonzero(loss <= loss.min()+EPS)
        chosen.append(int(tied[-1] if reverse else tied[0]))
    return chosen


def select(m, reverse):
    return {k: rank(m, k, reverse) for k in ['cover', 'far', 'center']}


def prepare(groups, base):
    names = [name for name in base[0] if name != vocab.EMPTY_SET]
    result = paths(groups, names)
    houses = result['houses']
    variants = [[v['boxes'] for v in group['variants']] for group in groups]
    grid = [local(g, 'grid')[0., None, ()][0] for g in groups]
    m = matrix(variants, houses)
    choices = {**select(m, False), **{k+'_rev': v for k, v in select(m, True).items()}}
    losses = {k: [float(m[:, ids[:b]].min(axis=1).mean()) for b in BUDGETS]
              for k, ids in choices.items()}
    discarded = {name: sum(len(r[name]['raw'])-len(r[name]['boxes']) for r in base)
                 for name in names}
    blank = [sum(not pool[i] for i, pool in zip(path, variants, strict=True)) for path in houses]
    return dict(result, grid=grid, choices=choices, loss=losses, blank=blank, discarded=discarded)


def checked(path):
    groups, checksum = read(path)
    raw = (path/'shortlist.json').read_bytes()
    base = json.loads((path/'blind-pool.json').read_text())
    data = json.loads(raw)
    if data != json.loads(json.dumps(dict(prepare(groups, base), sha256=checksum))):
        raise ValueError('Подмена путей или входа')
    return groups, data, digest(raw)


def main():
    for path in inputs():
        groups, checksum = read(path)
        base = json.loads((path/'blind-pool.json').read_text())
        data = dict(prepare(groups, base), sha256=checksum)
        encoded = json.dumps(data, allow_nan=False).encode()
        (path/'shortlist.json').write_bytes(encoded)
        print(path.name, len(data['houses']), data['rejected'], data['duplicates'],
              min(data['blank']), max(data['blank']), digest(encoded)[:12])


if __name__ == '__main__':
    main()
