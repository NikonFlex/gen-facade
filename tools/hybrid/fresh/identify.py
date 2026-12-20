"""F6. Точные сравнения при совпадающем плане, без доступа к меткам в выборе осей."""
import json
from itertools import combinations, product

import numpy

from tools.hybrid.fresh.generate import vertical, violations
from tools.hybrid.fresh.local_hint import close_width, contenders
from tools.hybrid.fresh.twins import DIR, SIDES


def axes(rows):
    return [(i, j) for i, row in enumerate(rows) for j in range(len(row['windows']))]


def policies(rows):
    keys = axes(rows)
    windows = [rows[i]['windows'][j] for i, j in keys]
    matches = [sum(close_width(w, z) for z in windows) for w in windows]
    upper = [dict(row, level=-row['level']) for row in rows]
    return dict(longest=[keys.index(k) for k in contenders(rows, False)],
                upper=[keys.index(k) for k in contenders(upper, False)],
                f5b=[keys.index(k) for k in contenders(rows, True)],
                modal=[i for i, n in enumerate(matches) if n == max(matches)])


def pair_data(versions):
    a, b = numpy.triu_indices(len(versions), 1)
    delta = numpy.abs(versions[a] - versions[b])
    return delta.sum(axis=(1, 2)), (delta != 0).any(axis=2)


def lower_bound(pairs, hints):
    distance, different = pairs
    compatible = ~different[:, list(hints)].any(axis=1)
    remaining = different.shape[1] - len(hints)
    return float(distance[compatible].max(initial=0)) / (4 * remaining)


def bound(versions, hints):
    return lower_bound(pair_data(versions), hints)


def information(rows, answers):
    keys = axes(rows)
    by_side = [[j for j, (i, _) in enumerate(keys) if rows[i]['side'] == s] for s in SIDES]
    pairs = pair_data(answers * 1000)
    one = [lower_bound(pairs, [j]) for j in range(len(keys))]
    two = [lower_bound(pairs, js) for js in combinations(range(len(keys)), 2)]
    four = [lower_bound(pairs, js) for js in product(*by_side)]
    return dict(n=len(keys), none=bound(answers * 1000, []), one=min(one),
                worst_one=max(one), two=min(two), one_per_side=min(four),
                worst_per_side=max(four))


def hits(boxes, targets):
    # Совпадающие X и ширина. Другие проёмы того же ряда не пересекаются по X.
    lo = numpy.maximum(boxes[..., 0], targets[..., 0])
    hi = numpy.minimum(boxes[..., 1], targets[..., 1])
    span = numpy.maximum(boxes[..., 1], targets[..., 1]) - numpy.minimum(
        boxes[..., 0], targets[..., 0]
    )
    return hi - lo + 1e-10 >= .75 * span


def f75(boxes, targets):
    return float(hits(numpy.asarray(boxes), numpy.asarray(targets)).mean())


def controls(rows, answers):
    n = len(answers)
    output = dict(copy=numpy.broadcast_to(answers[:, None, :], (n, n, 2)))
    for rule in ('fixed', 'proportional'):
        edges = []
        for i, j in axes(rows):
            row = rows[i]
            w = vertical(row['windows'][j], row['pitch'], rule)
            edges.append([w['sill'], w['sill'] + w['height']])
        output[rule] = numpy.broadcast_to(numpy.array(edges)[None, :, :], (n, n, 2))
    return output


def verify(rows, arrays):
    for j, (ri, wi) in enumerate(axes(rows)):
        row = rows[ri]
        for predictions in arrays.values():
            for bottom, top in numpy.unique(predictions[:, j], axis=0):
                w = dict(row['windows'][wi], sill=bottom, height=top - bottom)
                if violations(row, w):
                    raise ValueError('Условие полного сохранения не выполнено')


def paired_random(values):
    # Для запроса i и контроля j исключаем i и j у обоих. При i=j разность ноль.
    off = values.copy()
    numpy.fill_diagonal(off, 0)
    sums = off.sum(axis=1)
    diffs = sums[:, None] - off - (sums[None, :] - off.T)
    return diffs.mean(axis=1) / (len(values) - 2)


def metrics(predictions, truth):
    mask = ~numpy.eye(len(truth), dtype=bool)
    result = {}
    for method, boxes in predictions.items():
        mae = numpy.abs(boxes - truth).mean(axis=-1) * 1000
        passed = hits(boxes, truth).astype(float)
        result[method] = numpy.stack([numpy.mean(m, axis=1, where=mask) for m in (mae, passed)])
        if method == 'copy':
            result['random_delta'] = numpy.stack([paired_random(m) for m in (mae, passed)])
    return result


def compare(values, ids):
    mm, f = values['copy'][:, ids]
    comparisons = [values['copy'] - values[k] for k in ('fixed', 'proportional')]
    deltas = numpy.stack([*comparisons, values['random_delta']])[:, :, ids]
    worst_mm = deltas[:, 0].max(axis=1)
    worst_f = deltas[:, 1].min(axis=1)
    wins = (worst_mm < -1e-8) & (worst_f > 1e-8)
    losses = (worst_mm > 1e-8) | (worst_f < -1e-8)
    return dict(ties=len(ids), mean_mm=float(mm.mean()), worst_mm=float(mm.max()),
                mean_f75=float(f.mean()), worst_f75=float(f.min()),
                worst_delta_mm=worst_mm.tolist(), worst_delta_f=worst_f.tolist(),
                win=bool(wins.all()), loss=bool(losses.any()))


def random_control(values):
    mm, f = values['copy']
    return dict(mean_mm=float(mm.mean()), mean_f75=float(f.mean()))


def evaluate(rows, labels, choices):
    arrays = controls(rows, labels)
    verify(rows, arrays)
    values = metrics(arrays, labels)
    result = {name: compare(values, ids) for name, ids in choices.items()}
    return dict(result, random=random_control(values))


def inspect(i):
    rows = json.loads((DIR / f'plan-{i:02}.json').read_text())
    choices = policies(rows)
    labels = json.loads((DIR / f'answers-{i:02}.json').read_text())
    answers = numpy.asarray(list(labels.values()))
    limits = information(rows, answers)
    stats = {k: evaluate(rows, numpy.asarray(v), choices) for k, v in labels.items()}
    return dict(limits=limits, choices=choices, stats=stats)


def main():
    report = [inspect(i) for i in range(24)]
    (DIR / 'results.json').write_text(json.dumps(report, allow_nan=False))
    for k in report[0]['limits']:
        x = [r['limits'][k] for r in report]
        print(k, min(x), max(x))
    for name in report[0]['choices']:
        scores = [v[name] for r in report for v in r['stats'].values()]
        print(name, sum(v['win'] for v in scores), sum(v['loss'] for v in scores))


if __name__ == '__main__':
    main()
