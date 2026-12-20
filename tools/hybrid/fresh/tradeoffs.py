"""D10. Конечный пул и минимакс по заданной сетке предпочтений."""
import json
from itertools import combinations, islice, product
from pathlib import Path

import numpy

from tools.hybrid.fresh.alternatives import CONFIG, VIEW
from tools.hybrid.fresh.factorial import COUNT, HOUSES, STEP, build
from tools.hybrid.fresh.spacing import (
    REQUEST,
    gaps,
    minimum,
    place,
    required,
    solve,
    strips,
    validate,
)

LIMIT = 400
TRAIN = 4
HOLD = 7


def frontier(values):
    # Лексикографически более поздняя строка не может улучшить все предыдущие.
    kept = []
    for v in sorted(set(values)):
        if not any(all(a <= b for a, b in zip(u, v, strict=True)) for u in kept):
            kept.append(v)
    return kept


def priorities(size, units):
    if size == 1:
        return [(units,)]
    return [(v, *tail) for v in range(units+1) for tail in priorities(size-1, units-v)]


def select(losses, n, average=False):
    """Точный перебор по частям. Ничья — среднее, затем лексикографический порядок."""
    stream = combinations(range(len(losses)), min(n, len(losses)))
    best = None
    while group := list(islice(stream, 2048)):
        value = losses[numpy.array(group)].min(axis=1)
        high, total = value.max(axis=1), value.sum(axis=1)
        if average:
            high, total = total, high
        i = int(numpy.lexsort((total, high))[0])
        key = (high[i], total[i], group[i])
        if best is None or key < best:
            best = key
    return best[2]


def half(s, step):
    for delta in product(range(-LIMIT, LIMIT+1, step), repeat=len(s.axes)):
        axes = tuple(x+d for x, d in zip(s.axes, delta, strict=True))
        space = min(gaps(s, axes))
        if space >= REQUEST:
            yield axes, space, max(map(abs, delta))


def additions(sides):
    result = {}
    for gap in (REQUEST, min(solve(s, LIMIT)[0] for s in sides)):
        cost = required(sides, gap)
        if cost is not None and cost <= LIMIT and gap >= REQUEST:
            axes = tuple(place(s, cost, gap) for s in sides)
            result[axes] = cost, -minimum(sides, axes)
    return result


def pooled(house, sides, step):
    # Все критерии, кроме зеркальности, берут худшую из двух половин.
    parts = [list(half(s, step)) for s in sides]
    count = len(parts[0])*len(parts[1])
    extras = additions(sides)
    for axes in list(extras):
        if all(a in {row[0] for row in rows} for a, rows in zip(axes, parts, strict=True)):
            del extras[axes]
    unique = {vector(house, a, cost): a for a, cost in sorted(extras.items(), reverse=True)}
    if count:
        combine(house, parts, unique)
    return unique, count, count+len(extras)


def combine(house, parts, unique):
    left, right = parts
    axes = numpy.array([a for a, _, _ in right])
    scores = numpy.array([vector(house, (a, a), (m, -g)) for a, g, m in right])
    for a, g, m in left:
        rows = numpy.maximum(scores, vector(house, (a, a), (m, -g)))
        rows[:, 2] = numpy.abs(axes-a).max(axis=1)
        keep = numpy.ones(len(rows), dtype=bool)
        # Отсев только при строгом доминировании, ничьи сохраняем до выбора осей.
        for point in unique:
            keep &= (rows < point).any(1) | (rows == point).all(1)
        for i in numpy.flatnonzero(keep):
            key = tuple(rows[i].tolist())
            pair = a, right[i][0]
            unique[key] = min(pair, unique.get(key, pair))
        if keep.any():
            retained = {k: unique[k] for k in frontier(unique)}
            unique.clear()
            unique.update(retained)


def vector(house, axes, penalties):
    left, right = axes
    radius = house['zone'][1]//2
    mirror = max(abs(a-b) for a, b in zip(left, right, strict=True))
    rhythm = max(abs(x-y-STEP) for side in axes
                 for x, y in zip(side, (-radius, *side[:-1]), strict=True))
    row = (*penalties, mirror, rhythm)
    if len(house['rows']) == 4:
        return row
    upper = max(abs(x+radius-i*STEP) for side in axes for i, x in enumerate(side, 1))
    return (*row, upper)


def regret(points, weights, nonlinear=False):
    if nonlinear:
        score = (points[:, None, :]*weights[None, :, :]).max(2)
    else:
        score = points@weights.T
    return score-score.min(0)


def with_default(train, first):
    # Для двух оставшихся мест отсчёт потери уже ограничен первым вариантом.
    others = [i for i in range(len(train)) if i != first]
    if not others:
        return [first]
    chosen = select(numpy.minimum(train[others], train[first]), 2)
    return [first, *(others[i] for i in chosen)]


