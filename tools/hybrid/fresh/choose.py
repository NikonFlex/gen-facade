"""F4. Выбор из одного пула без доступа к меткам окон."""
import hashlib
import itertools
import json

import numpy

from tools.hybrid.fresh.generate import DATA, runs

WEIGHTS = (0., .05, .2)


def available(row):
    edge, peak, length = row['edge'], row['peak'], row['length']
    if peak < 2.1:
        return 0.
    inset = 0. if edge >= 2.1 else length / 2 * (2.1 - edge) / (peak - edge)
    return sum(max(0., min(length - inset, b) - max(inset, a)) for a, b in runs(row))


def mismatch(x, y):
    if not x or not y:
        return 0.
    prev = list(range(len(y) + 1))
    for i, a in enumerate(sorted(x), 1):
        curr = [i]
        for j, b in enumerate(sorted(y), 1):
            curr.append(min(prev[j] + 1, curr[-1] + 1, prev[j - 1] + min(abs(a - b), 1.)))
        prev = curr
    return prev[-1] / max(len(x), len(y))


def cheapest(values, sides, order):
    flat = values.reshape(sides, -1)
    low, high = numpy.divmod(flat.argmin(axis=1), len(order))
    path = [int(order[i]) for i in numpy.r_[low, high]]
    return flat.min(axis=1).sum(), path


def solve(unary, pair, weights, order):
    axis, common = weights
    sides = len(pair)
    if unary.shape != (2 * sides, len(order)) or pair.shape != (sides, len(order), len(order)):
        raise ValueError('Несогласованные размеры')
    cost = unary[:, order]
    cross = pair[:, order, :][:, :, order]
    base = cost[:sides, :, None] + cost[sides:, None, :] + axis * cross
    local = numpy.arange(len(order))
    alternatives = []
    for anchor in range(len(order) if common else 1):
        penalties = common * (local != anchor)
        values = base + penalties[None, :, None] + penalties[None, None, :]
        alternatives.append(cheapest(values, sides, order))
    return min(alternatives, key=lambda a: a[0])[1]


def costs(rows, pool):
    if len(rows) != 8 or [(r['level'], r['side']) for r in rows] != list(
            itertools.product((0, 1), 'SENW')):
        raise ValueError('Неверные пары этажей')
    keys = list(pool[0])
    if not all(list(v) == keys for v in pool):
        raise ValueError('Неодинаковый порядок схем')
    boxes = [[v['boxes'] for v in row.values()] for row in pool]
    centers = [[[b['offset'] for b in group] for group in row] for row in boxes]
    cross = numpy.array([[[mismatch(a, b) for b in centers[i + 4]] for a in centers[i]]
                      for i in range(4)])
    lengths = numpy.array([available(row) for row in rows])[:, None]
    heights = numpy.array([row['pitch'] for row in rows])[:, None]
    counts = numpy.array([[len(group) for group in row] for row in boxes])
    area = numpy.array([[sum(b['width'] * b['height'] for b in group) for group in row]
                     for row in boxes])
    delta = abs(counts - lengths / 3)
    return dict(linear=delta, saturated=numpy.minimum(delta, 1.),
                glazing=abs(area - .2 * heights * lengths) / 1.8), cross


def choices(unary, pair):
    order = list(range(unary.shape[1]))
    result = {'house': [int(unary.sum(axis=0).argmin())] * len(unary)}
    for axis, common in itertools.product(WEIGHTS, repeat=2):
        result[f'pair_{axis}_{common}'] = solve(unary, pair, (axis, common), order)
    independent = result['pair_0.0_0.0']
    result['reverse'] = solve(unary, pair, (0., 0.), order[::-1])
    for seed in range(783, 815):
        rng = numpy.random.default_rng(seed)
        result[f'order_{seed}'] = solve(unary, pair, (0., 0.), rng.permutation(order))
        result[f'shuffle_{seed}'] = rng.permutation(independent).tolist()
    return result


def blind_inputs():
    for path in sorted(DATA.iterdir()):
        raw = (path / 'blind-pool.json').read_bytes()
        yield path, raw, json.loads((path / 'blind.json').read_text())


def main():
    for path, raw, rows in blind_inputs():
        unary, cross = costs(rows, json.loads(raw))
        result = {k: choices(v, cross) for k, v in unary.items()}
        out = dict(pool_sha=hashlib.sha256(raw).hexdigest(), paths=result,
                   available=[available(row) for row in rows])
        (path / 'choices.json').write_text(json.dumps(out, allow_nan=False))
        print(path.name, sum(map(len, result.values())), 'choices', out['pool_sha'])


if __name__ == '__main__':
    main()
