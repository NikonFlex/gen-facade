"""F13. Сравнение готовых списков с чертежами без оптимизации по результату."""
import csv
import json
from math import comb
from pathlib import Path
from statistics import mean

from tools.hybrid.fresh.format_scores import evaluate_pool, optimize
from tools.hybrid.fresh.formats import inputs
from tools.hybrid.fresh.measure import f1
from tools.hybrid.fresh.shortlist import BUDGETS, checked

TABLE = Path('docs/hybrid/shortlist.tsv')


def expected(values, budget):
    if not values or budget < 1:
        raise ValueError('Нужны непустые списки и положительный бюджет')
    b = min(len(values), budget)
    ways = comb(len(values), b)
    return sum(v*comb(j, b-1) for j, v in enumerate(sorted(values)))/ways


def score(rows, path, total):
    parts = [row[i] for row, i in zip(rows, path, strict=True)]
    n, tp = map(sum, zip(*parts, strict=True))
    return dict(n=n, tp=tp, f1=f1(n, tp, total))


def ceilings(rows, paths, total):
    support = [sorted(set(ids)) for ids in zip(*paths, strict=True)]
    all_ids = [list(range(len(row))) for row in rows]
    best = max(score(rows, path, total)['f1'] for path in paths)
    partial = optimize(rows, support, total)['f1']
    full = optimize(rows, all_ids, total)['f1']
    if not best <= partial <= full:
        raise ValueError('Нарушена вложенность потолков')
    return dict(full=best, same_rows=partial, all_rows=full)


def method_table(data, values, budget):
    result = {}
    for method, ids in data['choices'].items():
        selected = ids[:budget]
        scores = [values[i] for i in selected]
        result[method] = dict(best=max(scores), mean=mean(scores), first=scores[0],
                              id=selected[scores.index(max(scores))],
                              loss=data['loss'][method][BUDGETS.index(budget)])
    return dict(size=min(len(values), budget), random_best=expected(values, budget),
                random_mean=mean(values), methods=result)


def evaluate(rows, data, total):
    paths = data['houses']
    details = [score(rows, path, total) for path in paths]
    values = [d['f1'] for d in details]
    bounds = ceilings(rows, paths, total)
    return dict(**bounds, grid=score(rows, data['grid'], total)['f1'],
                winner=values.index(max(values)), details=details,
                budgets={b: method_table(data, values, b) for b in BUDGETS})


def assess(path):
    groups, data, fingerprint = checked(path)
    matrices, _, truth, total = evaluate_pool(path, groups)
    result = {k:evaluate(rows, data, total) for k, rows in matrices.items()}
    saved = json.loads((path/'format-scores.json').read_text())
    if saved['truth'] != truth or saved['sha256'] != data['sha256']:
        raise ValueError('Иная редакция F7')
    for key, record in result.items():
        if record['all_rows'] != saved['scores'][key]['factors']['XWZ']['f1']:
            raise ValueError('Другой потолок F7')
    out = dict(truth=truth, paths=fingerprint, total=total, results=result)
    (path/'shortlist-scores.json').write_text(json.dumps(out, allow_nan=False))
    return data, out


def summary(path, data, report):
    for metric, item in report['results'].items():
        head = dict(house=path.name, metric=metric, n=len(data['houses']),
                    **{k:item[k] for k in ['grid','full','same_rows','all_rows']})
        for limit, result in item['budgets'].items():
            row = dict(head, budget=limit, size=result['size'], random_best=result['random_best'],
                       random_mean=result['random_mean'])
            for k, stats in result['methods'].items():
                row.update({k+'_'+v:stats[v] for v in ['best','mean','loss']})
            yield {k:round(v, 6) if isinstance(v, float) else v for k,v in row.items()}


def main():
    rows, audit = [], {}
    for path in inputs():
        data, report = assess(path)
        fields = ['attempts', 'rejected', 'duplicates', 'empty', 'discarded', 'choices', 'sha256']
        audit[path.name] = dict(paths=report['paths'], truth=report['truth'],
                                blank=[min(data['blank']),max(data['blank'])],
                                **{k:data[k] for k in fields})
        rows.extend(summary(path, data, report))
        print(path.name, len(rows), flush=True)
    with TABLE.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    TABLE.with_suffix('.json').write_text(json.dumps(audit, indent=2)+'\n')


if __name__ == '__main__':
    main()
