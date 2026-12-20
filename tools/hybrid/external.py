"""E6. Перенос пооконных прогнозов E1 на геометрию двух моделей Field-Viewer."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from genfacade import config
from tools.hybrid.core import Box, P, Row, iou, vertical
from tools.hybrid.data import digest
from tools.hybrid.e1 import OUT, distances

SOURCE = Path('docs/hybrid/ifc')
PROJECTS = [('Lindehof', 36, 2900), ('Hulstveld', 41, 3000)]


def status(item, level, height):
    if int(item['level']) != level:
        return 'other_level'
    if item['external'] != 'True':
        return 'unknown'
    if not 0 <= float(item['z1']) < float(item['z2']) <= height:
        return 'conflict'
    return 'used'


def measure(item, height, ratios):
    w = float(item['W']) / 1000
    row = Row(0, 1, 0, w, 0, height / 1000, ((0, w),), (), ())
    variants = vertical(row, ratios)
    truth = Box(0, float(item['z1']) / 1000, w, (float(item['z2']) - float(item['z1'])) / 1000)
    return {k: (next(distances(variants[k], [truth]))[0], iou(variants[k][0], truth))
            for k in ('genplan', 'constant', 'center')}


def analyze(path, project, ratios):
    name, level, height = project
    ids = defaultdict(list)
    data = {}
    with path.open() as stream:
        for item in csv.DictReader(stream, delimiter='\t'):
            kind = status(item, level, height)
            ids[kind].append(item['id'])
            if kind == 'used':
                data[item['id']] = measure(item, height, ratios)
    stats = {}
    for method in next(iter(data.values())):
        errors, overlaps = zip(*(v[method] for v in data.values()), strict=True)
        stats[method] = dict(cm=mean(errors), loose=sum(i >= P['iou'] for i in overlaps),
                             strict=sum(i >= P['strict'] for i in overlaps))
    return dict(name=name, ids=ids, stats=stats, windows=data, sha256=digest(path))


def main():
    ratios = config.load().baselines.genplan.window
    data = [analyze(SOURCE / f'model.{i}.tsv', p, ratios) for i, p in enumerate(PROJECTS)]
    for study in data:
        print(study['name'], len(study['ids']['used']), study['stats'])
    (OUT / 'external.json').write_text(json.dumps(data, indent=2))


if __name__ == '__main__':
    main()
