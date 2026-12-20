"""D9. Свободные поля стены и ограничение на движение осей, целые мм."""
import json
from copy import deepcopy
from functools import cache
from pathlib import Path
from typing import NamedTuple

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.alternatives import CONFIG, VIEW, shell
from tools.hybrid.fresh.factorial import COUNT, HOUSES, build

BUDGETS = (0, 50, 100, 150, 250, 400, 20000)
REQUEST = 800


class Strip(NamedTuple):
    length: int
    widths: tuple[int, ...]
    axes: tuple[int, ...]
    bounds: tuple[tuple[int, int], ...] = ()


def place(s, cap, gap):
    """Справа налево — крайние допустимые центры. Затем ближе к исходнику."""
    right = s.length
    limits = []
    bounds = s.bounds or ((0, s.length),)*len(s.axes)
    parts = list(zip(s.axes, s.widths, bounds, strict=True))
    for x, w, (_, high) in reversed(parts):
        limit = min(high, x+cap, right-gap-w//2)
        limits.append(limit)
        right = limit-w//2
    result = []
    left = 0
    for (x, w, (low, _)), hi in zip(parts, reversed(limits), strict=True):
        lo = max(low, x-cap, left+gap+w//2)
        if lo > hi:
            return None
        pos = max(lo, min(x, hi))
        result.append(pos)
        left = pos+w//2
    return tuple(result)


def solve(s, cap):
    lo, hi = 0, (s.length-sum(s.widths))//(1+len(s.widths))
    if place(s, cap, 0) is None:
        raise ValueError('Не помещаются даже без полей')
    while lo < hi:
        mid = (lo+hi+1)//2
        if place(s, cap, mid) is None:
            hi = mid-1
        else:
            lo = mid
    return lo, place(s, cap, lo)


def strips(house):
    centre, width, _ = house['zone']
    radius = width//2
    result = []
    for sign in (-1, 1):
        spans = sorted((sign*(x-centre)-radius, w) for x, w, *_ in house['rows'][0]
                       if sign*(x-centre) > 0)
        if any(w % 2 for _, w in spans):
            raise ValueError('Для целых центров нужны чётные ширины')
        result.append(Strip(centre-radius, tuple(w for _, w in spans), tuple(x for x, _ in spans)))
    return result


def required(sides, gap):
    lo, hi = 0, max(s.length for s in sides)
    if any(place(s, hi, gap) is None for s in sides):
        return None
    while lo < hi:
        mid = (lo+hi)//2
        if all(place(s, mid, gap) is not None for s in sides):
            hi = mid
        else:
            lo = mid+1
    return lo


def gaps(s, axes):
    end = 0
    result = []
    for x, w in zip(axes, s.widths, strict=True):
        result.append(x-w//2-end)
        end = x+w//2
    return result+[s.length-end]


def move(sides, axes):
    return max(abs(a-b) for s, row in zip(sides, axes, strict=True)
               for a, b in zip(s.axes, row, strict=True))


def minimum(sides, axes):
    return min(min(gaps(s, row)) for s, row in zip(sides, axes, strict=True))


def local(s, cap, target):
    first = s.axes[0]
    return (min(first+cap, max(first, target+s.widths[0]//2)), *s.axes[1:])


def revised(h, axes):
    house = deepcopy(h)
    centre, width, _ = house['zone']
    new = sorted(centre+sign*(x+width//2) for sign, row in zip((-1, 1), axes, strict=True)
                 for x in row)
    windows = [c for c in house['rows'][0] if c[-1] == vocab.WINDOW]
    for cut, x in zip(windows, new, strict=True):
        cut[0] = x
    return house


@cache
def validate(index, code, axes):
    h = revised(build(index, code), axes)
    shell(dict(size=h['size'], variants=[h]), 0)
    if tuple(s.axes for s in strips(h)) != axes:
        raise ValueError("Оси не воспроизведены")
    if len(h['rows']) == 4:
        return None
    return max(abs(a[0]-b[0]) for a, b in zip(h['rows'][0], h['rows'][4], strict=True))


def describe(context, axes):
    index, code, sides = context
    upper = validate(index, code, axes)
    return dict(axes=axes, gap=minimum(sides, axes), move=move(sides, axes), upper=upper)


def candidates(context):
    index, code, _ = context
    return [describe(context, tuple(s.axes for s in strips(build(index, code ^ bits))))
            for bits in range(4)]


def constrained(context, near):
    index, code, sides = context
    house = build(index, code)
    if near:
        return [s._replace(bounds=((0, s.length),)+tuple((x, x) for x in s.axes[1:]))
                for s in sides]
    if len(house['rows']) == 4:
        return sides
    upper = strips(dict(house, rows=[house['rows'][4]]))
    return [s._replace(bounds=tuple((u-abs(x-u), u+abs(x-u))
                                    for x, u in zip(s.axes, ref.axes, strict=True)))
            for s, ref in zip(sides, upper, strict=True)]


def optimum(context, sides, cap):
    best = min(solve(s, cap)[0] for s in sides)
    cost = required(sides, best)
    joint = describe(context, tuple(place(s, cost, best) for s in sides))
    if joint['gap'] != best or joint['move'] != cost or cost > cap:
        raise ValueError('Нарушена граница движения')
    return joint


def trial(context, choices, cap):
    _, _, sides = context
    joint = optimum(context, sides, cap)
    near = optimum(context, constrained(context, True), cap)
    guarded = optimum(context, constrained(context, False), cap)
    pick = max((v for v in choices if v['move'] <= cap), key=lambda v: (v['gap'], -v['move']))
    naive = describe(context, tuple(local(s, cap, REQUEST) for s in sides))
    if joint['gap'] < max(v['gap'] for v in (near, guarded, pick, naive)):
        raise ValueError('Свободное решение хуже ограниченного')
    return dict(fixed=choices[0], atlas=pick, local=naive, near=near, guarded=guarded, joint=joint)


def series(index, code):
    h = build(index, code)
    sides = strips(h)
    context = index, code, sides
    choices = candidates(context)
    runs = [trial(context, choices, cap) for cap in BUDGETS]
    cost = required(sides, REQUEST)
    target = None if cost is None else describe(
        context, tuple(place(s, cost, REQUEST) for s in sides))
    for cap, run in zip(BUDGETS, runs, strict=True):
        run['target'] = target if cost is not None and cost <= cap else run['joint']
    other = min(solve(s, 0)[0] for s in strips(build(index, code ^ 8)))
    return dict(house=h, target=target, other=other, runs=runs)


def summary(rows, i):
    runs = [r['runs'][i] for r in rows]
    valid = {k: sum(v[k]['gap'] >= REQUEST for v in runs) for k in runs[0]}
    upper = [v for v in runs if v['fixed']['upper'] is not None]
    levels = {q: {k: sum(v[k]['gap'] >= q for v in runs) for k in runs[0] if k != 'target'}
              for q in (600, 700, 900, 1000)}
    return dict(cap=BUDGETS[i], valid=valid, sensitivity=levels,
                saves=sum(v['target']['move'] < v['joint']['move'] for v in runs),
                upper_valid={k: sum(v[k]['gap'] >= REQUEST for v in upper) for k in runs[0]},
                worse=sum(v['local']['gap'] < v['fixed']['gap'] for v in runs),
                improved=sum(v['joint']['gap'] > v['atlas']['gap'] for v in runs),
                upper_worse=sum(v['joint']['upper'] > v['fixed']['upper'] for v in runs
                                if v['joint']['upper'] is not None))


def viewer(rows):
    # Общий SVG-рендер D8, без сценария опроса и чтения его ответов.
    template = Path(__file__).with_name('factorial.html').read_text()
    head, rest = template.split('<div id="app">')
    js = rest.split('<script>', 1)[1].split('function pair(', 1)[0]
    js = js.replace('/*HOUSES*/', '[]').replace('/*COLORS*/', json.dumps(CONFIG['palettes']))
    body = Path(__file__).with_suffix('.html').read_text().replace('/*DATA*/', json.dumps(rows))
    body = body.replace('/*BUDGETS*/', json.dumps(BUDGETS)).replace('/*REQUEST*/', str(REQUEST))
    body = body.replace('FIELD_MM', str(REQUEST))
    head = head.replace('04 × 32', 'поля стены').replace('　/　01', '　/　02')
    path = VIEW.parent/'handout'/'spacing.html'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(head+'<script>'+js+'</script>'+body+'</main></html>')


def main():
    rows = [series(i, code) for i in range(len(HOUSES)) for code in range(COUNT//2)]
    switches = sum(v['other'] >= REQUEST > v['runs'][0]['fixed']['gap'] for v in rows)
    report = dict(geometry=len(rows), full_count=2*len(rows), target=REQUEST,
                  switch_only=switches,
                  runs=[summary(rows, i) for i in range(len(BUDGETS))])
    dest = VIEW.parent/'day'
    dest.mkdir(parents=True, exist_ok=True)
    (dest/'spacing-raw.json').write_text(json.dumps(rows))
    viewer(rows)
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
