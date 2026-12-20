"""Оценка F4. Точные верхние границы по дому и по рядам после выбора."""
import hashlib
import json
from statistics import mean

from tools.hybrid.fresh.generate import DATA
from tools.hybrid.fresh.measure import best_pool, evaluate, f1

METRICS = ['x50', 'x75', 'mask50', 'mask75']


def table(rows, pool, truth):
    targets = [[t for t in truth if (t['level'], t['side']) == (r['level'], r['side'])]
               for r in rows]
    if sum(map(len, targets)) != len(truth):
        raise ValueError('Потерян эталон')
    return {k: [[evaluate(v['boxes'], group, k) for v in opts.values()]
                for opts, group in zip(pool, targets, strict=True)] for k in METRICS}


def path_scores(matrix, path, total):
    result = {}
    for key, rows in matrix.items():
        selected = [r[i] for r, i in zip(rows, path, strict=True)]
        n, tp = map(sum, zip(*selected, strict=True))
        result[key] = dict(n=n, tp=tp, f1=f1(n, tp, total))
    return result


def summarize(variants):
    summary = {}
    for key in ('order_', 'shuffle_'):
        items = [v for k, v in variants.items() if k.startswith(key)]
        summary[key] = {}
        for m in METRICS:
            values = [v[m]['f1'] for v in items]
            summary[key][m] = dict(min=min(values), mean=mean(values), max=max(values))
    return summary


def score_directory(path, filename='choices.json'):
    raw = (path / 'blind-pool.json').read_bytes()
    choices = json.loads((path / filename).read_text())
    if choices['pool_sha'] != hashlib.sha256(raw).hexdigest():
        raise ValueError('Пул изменён после выбора')
    pool = json.loads(raw)
    rows = json.loads((path / 'blind.json').read_text())
    truth = json.loads((path / 'truth.json').read_text())
    total = len(truth)
    matrix = table(rows, pool, truth)
    fixed = [path_scores(matrix, [i] * len(rows), total) for i in range(len(pool[0]))]
    house = {m: max(item[m]['f1'] for item in fixed) for m in METRICS}
    upper = {m: best_pool(matrix[m], total) for m in METRICS}
    result = dict(total=total, house=house, upper=upper, controls={}, by_method={})
    for name, paths in choices['paths'].items():
        variants = {k: path_scores(matrix, indices, total) for k, indices in paths.items()}
        result['by_method'][name] = variants
        result['controls'][name] = summarize(variants)
    return result


def main():
    for path in sorted(DATA.iterdir()):
        result = score_directory(path)
        (path / 'selection.json').write_text(json.dumps(result, indent=2, allow_nan=False))
        print(path.name, 'house/rows', result['house']['mask50'], result['upper']['mask50']['f1'])
        for name, entries in result['by_method'].items():
            print(name, '| house, pair 3x3, reverse | order min/mean/max | shuffle mean')
            for metric in ('mask50', 'mask75'):
                values = [v[metric] for k, v in entries.items()
                          if not k.startswith(('order_', 'shuffle_'))]
                controls = result['controls'][name]
                print(metric, *(f"{v['f1']:.3f}" for v in values), '|',
                      *(round(x, 3) for x in controls['order_'][metric].values()),
                      '|', round(controls['shuffle_'][metric]['mean'], 3))


if __name__ == '__main__':
    main()
