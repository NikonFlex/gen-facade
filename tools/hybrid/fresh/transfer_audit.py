"""Разбор отказов, геометрического потолка и зависимости подсказки от стороны и этажа."""
import json
from collections import defaultdict
from statistics import mean

from tools.hybrid.fresh.anchors import max_iou, omit, paired_targets, summarize, trials
from tools.hybrid.fresh.generate import DATA

GROUPS = ('same_side_same_level', 'same_side_other_level', 'other_side_same_level',
          'other_side_other_level', 'overall')


def format_ceiling(pool, targets):
    if any('contour' in o for o in targets):
        raise ValueError('Только прямоугольные цели')
    formats = {(b['width'], b['height']) for row in pool for v in row.values() for b in v['raw']}
    options = [dict(width=w, height=h) for w, h in sorted(formats)]
    limits = [dict(id=o['id'], best=round(max(max_iou(b, o) for b in options), 10))
              for o in targets]
    return dict(formats=options, limits=limits,
                possible50=sum(item['best'] >= .5 for item in limits),
                possible75=sum(item['best'] >= .75 for item in limits))


def summary(pairs):
    raw = [value for value, _ in pairs]
    kept = [value for value, ok in pairs if ok]
    return dict(n=len(raw), kept=len(kept), raw_mm=round(mean(raw), 5) if raw else None,
                kept_mm=round(mean(kept), 5) if kept else None)


def errors(pool, targets, hint):
    for row, group in zip(pool, targets, strict=True):
        for name, variant in row.items():
            if variant['boxes'] and variant['boxes'] != variant['raw']:
                raise ValueError('Ожидался полный отказ или весь ряд')
            for box, target in zip(variant['raw'], group, strict=True):
                key = 2 * (hint['side'] != target['side']) + (hint['level'] != target['level'])
                ds = box['sill'] - target['sill']
                dt = ds + box['height'] - target['height']
                yield name, GROUPS[key], (500 * (abs(ds) + abs(dt)), bool(variant['boxes']))


def breakdown(pool, targets, hint):
    totals = defaultdict(lambda: defaultdict(list))
    for name, key, pair in errors(pool, targets, hint):
        totals[name][key].append(pair)
        totals[name]['overall'].append(pair)
    return {name: {k: summary(bins[k]) for k in GROUPS} for name, bins in totals.items()}


def groups(runs, truth):
    by_id = {o['id']: o for o in truth}
    result = []
    for trial in runs:
        hint = by_id[trial['hint']]
        rest = [t for t in truth if t != hint]
        targets = paired_targets(trial['rows'], rest)
        result.append(breakdown(trial['pool'], targets, hint))
    return {name: {k: aggregate([r[name][k] for r in result]) for k in GROUPS}
            for name in result[0]}


def aggregate(rows):
    stats = {}
    for key, field in (('n', 'raw_mm'), ('kept', 'kept_mm')):
        n = sum(r[key] for r in rows)
        stats[key] = n
        stats[field] = round(sum(r[key] * r[field] for r in rows if r[key]) / n, 3) if n else None
    return stats


def without_dispute(rows, truth):
    targets = paired_targets(rows, truth)
    ri, wi = [(ri, wi) for ri, group in enumerate(targets)
              for wi, target in enumerate(group) if target['id'] == 'N2.1'][0]
    reduced = [t for t in truth if t['id'] != 'N2.1']
    return summarize(list(trials(omit(rows, ri, wi), reduced)))


def inspect(case):
    def read(name):
        return json.loads((case / f'{name}.json').read_text())

    runs, truth = read('hint-trials'), read('truth')
    report = dict(splits=groups(runs, truth))
    if case.name.startswith('lev'):
        report['upper'] = format_ceiling(read('blind-pool'), truth)
        report['oracle_f50'] = read('blind-scores')['oracle']['mask50']['f1']
    if case.name.startswith('skr'):
        report['without_disputed'] = without_dispute(read('given'), truth)
    return report


def main():
    report = {}
    for root in [DATA, DATA.parent / 'lev/cases']:
        for case in sorted(root.iterdir()):
            report[case.name] = inspect(case)
            print(case.name, report[case.name]['splits']['copy'])
    out = DATA.parent / 'transfer-audit.json'
    out.write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
