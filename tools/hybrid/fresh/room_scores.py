"""Оценка предложений и контрпримеры к правилам по ролям помещений KIT."""
import json
from collections import Counter
from statistics import mean

from tools.hybrid.fresh.generate import interval
from tools.hybrid.fresh.measure import evaluate, f1
from tools.hybrid.fresh.rooms import PATH, adjacent


def contact(box, spans):
    x, y = interval(box)
    if any(x + .001 >= a and y - .001 <= b for a, b, _ in spans):
        return 'full'
    neighbors = set(adjacent(box, spans))
    if len(neighbors) > 1:
        return 'split'
    return 'partial' if neighbors else 'none'


def score(proposals, sections, targets):
    n, total = sum(map(len, proposals)), sum(map(len, targets))
    hits = Counter(contact(box, spans) for group, spans in zip(proposals, sections, strict=True)
                   for box in group)
    result = dict(n=n, contact=hits)
    for k in ('x50', 'x75', 'mask50', 'mask75'):
        tp = sum(evaluate(boxes, group, k)[1]
                 for boxes, group in zip(proposals, targets, strict=True))
        result[k] = f1(n, tp, total)
    return result


def error(truth, labels, elevated):
    errors = []
    for item, name in zip(truth, labels, strict=True):
        low = .9 + .15 * (name in elevated)
        errors.extend([abs(low - item['sill']), abs(low + 1.2 - item['sill'] - item['height'])])
    return round(mean(errors) * 1000, 3)


def roles(assignments, targets):
    result = {}
    truth = [o for group in targets for o in group]
    for key, elevated in [('fixed', ()), ('bath', ('Bad',)), ('kitchen', ('Küche',)),
                          ('both', ('Küche', 'Bad'))]:
        values = [error(truth, labels, elevated) for labels in assignments]
        result[key] = dict(actual=values[0], min=min(values), max=max(values),
                           mean=mean(values), no_worse=sum(x <= values[0] for x in values))
    return result


def main():
    context = json.loads((PATH / 'context.json').read_text())
    rows = json.loads((PATH / 'blind.json').read_text())
    truth = json.loads((PATH / 'truth.json').read_text())
    targets = [sorted([o for o in truth if o['level'] == r['level'] and o['side'] == r['side']],
                      key=lambda x: x['offset']) for r in rows]
    metrics = {k: score(v, context['probes']['0.35'], targets) for k, v in context['free'].items()}
    report = dict(geometry=metrics, roles=roles(context['roles'], targets))
    for k in ('wall_0', 'rooms_0', 'move_2301_0', 'wall_1', 'rooms_1', 'move_2301_1'):
        print(k, metrics[k])
    for suffix in ('_0', '_1'):
        control = [v['mask50'] for k, v in metrics.items()
                   if k.startswith('move_') and '0123' not in k and k.endswith(suffix)]
        print(suffix, 'permutations min/mean/max', min(control), mean(control), max(control))
    print(report['roles'])
    (PATH / 'room-scores.json').write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
