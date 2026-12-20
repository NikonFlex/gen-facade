"""F25b. Ограничения совместного наблюдения и контроль внутри одинаковой ширины."""
import json
from collections import defaultdict
from itertools import combinations

from tools.hybrid.fresh import type_scores, vocab


def visibility(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    if hi <= lo:
        return 'never'
    return 'plane' if lo < 1000*type_scores.BASE < hi else 'other'


def conditioned(rows, marks, method):
    bins = defaultdict(list)
    for i, row in enumerate(rows):
        if not type_scores.forced(row, method):
            bins[row['width'], row['level'] if method == 'style_level' else None].append(i)
    for group in type_scores.partition(rows, method):
        if len({rows[i]['width'] for i in group}) != 1:
            raise ValueError('Невозможно сохранить единую ширину в этой группе')
    control = 0
    for ids in bins.values():
        sub = next(
            x
            for x in type_scores.compare([rows[i] for i in ids], [marks[i] for i in ids], method)
            if x["tol"] == 25 and x["metric"] == "both"
        )
        control += sub['random']
    value = next(x for x in type_scores.compare(rows, marks, method)
                 if x['tol'] == 25 and x['metric'] == 'both')
    return dict(queries=value['queries'], transferred=value['transferred'],
                expected=value['expected'], random=round(control, 6))


def analyze(rows, marks, method):
    stats = {k: dict(pairs=0, mismatch=0) for k in ('never', 'other', 'plane')}
    failures = []
    for group in type_scores.partition(rows, method):
        for i, j in combinations(group, 2):
            a, b = marks[i], marks[j]
            key = visibility(a, b)
            stats[key]['pairs'] += 1
            if type_scores.discrepancy(a, b, 'both') > 25+1.e-6:
                stats[key]['mismatch'] += 1
                failures.append(dict(indices=[i, j], style=rows[i]['style'], visible=key,
                                     levels=[rows[x]['level'] for x in (i, j)],
                                     marks_mm=[[round(z, 4) for z in m] for m in (a, b)]))
    return dict(stats=stats, failures=failures, conditioned=conditioned(rows, marks, method))


def main():
    coverage = json.loads(type_scores.REGISTER.with_name('opening-given.json').read_text())
    output = {}
    for record in type_scores.projects():
        key = record['id']
        (section, rows, marks), (_, visible, targets) = type_scores.samples(record, coverage[key])
        if section != vocab.ALL_SIDES:
            raise ValueError('Ожидался полный набор')
        output[key] = {}
        for method in ('style', 'style_level'):
            result = analyze(rows, marks, method)
            subset = analyze(visible, targets, method)
            if result['stats']['plane'] != subset['stats']['plane']:
                raise ValueError('Не совпали пары со срезом F15')
            result['plane_conditioned'] = subset['conditioned']
            output[key][method] = result
            print(key, method, result['stats'], result['conditioned'], subset['conditioned'])
    type_scores.REGISTER.with_name("opening-type-pairs.json").write_text(
        json.dumps(output, indent=2) + "\n"
    )


if __name__ == '__main__':
    main()
