"""F4b. Проверка порядка и геометрических дублей, отдельно от исходного выбора."""
import hashlib
import itertools
import json

import numpy as np

from tools.hybrid.fresh.choose import WEIGHTS, costs, mismatch
from tools.hybrid.fresh.generate import DATA


def corrected(delta, counts):
    return np.where(counts == 0, delta, np.minimum(delta, 1.))


def distance(low, high, active):
    if active and bool(low) != bool(high):
        return 1.
    return mismatch(low, high)


def classes_for(variants):
    fields = ('offset', 'width', 'sill', 'height')
    keys = {}
    labels = []
    for i, group in enumerate(variants):
        signature = tuple(sorted(tuple(round(o[k], 8) for k in fields)
                                 for o in group))
        labels.append(keys.setdefault(signature, i))
    return labels


def problem(rows, pool):
    unary, _ = costs(rows, pool)
    boxes = [[v['boxes'] for v in group.values()] for group in pool]
    centers = [[[b['offset'] for b in group] for group in variants] for variants in boxes]
    counts = np.asarray([[len(group) for group in options] for options in boxes])
    unary['saturated'] = corrected(unary['linear'], counts)
    pairs = []
    for i in range(4):
        active = counts[i].max() > 0 and counts[i + 4].max() > 0
        pairs.append([[distance(a, b, active) for b in centers[i + 4]] for a in centers[i]])
    return unary, np.asarray(pairs), np.asarray([classes_for(v) for v in boxes])


def solve_grouped(costs, geometry, weights, order):
    pairs, labels = geometry
    axis, common = weights
    sides = len(pairs)
    unary = costs[:, order]
    base = unary[:sides, :, None] + unary[sides:, None, :] + axis * pairs[:, order, :][:, :, order]
    options = []
    for anchor in order if common else order[:1]:
        bonus = common * (labels[:, order] != labels[:, anchor, None])
        full = base + bonus[:sides, :, None] + bonus[sides:, None, :]
        flat = full.reshape(sides, -1)
        low, high = np.divmod(flat.argmin(axis=1), len(order))
        path = [int(order[i]) for i in np.r_[low, high]]
        options.append((round(flat.min(axis=1).sum(), 12), path))
    return min(options, key=lambda a: a[0])[1]


def select(costs, geometry, weights):
    order = np.arange(costs.shape[1])
    path = solve_grouped(costs, geometry, weights, order)
    result = {'original': path, 'reverse': solve_grouped(costs, geometry, weights, order[::-1])}
    for seed in range(783, 815):
        rng = np.random.default_rng(seed)
        result[f'order_{seed}'] = solve_grouped(costs, geometry, weights, rng.permutation(order))
        result[f'shuffle_{seed}'] = rng.permutation(path).tolist()
    return result


def main():
    for path in sorted(DATA.iterdir()):
        raw = (path / 'blind-pool.json').read_bytes()
        rows = json.loads((path / 'blind.json').read_text())
        methods, pairs, labels = problem(rows, json.loads(raw))
        result = {f'{name}_{a}_{c}': select(unary, (pairs, labels), (a, c))
                  for name, unary in methods.items()
                  for a, c in itertools.product(WEIGHTS, repeat=2)}
        out = dict(pool_sha=hashlib.sha256(raw).hexdigest(), paths=result, classes=labels.tolist())
        (path / 'corrected.json').write_text(json.dumps(out, allow_nan=False))
        print(path.name, 'distinct per row', [len(set(v)) for v in labels])


if __name__ == '__main__':
    main()
