"""E7. Отрицательный контроль по опубликованным в gf#781 парным прогнозам."""
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from tools.hybrid.e1 import OUT

MAIN_SET = 'main'
DATA = Path('docs/ijs')


def read(name):
    with (DATA / name).open() as stream:
        return list(csv.DictReader(stream, delimiter='\t'))


def expected_error(actual, effect, n, wet):
    # Обе ориентации смешанной пары имеют одинаковую вероятность.
    p = wet * (n - wet) / (n * (n - 1))
    return p * (abs(actual - effect) + abs(actual + effect)) + (1 - 2 * p) * abs(actual)


def key(r):
    return r['group'], r['project'], r['floor'], r['wall']


def context():
    rows = read('room-edges.tsv')
    windows = {r['id']: r for r in rows}
    if len(windows) != len(rows):
        raise ValueError('Повтор ID окна')
    n = Counter(key(r) for r in rows)
    wet = Counter(key(r) for r in rows if r['role'] == 'sanitary')
    return windows, n, wet


def summarize(pairs, ctx, method):
    windows, n, wet = ctx
    beta = {abs(float(p[method])) for p in pairs if float(p[method])}
    if len(beta) > 1:
        raise ValueError('Неоднозначный коэффициент')
    effect = next(iter(beta), 0.)
    errors = Counter()
    for p in pairs:
        group = key(windows[p['i']])
        if group != key(windows[p['j']]) or group[0] != p['held_out']:
            raise ValueError('Нарушена принадлежность ряду')
        w, y = float(p['weight']), float(p['actual_mm'])
        errors['weight'] += w
        errors['zero'] += w * abs(y)
        errors['original'] += w * abs(y - float(p[method]))
        errors['permuted'] += w * expected_error(y, effect, n[group], wet[group])
    if abs(errors['weight'] - 1) > 1e-6:
        raise ValueError('Веса не нормированы')
    return dict(errors)


def matched(method):
    effect = float(read('matched-results.tsv')[0][method])
    pairs = [p for p in read('matched-pairs.tsv') if p['set'] == MAIN_SET]
    levels = defaultdict(list)
    for pair in pairs:
        t = float(pair['delta_mm'])
        if pair['room_first'] != 'sanitary' or pair['room_second'] == 'sanitary':
            raise ValueError('Ожидалась пара с санузлом на первом месте')
        levels[pair['group'], pair['project'], pair['wall']].append(
            (abs(t), abs(t - effect), expected_error(t, effect, 2, 1)))
    while () not in levels:
        parent = defaultdict(list)
        for group, values in levels.items():
            parent[group[:-1]].append(tuple(map(mean, zip(*values, strict=True))))
        levels = parent
    result = map(mean, zip(*levels[()], strict=True))
    return dict(zip(('zero', 'original', 'permuted'), result, strict=True))


def main():
    grouped = defaultdict(list)
    for p in read('room-edge-pairs.tsv'):
        if p['target'] == 'height':
            grouped[p['held_out']].append(p)
    ctx = context()
    results = {}
    for method in ('wet', 'wet_median'):
        data = {g: summarize(ps, ctx, method) for g, ps in grouped.items()}
        data['matched_main'] = matched(method)
        results[method] = data
        for g, row in data.items():
            print(method, g, *(round(row[k], 1) for k in ('zero', 'original', 'permuted')))
    (OUT / 'semantic.json').write_text(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
