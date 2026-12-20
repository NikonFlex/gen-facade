"""Метрики после генерации. Независимые оптимумы по каждой метрике."""
import json
from collections import Counter
from statistics import mean

import shapely

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.generate import DATA, interval

METRICS = {'x50': ('x', .5), 'x75': ('x', .75), 'mask50': ('mask', .5),
           'mask75': ('mask', .75), 'bbox50': ('bbox', .5), 'bbox75': ('bbox', .75)}


def matches(adjacency, size):
    owners = [None] * size

    def assign(i, seen):
        for j in adjacency[i]:
            if j in seen:
                continue
            seen.add(j)
            if owners[j] is None or assign(owners[j], seen):
                owners[j] = i
                return True
        return False

    return sum(assign(i, set()) for i in range(len(adjacency)))


def shape(o, mode):
    if mode == 'mask' and 'contour' in o:
        return shapely.Polygon(o['contour'])
    a, b = interval(o)
    if mode == vocab.X_AXIS:
        return shapely.box(a, 0, b, 1)
    return shapely.box(a, o['sill'], b, o['sill'] + o['height'])


def iou(a, b):
    common = a.intersection(b).area
    return common / (a.area + b.area - common)


def evaluate(boxes, targets, metric):
    mode, threshold = METRICS[metric]
    expected = [shape(o, mode) for o in targets]
    adjacency = [[i for i, t in enumerate(expected) if iou(shape(b, mode), t) + 1e-10 >= threshold]
                 for b in boxes]
    return len(boxes), matches(adjacency, len(targets))


def f1(n, tp, total):
    return 2 * tp / (n + total) if n + total else 1.


def best_pool(rows, total):
    states = {0: (0, [])}
    for variants in rows:
        updated = {}
        for n, (tp, path) in states.items():
            for i, (count, hits) in enumerate(variants):
                new = n + count
                if new not in updated or updated[new][0] < tp + hits:
                    updated[new] = tp + hits, [*path, i]
        states = updated
    n = max(states, key=lambda x: f1(x, states[x][0], total))
    tp, path = states[n]
    return dict(n=n, tp=tp, path=path, f1=f1(n, tp, total))


def errors(proposals, targets):
    bottom, top, certain = [], [], []
    for proposal, row in zip(proposals, targets, strict=True):
        for p, t in zip(proposal['raw'], row, strict=True):
            if interval(p) != interval(t):
                raise ValueError('Неверная ось или ширина')
            bottom.append(abs(p['sill'] - t['sill']))
            top.append(abs(p['sill'] + p['height'] - t['sill'] - t['height']))
            if t['id'] != 'N2.1':
                certain.extend([bottom[-1], top[-1]])
    return dict(mae_bottom_mm=mean(bottom) * 1000, mae_top_mm=mean(top) * 1000,
                mae_mm=mean(bottom + top) * 1000, certain_mm=mean(certain) * 1000,
                certain_n=len(certain) // 2, refused_rows=sum(bool(p['flags']) for p in proposals))


def score(pool, targets, mode):
    total = sum(map(len, targets))
    result = {}
    for name in pool[0]:
        props = [row[name] for row in pool]
        flags = Counter(e for p in props for e in p['flags'])
        n = sum(len(p['boxes']) for p in props)
        record = dict(n=n, flags=flags, raw_n=sum(len(p['raw']) for p in props))
        if mode == 'given':
            record.update(errors(props, targets))
        result[name] = record
    oracle = {}
    for metric in METRICS:
        values = [[evaluate(p['boxes'], ts, metric) for p in row.values()]
                  for row, ts in zip(pool, targets, strict=True)]
        for j, item in enumerate(result.values()):
            tp = sum(row[j][1] for row in values)
            item[metric] = dict(tp=tp, f1=f1(item['n'], tp, total))
        oracle[metric] = best_pool(values, total)
    return dict(total=total, empty_rows=targets.count([]), names=list(result),
                results=result, oracle=oracle)


def frame_target(o):
    x, a, z, top = o['frame']
    return dict(o, contour=[[x, z], [a, z], [a, top], [x, top]])


def assess(directory, mode):
    rows = json.loads((directory / f'{mode}.json').read_text())
    pool = json.loads((directory / f'{mode}-pool.json').read_text())
    truth = json.loads((directory / 'truth.json').read_text())
    targets = [sorted([o for o in truth if o['side'] == r['side'] and o['level'] == r['level']],
                      key=lambda x: x['offset']) for r in rows]
    if sum(map(len, targets)) != len(truth):
        raise ValueError('Потерян эталон')
    data = score(pool, targets, mode)
    if mode == 'given' and directory.name.startswith('skr'):
        data['without_disputed'] = certain_score(pool, targets)
    if directory.name.startswith('skr'):
        frames = [[frame_target(o) for o in row] for row in targets]
        alt = score(pool, frames, mode)
        data['visible_frame'] = {
            k: {m: v[m] for m in ['mask50', 'mask75']} for k, v in alt['results'].items()}
        data['frame_oracle'] = {m: alt['oracle'][m] for m in ['mask50', 'mask75']}
    return data


def certain_score(pool, targets):
    reduced = []
    for row, ts in zip(pool, targets, strict=True):
        keep = [i for i, t in enumerate(ts) if t['id'] != 'N2.1']
        reduced.append({key: dict(item, raw=[item['raw'][i] for i in keep],
                                  boxes=[item['boxes'][i] for i in keep] if item['boxes'] else [])
                        for key, item in row.items()})
    return score(reduced, [[t for t in ts if t['id'] != 'N2.1'] for ts in targets], 'given')


def main(root=DATA):
    for directory in sorted(root.iterdir()):
        for mode in ('given', 'blind'):
            result = assess(directory, mode)
            path = directory / f'{mode}-scores.json'
            path.write_text(json.dumps(result, indent=2, allow_nan=False))
            print(directory.name, mode, 'n', result['total'], 'x50/mask50/mask75/mae')
            for name, stats in result['results'].items():
                print(name, stats['n'], '/', stats['raw_n'], *(round(stats[k]['f1'], 3)
                                         for k in ('x50', 'mask50', 'mask75')),
                      round(stats.get('mae_mm', 0), 1), dict(stats['flags']))
            if 'without_disputed' in result:
                clean = result['without_disputed']['results']
                print('без N2.1, мм', {k: round(v['mae_mm'], 1) for k, v in clean.items()})
            if 'visible_frame' in result:
                frame = result['visible_frame']
                print('по раме', {k: round(v['mask75']['f1'], 3) for k, v in frame.items()})
            print('oracle', {k: round(v['f1'], 3) for k, v in result['oracle'].items()})


if __name__ == '__main__':
    main()
