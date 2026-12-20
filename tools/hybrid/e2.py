"""E2. Восемь генераторов осей с общей геометрией gf#717."""
import json
from collections import Counter

from genfacade import baselines, config
from genfacade.schema import ElementClass, Mode, OpeningKind
from genfacade.train import tokens
from tools import dev_axes, dev_measure
from tools.hybrid.core import P
from tools.hybrid.data import labels, load
from tools.hybrid.e1 import OUT, f1, totals

NAMES = ('grid', 'sparse', 'dense', 'left', 'right', 'pairs', 'compact', 'stagger')


def axes(length, level, name):
    n = max(1, int(length / P['pitch'] + 0.5))
    n = max(1, n + int(name == 'dense') - int(name == 'sparse'))
    step = length / n
    centers = [(i + 0.5) * step for i in range(n)]
    delta = P['phase'] * step
    if name == 'pairs':
        return [x if i == n - 1 and n % 2 else x + (-1)**i * delta
                for i, x in enumerate(centers)]
    if name == 'compact':
        return [x + P['phase'] * (length / 2 - x) for x in centers]
    shift = {'left': -1, 'right': 1, 'stagger': (-1)**level}.get(name, 0)
    return [x + shift * delta for x in centers]


def fill(wall, spec, name):
    if any(e.cls == ElementClass.WINDOW for e in wall.elements):
        raise ValueError('Окна в скрытом входе')
    wall.zones[0].shape = wall.silhouette
    for level in range(1, spec.floors + 1):
        area = dev_axes._area(wall, level, spec, True)
        length = wall.side.length_m
        seed = dev_axes._regular(length, level, spec)[0]
        for i, x in enumerate(axes(length, level, name)):
            e = seed.model_copy(update={'id': f'axis_{level}_{i}', 'x_m': x - seed.w_m / 2})
            if dev_axes._legal(wall, area, False, e):
                wall.elements.append(e)


def generate(plan, name):
    if name == 'grid':
        return dev_axes.grid(plan, Mode.BLIND)
    sheet = plan.model_copy(deep=True)
    for wall in sheet.facades:
        fill(wall, sheet.spec, name)
    return sheet


def blind(sheet, cfg):
    walls = tokens.bare(tokens.given_sides(sheet, Mode.BLIND))
    if any(o.kind == OpeningKind.WINDOW for f in walls.facades for o in f.side.openings):
        raise ValueError('Скрытые окна попали в план')
    return walls, baselines.genplan(walls, cfg)


def counts(score):
    return tuple(score[k] for k in ('tp', 'fp', 'fn'))


def best(scores, valid):
    allowed = [k for k, s in scores.items() if not valid or s['passed']]
    return max(allowed, key=lambda k: f1(counts(scores[k])) or 0, default=None)


def coordinates(sheet):
    return {f'{i}/{j}': sorted(boxes) for (i, j), boxes in labels(sheet, False).items()}


def evaluate(home, cfg):
    walls, plan = blind(home.sheet, cfg)
    task = dev_measure.task(walls, Mode.BLIND)
    variants = {k: generate(plan, k) for k in NAMES}
    scores = {k: dev_measure.score(home.sheet, v, task) for k, v in variants.items()}
    truth = labels(home.sheet, False)
    total = sum(map(len, truth.values()))
    missing = sum(len(v) for (_, f), v in truth.items() if f > walls.spec.floors)
    if any(s['tp'] + s['fn'] != total for s in scores.values()):
        raise ValueError(home.id)
    by_name = {k: coordinates(v) for k, v in variants.items()}
    return dict(id=home.id, total=total, missing=missing, scores=scores, variants=by_name,
                truth=coordinates(home.sheet), oracle=best(scores, False),
                valid_oracle=best(scores, True), sides=len(walls.facades))


def selected(record, method):
    key = record.get(method, method)
    if key is None:
        return dict(tp=0, fp=0, fn=record['total'], passed=False, refused=True)
    return record['scores'][key]


def summarize(records, method):
    scores = [selected(r, method) for r in records]
    cells = totals([counts(s) for s in scores])
    return dict(counts=cells, f1=f1(cells), passed=sum(s['passed'] for s in scores),
                refused=sum(s['refused'] for s in scores), windows=sum(cells[:2]))


def main():
    homes, _, hashes = load()
    cfg = config.load()
    records = [evaluate(h, cfg) for h in homes]
    methods = (*NAMES, 'oracle', 'valid_oracle')
    metrics = {k: summarize(records, k) for k in methods}
    data = dict(hashes=hashes, metrics=metrics, missing=sum(r['missing'] for r in records),
                missing_homes=sum(r['missing'] > 0 for r in records),
                wins=Counter(r['oracle'] for r in records))
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / 'e2-rows.json').write_text(json.dumps(records, allow_nan=False))
    (OUT / 'e2.json').write_text(json.dumps(data, indent=2))
    print({k: v for k, v in data.items() if k != 'hashes'})


if __name__ == '__main__':
    main()
