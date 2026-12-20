"""F7b. Выбор разных геометрий до раскрытия целевых окон."""
import json

import numpy

from tools.hybrid.fresh.format_scores import read
from tools.hybrid.fresh.formats import PARAMS, inputs, options
from tools.hybrid.fresh.generate import interval


def overlap(a, b):
    lo = numpy.maximum(a[:, None, 0], b[None, :, 0])
    hi = numpy.minimum(a[:, None, 1], b[None, :, 1])
    return numpy.maximum(hi - lo, 0.)


def areas(rows):
    # Внутри ряда проёмы не пересекаются. Можно суммировать попарные пересечения.
    count = len(rows)
    boxes = numpy.zeros((max(map(len, rows)), count, 4))
    for j, row in enumerate(rows):
        for i, o in enumerate(row):
            boxes[i, j] = (*interval(o), o['sill'], o['sill'] + o['height'])
    common = numpy.zeros((count, count))
    for a in boxes:
        for b in boxes:
            common += overlap(a, b) * overlap(a[:, 2:], b[:, 2:])
    area = numpy.diag(common)
    union = area[:, None] + area[None, :] - common
    return common, union


def distances(rows):
    common, union = areas(rows)
    return 1 - numpy.divide(common, union, out=numpy.ones_like(common), where=union > 0)


def candidates(n, base, selected, keep):
    pool = base if len(selected) <= keep else range(n)
    return [i for i in pool if i not in selected]


def reduce_row(matrix, base, keep, reverse):
    selected = base[:2]
    while len(selected) < len(base):
        ids = candidates(len(matrix), base, selected, keep)
        delta = matrix[ids][:, selected].min(axis=1)
        ties = numpy.flatnonzero(delta >= delta.max() - 1e-9)
        selected.append(ids[ties[-1 if reverse else 0]])
    return selected


def random_row(n, base, keep, seed):
    rng = numpy.random.default_rng(seed)
    selected = base[:2]
    while len(selected) < len(base):
        ids = candidates(n, base, selected, keep)
        selected.append(int(rng.choice(ids)))
    return selected


def original(group):
    items = group['variants']
    empty, = [v['id'] for v in items if not v['boxes']]
    ids = group['choices']['']['all']
    grid, = [v['id'] for v in items if any(o['source'] == 'grid' and not o['factor']
                                          for o in v['origins'])]
    ordered = [empty, grid, *ids] if grid != empty else [empty, *ids]
    return list(dict.fromkeys(ordered))


def selections(group, index):
    items = group['variants']
    base = original(group)
    matrix = distances([v['boxes'] for v in items])
    half = len(base) // 2
    methods = dict(base=base)
    for name, keep in [('far', 1), ('half', half)]:
        for reverse in [False, True]:
            methods[name + ('_rev' if reverse else '')] = reduce_row(matrix, base, keep, reverse)
    for k, draw in enumerate(group['draws']):
        seed = (PARAMS['first_seed'] + k, index)
        methods[f'random_{k}'] = random_row(len(items), base, half, seed)
        methods[f'uniform_{k}'] = draw
    if any(len(set(ids)) != len(base) or base[0] not in ids for ids in methods.values()):
        raise ValueError('Нарушен бюджет или потерян пустой вариант')
    return methods


def select(path):
    groups, checksum = read(path)
    rows = json.loads((path / 'blind.json').read_text())
    choices = []
    for i, (row, group) in enumerate(zip(rows, groups, strict=True)):
        methods = selections(group, i)
        choices.append({k: options(row, [group['variants'][j] for j in indices])
                        for k, indices in methods.items()})
    data = dict(formats=checksum, choices=choices)
    (path / 'diversity.json').write_text(json.dumps(data, allow_nan=False))
    print(path.name, sum(len(row['base']['all']) for row in choices), len(choices[0]))


if __name__ == '__main__':
    for directory in inputs():
        select(directory)
