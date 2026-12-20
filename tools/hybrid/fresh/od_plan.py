"""F10. Достижимое пересечение связанных полостей одним или несколькими планами."""
import json
from itertools import combinations_with_replacement

from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects

HEIGHTS_M = (.9, 1.2, 1.35, 1.5, 2.2)
BASE, EXTRA = 1.2, 2.2
LIMIT = 3.


def hits(intervals, h):
    return {i for i, v in enumerate(intervals) if v and v[0] < h < v[1]}


def optimizer(intervals):
    ends = sorted({0., LIMIT, *(z for pair in intervals if pair for z in pair if 0 < z < LIMIT)})
    probes = [(a+b)/2 for a, b in zip(ends, ends[1:], strict=False)]
    masks = {h: hits(intervals, h) for h in probes}
    first = max(probes, key=lambda x: len(masks[x]))
    pairs = combinations_with_replacement(probes, 2)
    a, b = max(pairs, key=lambda p: len(masks[p[0]] | masks[p[1]]))
    covered = set().union(*masks.values())
    left, cuts = covered.copy(), []
    # Самая правая допустимая ячейка самого рано кончающегося интервала.
    while left:
        i = min(left, key=lambda i: intervals[i][1])
        h = max(x for x in probes if i in masks[x])
        cuts.append(h)
        left -= masks[h]
    return dict(one=dict(n=len(masks[first]), cuts=[first]),
                two=dict(n=len(masks[a] | masks[b]), cuts=sorted({a, b})),
                all=dict(n=len(covered), cuts=cuts),
                unreachable=sorted(set(range(len(intervals))) - covered))


def folded(rows, primary, extra):
    pairs = []
    for i in sorted(primary):
        a = rows[i]
        for j in sorted(extra):
            b = rows[j]
            if a['host'] != b['host'] or a['level'] != b['level']:
                continue
            if max(abs(a['box'][k]-b['box'][k]) for k in (0, 2)) <= .001:
                gap = max(b['box'][1]-a['box'][3], a['box'][1]-b['box'][3])
                pairs.append([i, j, round(1000*gap, 3)])
    return pairs


def limits(rows, field):
    return [(round(r['box'][1]-r[field], 7), round(r['box'][3]-r[field], 7))
            if r[field] is not None else None for r in rows]


def compare(rows, field):
    intervals = limits(rows, field)
    counts = {h: len(hits(intervals, h)) for h in HEIGHTS_M}
    main, second = hits(intervals, BASE), hits(intervals, EXTRA)
    return dict(n=len(rows), hits=counts, union=len(main | second),
                missed=len(rows)-len(main|second),
                missing=intervals.count(None), shared=len(main & second))


def analyze(rows):
    intervals = limits(rows, 'level_z')
    primary = hits(intervals, BASE)
    extra = hits(intervals, EXTRA) - primary
    pairs = folded(rows, primary, extra)
    oracle = optimizer(intervals)
    best = oracle['two']['cuts']
    low, high = hits(intervals, best[0]), hits(intervals, best[-1])
    oracle_pairs = folded(rows, low, high-low)
    per_floor = {}
    for key in sorted({r['level'] for r in rows if r['level'] is not None}):
        local = [intervals[i] for i, r in enumerate(rows) if r['level'] == key]
        per_floor[key] = optimizer(local)['one']
        per_floor[key]['total'] = len(local)
    rooms = [r for r in rows if r['room_z'] is not None]
    room_slice = {field: compare(rooms, field) for field in ('level_z', 'wall_z', 'room_z')}
    return dict(level=compare(rows, 'level_z'), wall=compare(rows, 'wall_z'),
                mismatch=sum(r['level'] != r['wall'] for r in rows), oracle=oracle,
                oracle_pairs=oracle_pairs,
                per_floor=per_floor, floor_oracle=sum(v['n'] for v in per_floor.values()),
                room_subset=room_slice, added=len(extra), folded_pairs=pairs,
                indistinguishable=len({j for _, j, _ in pairs}))


def run(record):
    path = (DIR / record['id']).with_suffix('.levels.json')
    data = json.loads(path.read_text())
    if data['source'] != record['sha256']:
        raise ValueError('Другая редакция модели')
    return dict(source=data['source'], **analyze(data['rows']))


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-plans.json').write_text(text + '\n')
    for name, row in report.items():
        print(name, row)
