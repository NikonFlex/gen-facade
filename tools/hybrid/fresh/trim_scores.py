"""Проверка сохранности раскладки, деталей и качества выбора после оформления."""
import hashlib
import json

import shapely

from tools.hybrid.fresh.choose import mismatch
from tools.hybrid.fresh.compare import selected
from tools.hybrid.fresh.generate import DATA
from tools.hybrid.fresh.selection import path_scores, table
from tools.hybrid.fresh.trim import analysis


def original(rows, truth):
    def applicable(o):
        if 'contour' not in o:
            return True
        poly = shapely.Polygon(o['contour'])
        return poly.equals(poly.envelope)

    return [[dict(b, applicable=applicable(b)) for b in truth if
             b['level'] == row['level'] and b['side'] == row['side']] for row in rows]


def audit(rows, boxes, baseline):
    result = analysis(rows, boxes)
    delta = [len(after) - len(before) for after, before in zip(boxes, baseline, strict=True)]
    axes = [[o['offset'] for o in group] for group in boxes]
    result.update(delta=delta, removed=sum(-v for v in delta if v < 0),
                  added=sum(v for v in delta if v > 0),
                  empty_gain=sum(not a and bool(b) for a, b in zip(boxes, baseline, strict=True)),
                  axis=sum(mismatch(axes[i], axes[i + 4]) for i in range(4)),
                  changed=sum(a != b for a, b in zip(boxes, baseline, strict=True)))
    return result


def compare(path):
    def load(name):
        return json.loads((path / f'{name}.json').read_text())

    raw = (path / 'blind-pool.json').read_bytes()
    pool, rows, truth = json.loads(raw), load('blind'), load('truth')
    choice, fixed = load('trim'), load('corrected')['paths']
    if choice['pool_sha'] != hashlib.sha256(raw).hexdigest():
        raise ValueError('Изменился пул')
    matrix = table(rows, pool, truth)
    result = dict(original=analysis(rows, original(rows, truth)), given=choice['given'], free={})
    for key, paths in choice['paths'].items():
        if paths['base'] != fixed[key + '_' + key.split('_')[1]]['original']:
            raise ValueError('База не совпадает с F4b')
        entries = {}
        base = [v['boxes'] for v in selected(pool, paths['base'])]
        for label, pick in paths.items():
            boxes = [v['boxes'] for v in selected(pool, pick)]
            metrics = audit(rows, boxes, base)
            if label == 'preserve' and any(metrics['delta']):
                raise ValueError('Потерян проём при пересборке')
            entries[label] = dict(metrics, scores=path_scores(matrix, pick, len(truth)))
        result['free'][key] = entries
    return result


def main():
    for path in sorted(DATA.iterdir()):
        result = compare(path)
        (path / 'trim-scores.json').write_text(json.dumps(result, indent=2, allow_nan=False))
        print(path.name, result['original']['mixed'])
        for key, variants in result['free'].items():
            for name, row in variants.items():
                m = row['mixed']
                print(key, name, m['n'], m['wide'], m['flat'], m['bare'], row['removed'],
                      row['added'], row['empty_gain'], round(row['scores']['mask50']['f1'], 3))


if __name__ == '__main__':
    main()
