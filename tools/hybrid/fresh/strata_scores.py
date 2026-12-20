"""F13b. Точное ожидание максимума при одном независимом выборе на класс."""
import csv
import json
from bisect import bisect_right
from math import prod
from pathlib import Path
from statistics import mean

from tools.hybrid.fresh.formats import digest, inputs
from tools.hybrid.fresh.shortlist_classes import partition
from tools.hybrid.fresh.shortlist_scores import expected

TABLE = Path('docs/hybrid/strata.tsv')


def distribution(values, groups):
    samples = [sorted(values[i] for i in g) for g in groups if g]
    count = prod(map(len, samples))
    result = previous = 0
    for v in sorted(set(x for row in samples for x in row)):
        cumulative = prod(bisect_right(row, v) for row in samples)
        result += (cumulative-previous)*v
        previous = cumulative
    return dict(expected=result/count, ties=count, lo=max(r[0] for r in samples),
                hi=max(r[-1] for r in samples), average=mean(map(mean, samples)))


def analyze(details, split, baseline):
    values = [d['f1'] for d in details]
    stats = distribution(values, split['medoids'])
    k = sum(map(bool,split['groups']))
    control = [distribution(values, g)['expected'] for g in split['shuffled']]
    return dict(**stats, k=k, uniform=expected(values,k),
                within=distribution(values, split['groups'])['expected'],
                cover=max(values[i] for i in baseline[:k]),
                shuffle=mean(control), minimum=min(control), maximum=max(control))


def load(path):
    data = json.loads((path/'strata.json').read_text())
    if data != json.loads(json.dumps(partition(path))):
        raise ValueError('Подмена разбиения')
    scores = json.loads((path/'shortlist-scores.json').read_text())
    if (scores['paths'] != data['shortlist'] or
            scores['truth'] != digest((path/'truth.json').read_bytes())):
        raise ValueError('Другие варианты или ответы')
    cover = json.loads((path/'shortlist.json').read_text())['choices']['cover']
    return data, scores['results'], cover


def main():
    report = []
    audit = {}
    for path in inputs():
        data, results, cover = load(path)
        fields = {}
        for label, split in data['splits'].items():
            fields[label] = dict(counts=list(map(len,split['groups'])), medoids=split['medoids'])
            for metric, scores in results.items():
                summary = analyze(scores['details'],split,cover)
                numeric = {k:round(v, 6) for k,v in summary.items()}
                report.append(dict(house=path.name,metric=metric,variable=label,**numeric))
        audit[path.name] = dict(strata=digest((path/'strata.json').read_bytes()), **fields)
    with TABLE.open('w') as stream:
        writer = csv.DictWriter(stream, fieldnames=report[0], delimiter='\t', lineterminator='\n')
        writer.writeheader()
        writer.writerows(report)
    TABLE.with_suffix('.json').write_text(json.dumps(audit,indent=2)+'\n')


if __name__ == '__main__':
    main()
