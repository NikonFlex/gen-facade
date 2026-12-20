"""F25. Удачные переносы на незапрошенные полости, раздельно по проектам."""
import csv
import json
from itertools import permutations
from statistics import mean

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_plan import BASE, limits
from tools.hybrid.fresh.od_types import verify

KEYS = dict(one=(), row=('level', 'wall'), width=('width',), style=('style',),
            style_width=('style', 'width'), style_level=('style', 'level'),
            style_width_level=('style', 'width', 'level'))


def forced(row, policy):
    return row.get("compound", False) or (
        vocab.STYLE_FIELD in KEYS[policy] and row["style"] is None
    )


def partition(rows, policy):
    result = {}
    for i, row in enumerate(rows):
        if policy == 'one' or forced(row, policy):
            key = ('alone', i)
        else:
            key = tuple(row[k] for k in KEYS[policy])
        result.setdefault(key, []).append(i)
    return list(result.values())


def discrepancy(left, right, metric):
    a, b = left
    x, y = right
    if metric == 'height':
        return abs(b-a-y+x)
    if metric == 'both':
        return max(abs(a-x), abs(b-y))
    raise ValueError(metric)


def counts(actual, groups, metric, tol):
    n = len(actual)
    if any(not g for g in groups) or sorted(sum(groups, [])) != list(range(n)):
        raise ValueError('Группы должны образовать разбиение')
    free = n-len(groups)
    if not free:
        return dict(low=0, high=0, expected=0, rate=None, random=0, worst_mm=None)

    def good(i, j):
        return discrepancy(actual[i], actual[j], metric) <= tol+1.e-6

    choices = [[sum(good(i, j) for j in g if j != i) for i in g] for g in groups]
    expected = sum(map(mean, choices))
    uniform = sum(good(i, j) for i, j in permutations(range(n), 2))/(n*(n-1))
    worst = max(discrepancy(actual[i], actual[j], metric)
                for g in groups for i, j in permutations(g, 2))
    return dict(low=sum(map(min, choices)), high=sum(map(max, choices)),
                expected=expected, rate=expected/free, random=free*uniform, worst_mm=worst)


def compare(inputs, marks, policy):
    free = [i for i, r in enumerate(inputs) if not forced(r, policy)]
    groups = partition([inputs[i] for i in free], policy)
    actual = [marks[i] for i in free]
    n = len(inputs)
    skipped = len(free)-len(groups)
    info = dict(method=policy, n=n, forced=n-len(free), queries=n-skipped, transferred=skipped)
    for tol in (1, 25, 100):
        for metric in ('height', 'both'):
            score = counts(actual, groups, metric, tol)
            yield dict(**info, tol=tol, metric=metric, **score)


def samples(record, coverage):
    base = DIR/record['id']
    data, labels = [json.loads(base.with_suffix(f'.{s}.json').read_text())
                    for s in ('types', 'levels')]
    verify(labels, data)
    if not data['source'] == labels['source'] == coverage['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    marks = limits(labels['rows'], 'level_z')
    visible = data['plane']
    indices = [i for i, (a, b) in enumerate(marks) if a < BASE < b]
    control = coverage['parts'][str(BASE)]
    if indices != visible or len(visible) != control['visible'] or len(marks) != control['total']:
        raise ValueError('Отличие от среза F15')
    if len(data['inputs']) != len(marks):
        raise ValueError('Нарушена связь полостей с отметками')
    for section, ids in [('all', range(len(marks))), ('plane', visible)]:
        rows = [data['inputs'][i] for i in ids]
        targets = [(1000*marks[i][0], 1000*marks[i][1]) for i in ids]
        yield section, rows, targets


def inspect(record, coverage):
    for section, rows, targets in samples(record, coverage):
        for method in KEYS:
            for row in compare(rows, targets, method):
                yield dict(project=record['id'], section=section, **row)


def main():
    coverage = json.loads(REGISTER.with_name('opening-given.json').read_text())
    with REGISTER.with_name('opening-types.tsv').open('w') as stream:
        writer = None
        for record in projects():
            for row in inspect(record, coverage[record['id']]):
                if writer is None:
                    writer = csv.DictWriter(stream, row.keys(), delimiter='\t', lineterminator='\n')
                    writer.writeheader()
                values = {k: round(v, 6) if isinstance(v, float) else v
                                 for k, v in row.items()}
                writer.writerow({k: '-' if v is None else v for k, v in values.items()})


if __name__ == '__main__':
    main()