def evaluate(points):
    values = numpy.array(points)
    values -= values.min(0)
    size = values.shape[1]
    train = regret(values, numpy.array(priorities(size, TRAIN)))
    extra = numpy.array([w for w in priorities(size, HOLD) if max(w) != HOLD])
    equal = numpy.argsort(values.sum(1), kind='stable')
    tables = [train, regret(values, extra), regret(values, extra, True)]
    results = {}
    for n in (1, 3):
        methods = [('equal', equal[:n]), ('robust', select(train, n)),
                   ('average', select(train, n, True))]
        if n == 3:
            methods.append(('default', with_default(train, equal[0])))
        for label, ids in methods:
            ids = list(map(int, ids))
            scores = [float(t[ids].min(0).max())/d
                      for t, d in zip(tables, (TRAIN, HOLD, HOLD), strict=True)]
            mean = float(tables[1][ids].min(0).mean())/HOLD
            results[label+str(n)] = dict(ids=ids, worst=scores, mean=mean)
    return results


def profile(index, code, step):
    house = build(index, code)
    sides = strips(house)
    unique, grid, count = pooled(house, sides, step)
    record = dict(index=index, code=code, grid=grid, count=count)
    if not count:
        return record
    points = frontier(unique)
    layouts = [unique[key] for key in points]
    for key, axes in zip(points, layouts, strict=True):
        upper = validate(index, code, axes)
        if upper is not None and upper != key[-1]:
            raise ValueError('Оси расходятся с геометрией')
    return dict(**record, points=points, layouts=layouts, methods=evaluate(points))


def run(step):
    return [profile(i, code, step) for i in range(len(HOUSES)) for code in range(COUNT//2)]


def summarize(rows):
    valid = [r for r in rows if r['count']]
    counts = [len(v['points']) for v in valid]
    pool = dict(valid=len(valid), grid_empty=sum(not r['grid'] for r in rows),
                range=[min(counts), max(counts)], over_three=sum(x > 3 for x in counts))
    for label in valid[0]['methods']:
        ratings = [r['methods'][label] for r in valid]
        measures = [m['worst']+[m['mean']] for m in ratings]
        pool[label] = numpy.mean(measures, axis=0).round(2).tolist()
    return pool


def compare(rows):
    result = summarize(rows)
    wide = [r for r in rows if len(r.get('points', [])) > 3]
    result['wide'] = summarize(wide)
    for baseline in ('equal3', 'average3'):
        delta = numpy.array([numpy.subtract(r['methods']['robust3']['worst'],
                                      r['methods'][baseline]['worst']) for r in wide])
        result[baseline+'_comparison'] = dict(better=(delta < 0).sum(0).tolist(),
                                              worse=(delta > 0).sum(0).tolist())
    return result


def cross_grid(coarse, fine):
    # Оцениваем уже выбранные варианты, без перевыбора на мелкой сетке.
    samples = []
    for src, dst in zip(coarse, fine, strict=True):
        if not src['count']:
            continue
        union = numpy.array(src['points']+dst['points'])
        union -= union.min(0)
        weights = numpy.array([w for w in priorities(union.shape[1], HOLD) if max(w) != HOLD])
        costs = regret(union, weights)
        samples.append({k: float(costs[v['ids']].min(0).max())/HOLD
                        for k, v in src['methods'].items()})
    return {k: round(float(numpy.mean([r[k] for r in samples])), 2) for k in samples[0]}


def viewer(rows):
    source = Path(__file__).with_name('factorial.html').read_text()
    head, rest = source.split('<div id="app">')
    code = rest.split('<script>', 1)[1].split('function pair(', 1)[0]
    houses = [build(v['index'], v['code']) for v in rows]
    code = code.replace('/*HOUSES*/', json.dumps(houses))
    code = code.replace('/*COLORS*/', json.dumps(CONFIG['palettes']))
    body = Path(__file__).with_suffix('.html').read_text().replace('/*DATA*/', json.dumps(rows))
    head = head.replace('04 × 32', 'выбор варианта').replace('　/　01', '　/　03')
    path = VIEW.parent/'handout'/'choice.html'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head+'<script>'+code+'</script>'+body+'</main></html>')


def imperfect(rows):
    # Проверяем риск, если человек иногда выбирает наугад среди показанных.
    errors = (0, .25, .5, 1)
    summary = {}
    for r in rows:
        if len(r.get('points', [])) <= 3:
            continue
        p = numpy.array(r['points'])
        w = [v for v in priorities(p.shape[1], HOLD) if max(v) != HOLD]
        losses = regret(p, numpy.array(w))/HOLD
        for label, method in r['methods'].items():
            subset = losses[method['ids']]
            best, random = subset.min(0).mean(), subset.mean()
            values = [(1-e)*best+e*random for e in errors]
            summary.setdefault(label, []).append(values)
    return {k: numpy.mean(v, axis=0).round(2).tolist() for k, v in summary.items()}


def main():
    coarse, fine = run(100), run(50)
    report = dict(coarse=compare(coarse), fine=compare(fine), transfer=cross_grid(coarse, fine))
    report.update(noise100=imperfect(coarse), noise50=imperfect(fine))
    viewer(coarse)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
