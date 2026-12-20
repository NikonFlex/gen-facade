"""F7b. Проверить достижимое качество после сокращения числа вариантов."""
import csv
import json
from statistics import mean

from tools.hybrid.fresh.format_scores import combination, evaluate_pool, read
from tools.hybrid.fresh.formats import digest, inputs
from tools.hybrid.fresh.generate import DATA


def retained(choices, name):
    return sum(len(set(row['base']['all']) & set(row[name]['all'])) - 1 for row in choices)


def score(matrix, choices, previous, total):
    entries = {}
    for key in choices[0]:
        rows = [r[key] for r in choices]
        data = combination(matrix, rows, total)
        if key == 'base' and data['f1'] != previous['factors']['']['f1']:
            raise ValueError('Изменились результаты F3')
        if key.startswith('uniform_'):
            if data['f1'] != previous['samples'][int(key.split('_')[1])]['f1']:
                raise ValueError('Изменились подвыборки F7')
        if data['f1'] > previous['factors']['XWZ']['f1']:
            raise ValueError('Недостижимая оценка')
        entries[key] = dict(data, retained=retained(choices, key))
    return entries


def report(path):
    groups, checksum = read(path)
    raw = (path / 'diversity.json').read_bytes()
    selection = json.loads(raw)
    previous = json.loads((path / 'format-scores.json').read_text())
    matrix, _, truth, total = evaluate_pool(path, groups)
    if (selection['formats'] != checksum or previous['sha256'] != checksum
            or previous['truth'] != truth):
        raise ValueError('Входные данные поменялись')
    scores = {k: score(data, selection['choices'], previous['scores'][k], total)
              for k, data in matrix.items()}
    result = dict(sha256=digest(raw), truth=truth, scores=scores)
    (path / 'diversity-scores.json').write_text(json.dumps(result, allow_nan=False))
    return scores


def aggregate(house, metric, scores):
    for method in ('base', 'far', 'far_rev', 'half', 'half_rev', 'random', 'uniform'):
        entries = [v for k, v in scores.items() if k == method or k.startswith(method + '_')
                   and k.split('_')[-1].isdigit()]
        oracle = [v['f1'] for v in entries]
        output = dict(house=house, metric=metric, method=method, runs=len(entries),
                      retained=mean(v['retained'] for v in entries),
                      slots=scores['base']['retained'],
                      low=min(oracle), ceiling=mean(oracle), high=max(oracle))
        for criterion in ('linear', 'glazing'):
            output[criterion] = mean(v[criterion]['mean'] for v in entries)
        yield {key: round(v, 6) if isinstance(v, float) else v for key, v in output.items()}


def main():
    rows = []
    for path in inputs():
        data = report(path)
        for key, values in data.items():
            rows.extend(aggregate(path.name, key, values))
        print(path.name, *(round(row['ceiling'], 3)
                           for row in aggregate(path.name, 'mask50', data['mask50'])), flush=True)
    with (DATA.parent / 'diversity.tsv').open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    main()
