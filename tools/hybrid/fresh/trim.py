"""F4c. Прямоугольные габариты оформления, варианты в одном ряду и пересборка."""
import hashlib
import json
from collections import Counter

import numpy as np

from tools.hybrid.fresh.generate import DATA, interval, violations
from tools.hybrid.fresh.robust import problem, solve_grouped


def extent(box, kind):
    if kind in ('bare', 'na'):
        return box
    margin = .07 + (box['width'] / 2 if kind == 'wide' else 0)
    return dict(offset=box['offset'], width=box['width'] + 2 * margin, sill=box['sill'] - .08,
                height=box['height'] + .16)


def options(row, box, kinds):
    if not box.get('applicable', True):
        yield 'na', interval(box)
        return
    for kind in kinds:
        full = extent(box, kind)
        if not violations(row, full):
            yield kind, interval(full)
    yield 'bare', interval(box)


def profiles(row, boxes, allow_flat, kinds=None):
    if kinds is None:
        kinds = ('wide', 'flat') if allow_flat else ('wide',)
    # Состояние определяется правой границей последнего элемента.
    states = {0.: ((0, 0), [], 1)}
    for box in sorted(boxes, key=lambda x: x['offset']):
        after = {}
        for kind, (a, b) in options(row, box, kinds):
            feasible = [v for edge, v in states.items() if edge <= a + 1e-8]
            if not feasible:
                continue
            (loss, negative), path, _ = min(feasible, key=lambda v: v[0])
            cost = loss + int(kind == 'bare'), negative - int(kind == 'wide')
            after[b] = cost, [*path, kind], sum(v[2] for v in feasible)
        if not after:
            raise ValueError('Пересечение исходных проёмов')
        states = after
    _, path, _ = min(states.values(), key=lambda v: v[0])
    counts = Counter(path)
    active = len(boxes) - counts['na']
    return dict(path=path, n=len(boxes), wide=counts['wide'], flat=counts['flat'],
                bare=counts['bare'], na=counts['na'], solutions=sum(v[2] for v in states.values()),
                refused=counts[kinds[0]] < active if active else None)


def totals(items):
    return dict(**{k: sum(v[k] for v in items) for k in ('n', 'wide', 'flat', 'bare', 'na')},
                refused=sum(v['refused'] is True for v in items),
                applicable=sum(v['refused'] is not None for v in items),
                unique=sum(v['solutions'] == 1 and v['refused'] is not None for v in items))


def analysis(rows, groups):
    return {name: totals([profiles(r, boxes, True, kinds)
                          for r, boxes in zip(rows, groups, strict=True)])
            for name, kinds in [('mixed', ('wide', 'flat')), ('wide', ('wide',)),
                                ('flat', ('flat',))]}


def restrict(table, base, preserve):
    def allowed(variants, ref):
        if not preserve:
            return [v['refused'] is False or (v['refused'] is None and variants[ref]['n'] == 0)
                    for v in variants]
        count = variants[ref]['n']
        best = min((v['bare'], -v['wide']) for v in variants if v['n'] == count)
        return [v['n'] == count and (v['bare'], -v['wide']) == best for v in variants]

    return np.array([allowed(row, i) for row, i in zip(table, base, strict=True)])


def runs(rows, pool):
    methods, pairs, labels = problem(rows, pool)
    table = [[profiles(r, v['boxes'], True) for v in choices.values()]
             for r, choices in zip(rows, pool, strict=True)]
    order = np.arange(len(pool[0]))
    result = {}
    for method in ('linear', 'glazing'):
        price = methods[method]
        for weight in (0., .2):
            base = solve_grouped(price, (pairs, labels), (weight, weight), order)
            variants = {'base': base}
            for keep, key in [(True, 'preserve'), (False, 'naive')]:
                adjusted = np.where(restrict(table, base, keep), price, np.inf)
                if not np.all(np.isfinite(adjusted).any(axis=1)):
                    raise ValueError(f'Нет допустимого полного решения {key}')
                variants[key] = solve_grouped(adjusted, (pairs, labels), (weight, weight), order)
            result[f'{method}_{weight}'] = variants
    return result


def main():
    for path in sorted(DATA.iterdir()):
        raw = (path / 'blind-pool.json').read_bytes()
        rows = json.loads((path / 'blind.json').read_text())
        fixed = json.loads((path / 'given-pool.json').read_text())
        given = [r['fixed']['boxes'] for r in fixed]
        if any(r['fixed']['flags'] for r in fixed):
            raise ValueError('Отказ до оформления')
        result = dict(pool_sha=hashlib.sha256(raw).hexdigest(), given=analysis(rows, given),
                      paths=runs(rows, json.loads(raw)))
        (path / 'trim.json').write_text(json.dumps(result, indent=2, allow_nan=False))
        print(path.name, result['given']['mixed'])


if __name__ == '__main__':
    main()
