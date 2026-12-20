"""E1. Протокол в docs/hybrid/README.md. Метры на входе, ошибки в см."""
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from genfacade.schema import EPS
from tools.hybrid.core import P, count, error, vertical
from tools.hybrid.data import labels, load, rows

OUT = Path('tmp/hybrid')


def aligned(a, b):
    return abs(a.x - b.x) < EPS and abs(a.w - b.w) < EPS


def distances(pred, truth):
    for a in pred:
        hits = [b for b in truth if aligned(a, b)]
        if len(hits) != 1 or sum(aligned(p, hits[0]) for p in pred) != 1:
            continue
        b = hits[0]
        bottom = abs(a.y - b.y)
        top = abs(a.y + a.h - b.y - b.h)
        yield [100 * v for v in ((bottom + top) / 2, bottom, top, abs(a.h - b.h))]


def varied(boxes):
    heights = [b.h for b in boxes]
    return bool(heights) and max(heights) - min(heights) > EPS


def assess(row, boxes, truth):
    reason = error(row, boxes)
    accepted = [] if reason else boxes
    return dict(strict=count(accepted, truth, P["strict"]),
                raw=count(boxes, truth), counts=count(accepted, truth), reason=reason,
                errors=list(distances(accepted, truth)), raw_errors=list(distances(boxes, truth)))


def evaluate(home, ratios):
    plans = [(r, vertical(r, ratios)) for r in rows(home.sheet, True)]
    targets = labels(home.sheet, True)
    for row, variants in plans:
        truth = targets.pop((row.side, row.floor), [])
        scores = {k: assess(row, boxes, truth) for k, boxes in variants.items()}
        unique = {tuple((round(b.y, 6), round(b.h, 6)) for b in boxes)
                  for k, boxes in variants.items() if not scores[k]['reason']}
        yield dict(id=home.id, row=row._asdict(), truth=truth, variants=variants,
                   pred_var=varied(variants['top']), true_var=varied(truth),
                   feasible=len(unique), scores=scores)
    if targets:
        raise ValueError(f'{home.id}: пропущены эталонные ряды')


def f1(counts):
    tp, fp, fn = counts
    denom = 2 * tp + fp + fn
    return 2 * tp / denom if denom else None


def totals(values):
    return tuple(map(sum, zip(*values, strict=True)))


def macro(items, key):
    houses = defaultdict(list)
    for name, result in items:
        if result[key]:
            houses[name].extend(result[key])
    per_house = [list(map(mean, zip(*errors, strict=True))) for errors in houses.values()]
    return dict(n=len(houses), matched=sum(map(len, houses.values())),
                cm=list(map(mean, zip(*per_house, strict=True))))


def summary(results, key):
    items = [(r['id'], r['scores'][key]) for r in results]
    metrics = {}
    for field in ('raw', 'counts', 'strict'):
        counts = totals([obj[field] for _, obj in items])
        metrics[field] = dict(totals=counts, f1=f1(counts))
    metrics['bad_rows'] = Counter(obj['reason'] for _, obj in items if obj['reason'])
    metrics['bad_houses'] = len({name for name, obj in items if obj['reason']})
    for field in ['errors', 'raw_errors']:
        metrics[field] = macro(items, field)
    return metrics


def report(results):
    groups = {'all': results, **{k: [r for r in results if r[k]] for k in ('pred_var', 'true_var')}}
    return {group: {k: summary(part, k) for k in results[0]['scores']}
            for group, part in groups.items() if part}


def main():
    homes, ratios, hashes = load()
    results = [r for home in homes for r in evaluate(home, ratios)]
    stats = report(results)
    meta = dict(hashes=hashes, ratios=ratios, rows=len(results),
                feasible=Counter(r['feasible'] for r in results if r['row']['gaps']),
                lengths=Counter(len(r['row']['gaps']) for r in results),
                varied={k: sum(r[k] for r in results) for k in ['pred_var', 'true_var']})
    OUT.mkdir(exist_ok=True, parents=True)
    (OUT / 'e1-rows.json').write_text(json.dumps(results, allow_nan=False))
    (OUT / 'e1.json').write_text(json.dumps(dict(meta=meta, stats=stats), indent=2))
    print({k: v for k, v in meta.items() if k != 'hashes'})
    for k, v in stats['all'].items():
        print(k, v['counts'], v['errors'], v['bad_rows'])


if __name__ == '__main__':
    main()
