"""F23. Достижимое число попаданий и цепочки команд для проверки редактором."""
import csv
import hashlib
import json
from itertools import product
from pathlib import Path

from tools.hybrid.fresh import edits
from tools.hybrid.fresh.anchors import paired_targets
from tools.hybrid.fresh.generate import DATA, clearance, vertical
from tools.hybrid.fresh.twins import fixture, schemes

ROOT = DATA.parent / 'edits'
TOLS = (1, 25, 50, 100)
STEPS = (1, 50)
RULES = ('fixed', 'proportional')


def examples():
    for name in ('kit', 'skr', 'lev2', 'lev3'):
        directory = DATA.parent/'lev/cases' if name.startswith('lev') else DATA
        for suffix in ('', '-glazed'):
            path = directory/(name+suffix)
            rows = json.loads((path/'given.json').read_text())
            truth = paired_targets(rows, json.loads((path/'truth.json').read_text()))
            yield path.name, rows, targets(truth, False)
            if name == 'skr':
                yield path.name+'-omit', rows, targets(truth, True)


def targets(truth, omit):
    return [None if omit and t['id'] == 'N2.1' else [t['sill'], t['sill']+t['height']]
            for group in truth for t in group]


def items(rows, aims):
    ids = [(r, j, w) for r in rows for j, w in enumerate(r['windows'], start=1)]
    for (r, j, w), aim in zip(ids, aims, strict=True):
        key = f"{r['side']}{r['level']+1}.{j}"
        target = None if aim is None else tuple(1000*v for v in aim)
        yield edits.Item(key, r['level'], r['side'], 1000*clearance(r, w), target)


def edit(change, fit):
    b, t = change.pair
    return dict(scope=change.scope, id=change.id, low=b/1000, high=t/1000, fit=fit)


def inspect(objects, initial, setting):
    rule, grid, depth = setting
    curve = edits.solve(objects, initial, grid, depth)
    points = {}
    for budget, (value, trail) in curve.items():
        if len(trail) != budget:
            raise ValueError('Несогласованный бюджет')
        points[budget] = dict(hits=value, changes=[edit(c, grid.fit) for c in trail])
    return dict(rule=rule, tol=grid.tol, step=grid.step, depth=depth, points=points)


def hits(trial, limit):
    return max(v['hits'] for k, v in trial['points'].items() if k <= limit)


def monotone(trials):
    for (rule, grid, depth), attempt in trials.items():
        wider = edits.Grid(next((t for t in TOLS if t > grid.tol), grid.tol), grid.step, grid.fit)
        settings = [(grid, depth+1), (wider, depth), (edits.Grid(grid.tol, 1, grid.fit), depth)]
        for other, d in settings:
            if (rule, other, d) not in trials:
                continue
            relaxed = trials[rule, other, d]
            if any(hits(relaxed, k) < v['hits'] for k, v in attempt['points'].items()):
                raise ValueError('Более свободные правки ухудшили минимум')


def benchmark(key, rows, aims, kind="plans"):
    synthetic = kind == "twins"
    objects = list(items(rows, aims))
    settings = product(('fixed',) if synthetic else RULES, TOLS, (1,) if synthetic else STEPS)
    trials = {}
    pitch, = {r['pitch'] for r in rows}
    for rule, tol, step in settings:
        base = vertical({}, pitch, rule)
        initial = tuple(round(v*1000, 7) for v in (base['sill'], base['sill']+base['height']))
        for depth in (1, 2, 3, 4):
            config = rule, edits.Grid(tol, step, kind == "projected"), depth
            trials[config] = inspect(objects, initial, config)
    monotone(trials)
    return dict(key=key, inputs=rows, aims=aims, trials=list(trials.values()))


def summary(data, attempt):
    n = sum(p is not None for p in data['aims'])
    limit = max(attempt['points'])
    first = {k: v for k, v in attempt.items() if k != 'points'}
    budgets = {f'h{k}': hits(attempt, k) for k in range(4)}
    return dict(key=data['key'], **first, n=n, **budgets, best=hits(attempt, limit), edits=limit)


def write(stem, cases):
    path = ROOT/(stem+'.jsonl')
    report = Path('docs/hybrid')/('edits-'+stem+'.tsv')
    with path.open('w') as stream, report.open('w') as output:
        writer = None
        for data in cases:
            stream.write(json.dumps(data, separators=(',', ':'), allow_nan=False)+'\n')
            for trial in data['trials']:
                row = summary(data, trial)
                if writer is None:
                    writer = csv.DictWriter(output, fieldnames=row,
                                            delimiter='\t', lineterminator='\n')
                    writer.writeheader()
                writer.writerow(row)
    print(path, hashlib.sha256(path.read_bytes()).hexdigest(), flush=True)


def controls():
    for index in range(24):
        rows = fixture(index)
        for key, pairs in schemes(rows).items():
            yield benchmark(f'{index:02}-{key}', rows, pairs, "twins")


if __name__ == '__main__':
    ROOT.mkdir(exist_ok=True, parents=True)
    write('plans', (benchmark(*args) for args in examples()))
    write('twins', controls())
