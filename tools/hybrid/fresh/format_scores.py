"""F7. После выбора раскрыть цели. Ожидание при ничьих точное, без усреднения рядов."""
import csv
import json
from collections import defaultdict
from statistics import mean

from tools.hybrid.fresh.formats import CONFIG, FACTORS, digest, inputs
from tools.hybrid.fresh.generate import DATA
from tools.hybrid.fresh.measure import best_pool, f1, frame_target
from tools.hybrid.fresh.selection import table


def optimize(rows, ids, total, sign=1):
    values = [[(row[i][0], sign * row[i][1]) for i in options]
              for row, options in zip(rows, ids, strict=True)]
    best = best_pool(values, total)
    path = [opt[k] for opt, k in zip(ids, best['path'], strict=True)]
    tp = sign * best['tp']
    return dict(n=best['n'], tp=tp, f1=f1(best['n'], tp, total), path=path)


def accumulate(states, row, options):
    counts, hits = defaultdict(int), defaultdict(int)
    for n, (ways, tp) in states.items():
        for i in options:
            size, extra = row[i]
            counts[n + size] += ways
            hits[n + size] += tp + ways * extra
    return {key: (value, hits[key]) for key, value in counts.items()}


def statistics(rows, ids, total):
    if total < 1:
        raise ValueError('Нужны целевые проёмы')
    states = {0: (1, 0)}
    for row, options in zip(rows, ids, strict=True):
        states = accumulate(states, row, options)
    paths = sum(count for count, _ in states.values())
    expected = sum(f1(n, hits, total) for n, (_, hits) in states.items()) / paths
    low = optimize(rows, ids, total, -1)
    high = optimize(rows, ids, total)
    if not low['f1'] - 1e-10 <= expected <= high['f1'] + 1e-10:
        raise ValueError('Ошибка в границах ожидания')
    return dict(ties=paths, mean=expected, lo=low['f1'], hi=high['f1'],
                worst=low, best=high)


def combination(rows, selections, total):
    ids = {k: [r[k] for r in selections] for k in selections[0]}
    result = optimize(rows, ids['all'], total)
    result['counts'] = list(map(len, ids['all']))
    for k in ('linear', 'glazing'):
        result[k] = statistics(rows, ids[k], total)
        if result[k]['hi'] > result['f1'] + 1e-10:
            raise ValueError('Выбор выше потолка')
    return result


def compare(rows, groups, total, base):
    scores = {k: combination(rows, [g['choices'][k] for g in groups], total) for k in FACTORS}
    if abs(scores['']['f1'] - base) > 1e-10:
        raise ValueError('Не совпал потолок F3')
    for key, record in scores.items():
        if any(set(k) < set(key) and data['f1'] > record['f1'] + 1e-10
               for k, data in scores.items()):
            raise ValueError('Добавление вариантов ухудшило потолок')
    draws = zip(*(g['draws'] for g in groups), strict=True)
    samples = [optimize(rows, ids, total) for ids in draws]
    return dict(factors=scores, samples=samples)


def read(path):
    raw = (path / 'formats.json').read_bytes()
    obj = json.loads(raw)
    for key, name in [('inputs', 'blind'), ('base', 'blind-pool')]:
        if digest((path / f'{name}.json').read_bytes()) != obj[key]:
            raise ValueError('Пул или вход изменился')
    if digest(CONFIG) != obj['config']:
        raise ValueError('Изменились параметры')
    return obj['groups'], digest(raw)


def evaluate_pool(path, groups):
    rows = json.loads((path / 'blind.json').read_text())
    pool = [{v['id']: v for v in group['variants']} for group in groups]
    raw = (path / 'truth.json').read_bytes()
    truth = json.loads(raw)
    metrics = table(rows, pool, truth)
    saved = json.loads((path / 'blind-scores.json').read_text())
    base = saved['oracle']
    if 'frame_oracle' in saved:
        frames = table(rows, pool, list(map(frame_target, truth)))
        for key, value in saved['frame_oracle'].items():
            metrics['frame' + key[-2:]] = frames[key]
            base['frame' + key[-2:]] = value
    return metrics, base, digest(raw), len(truth)


def assess(path):
    groups, checksum = read(path)
    metrics, base, signature, total = evaluate_pool(path, groups)
    scores = {k: compare(m, groups, total, base[k]['f1']) for k, m in metrics.items()}
    report = dict(sha256=checksum, truth=signature, total=total, scores=scores)
    (path / 'format-scores.json').write_text(json.dumps(report, allow_nan=False))
    return scores


def summary(name, metric, scores):
    data = scores['factors']
    row = dict(house=name, metric=metric)
    row.update({k or 'base': r['f1'] for k, r in data.items()})
    samples = [r['f1'] for r in scores['samples']]
    row.update(budget_min=min(samples), budget_mean=mean(samples), budget_max=max(samples))
    for label, key in [('base', ''), ('full', 'XWZ')]:
        row[label + '_size'] = sum(data[key]['counts'])
        for method in ('linear', 'glazing'):
            out = data[key][method]
            for field in ('lo', 'mean', 'hi', 'ties'):
                row[f'{label}_{method}_{field}'] = out[field]
    return {k: round(v, 6) if isinstance(v, float) else v for k, v in row.items()}


def main():
    report = []
    for path in inputs():
        scores = assess(path)
        report.extend(summary(path.name, k, v) for k, v in scores.items())
        by_factor = scores['mask50']['factors']
        print(path.name, 'mask50', [round(r['f1'], 3) for r in by_factor.values()], flush=True)
    with (DATA.parent / 'formats.tsv').open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=report[0], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(report)


if __name__ == '__main__':
    main()
