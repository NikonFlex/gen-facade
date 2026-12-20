"""F23b. Контроль подрезки, в том числе ниже начальной отметки редактора."""
import json

from tools.hybrid.fresh import edits as e
from tools.hybrid.fresh.edit_budget import ROOT, benchmark, examples, inspect, items, write


def dominates(first, second):
    if first['key'] != second['key'] or first['aims'] != second['aims']:
        raise ValueError('Разные цели')
    for a, b in zip(first['trials'], second['trials'], strict=True):
        if any(a[k] != b[k] for k in ('rule', 'tol', 'step', 'depth')):
            raise ValueError('Разные настройки')
        for budget, point in a['points'].items():
            if max(v['hits'] for k, v in b['points'].items() if k <= int(budget)) < point['hits']:
                raise ValueError('Подрезка ухудшила достижимый результат')


def projected():
    previous = (ROOT/'plans.jsonl').read_text().splitlines()
    for line, args in zip(previous, examples(), strict=True):
        data = benchmark(*args, kind='projected')
        dominates(json.loads(line), data)
        yield data


def gable(edge):
    rows = []
    for side in 'SENW':
        gable = side in 'EW'
        windows = [dict(offset=x, width=1.) for x in (.9, 4., 7.1)] if gable else []
        doors = [dict(offset=5., width=1., role='door')] if side == 'E' else []
        rows.append(dict(side=side, level=0, length=8. if gable else 10., pitch=3.,
                         windows=windows, doors=doors, edge=edge, peak=3.6 if gable else edge))
    cap = edge+.1*(3.6-edge)
    aims = [(min(1.5, cap-.3), cap), (1.5, 2.5), (min(1.5, cap-.3), cap)]*2
    return rows, aims


def checks(edge):
    rows, aims = gable(edge)
    objects = list(items(rows, aims))
    cases = []
    for fit in (False, True):
        for tol in (1, 25):
            if not fit and min(o.cap for o in objects) < 2100:
                continue
            trial = inspect(objects, (900, 2100), ('fixed', e.Grid(tol, 1, fit), 4))
            cases.append(dict(fit=fit, **trial))
    return dict(edge=edge, inputs=rows, aims=aims, trials=cases)


if __name__ == '__main__':
    write('projected', projected())
    (ROOT/'slopes.json').write_text(json.dumps([checks(h) for h in (2.1, 1.4)]))
