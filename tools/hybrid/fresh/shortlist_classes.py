"""F13b. Одно предложение на класс геометрии, классы задаются до раскрытия целей."""
import json
from statistics import median

import numpy

from tools.hybrid.fresh.formats import PARAMS, inputs
from tools.hybrid.fresh.shortlist import EPS, checked, matrix

LIMITS = dict(height=(.35,.60), shape=(.8,1.25), width=(1.,1.5))


def features(rows, variants, path):
    pairs = [(r['pitch'], b) for r, group, i in zip(rows, variants, path, strict=True)
             for b in group[i]]
    return [median(b['height']/pitch for pitch,b in pairs),
            median(b['width']/b['height'] for _,b in pairs),
            median(b['width'] for _,b in pairs)]


def buckets(values):
    result = {}
    for j,(key,(lo,hi)) in enumerate(LIMITS.items()):
        bins = [[],[],[]]
        for i, row in enumerate(values):
            index = 0 if row[j]<lo-EPS else 2 if row[j]>hi+EPS else 1
            bins[index].append(i)
        result[key] = bins
    return result


def medoids(m, indices):
    if not indices:
        return []
    average = m[numpy.ix_(indices,indices)].mean(axis=1)
    return sorted(i for i,v in zip(indices,average,strict=True) if v <= average.min()+EPS)


def select(m, groups):
    chosen = [medoids(m, g) for g in groups]
    rng = numpy.random.default_rng(PARAMS['first_seed'])
    trials = []
    cuts = numpy.cumsum([len(g) for g in groups])[:-1]
    for _ in range(PARAMS['repeats']):
        bins = numpy.split(rng.permutation(len(m)),cuts)
        trials.append([medoids(m, ids.tolist()) for ids in bins])
    return dict(groups=groups, medoids=chosen, shuffled=trials)


def partition(path):
    groups, data, fingerprint = checked(path)
    rows = json.loads((path/'blind.json').read_text())
    options = [[v['boxes'] for v in group['variants']] for group in groups]
    m = matrix(options, data['houses'])
    values = [features(rows, options, p) for p in data['houses']]
    splits = {k:select(m, g) for k,g in buckets(values).items()}
    return dict(shortlist=fingerprint, limits=LIMITS, features=values, splits=splits)


def main():
    for path in inputs():
        data = partition(path)
        (path/'strata.json').write_text(json.dumps(data, allow_nan=False))
        print(path.name, {k:list(map(len,g['groups'])) for k,g in data['splits'].items()})


if __name__ == '__main__':
    main()
