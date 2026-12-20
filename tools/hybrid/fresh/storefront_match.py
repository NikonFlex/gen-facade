"""F18c. Поиск всех разбиений остекления на блоки по двум полосам одного листа."""
import json
from enum import StrEnum
from itertools import combinations

from tools.hybrid.fresh.storefront import BASE, source
from tools.hybrid.fresh.storefront_pdf import MM, STRIPS, VIEWS, fields, gaps, render

LIMITS = (5, 15, 30, 60, 120)


class Policy(StrEnum):
    FREE = 'free'
    ORDERED = 'ordered'
    REPEATED = 'repeated'


def joins(panes, tol):
    for i, (a, b, c, d) in enumerate(panes):
        yield (i,), (a, b, c, d)
    for i, j in combinations(range(len(panes)), 2):
        (a, b, c, d), (x, y, u, v) = sorted((panes[i], panes[j]))
        if c > x or max(abs(b-y), abs(d-v)) > tol:
            continue
        if any(c < (left+right)/2 < x and max(b, low) < min(d, high)
               for left, low, right, high in panes):
            continue
        yield (i, j), (a, min(b, y), u, max(d, v))


def fits(span, box, tol):
    a, b = span
    x, _, y, _ = box
    return a-tol <= x < y <= b+tol and abs(x+y-a-b) <= 2*tol


def allowed(chosen, new, policy):
    level, group, (x, low, y, _) = new
    for other, items, (a, _, b, top) in chosen:
        if set(items).intersection(group):
            if policy is not Policy.REPEATED or other == level or items != group:
                return False
        elif other != level and policy is not Policy.FREE and min(b, y) > max(a, x):
            if top > low:
                return False
    return True


def solutions(plan, panes, tol, policy):
    """Перебор только для малого узла. Интервалы в порядке уровней снизу вверх."""
    groups = list(joins(panes, tol))
    states = [()]
    for level, spans in enumerate(plan):
        for span in spans:
            options = [(level, ids, box) for ids, box in groups if fits(span, box, tol)]
            states = [s+(opt,) for s in states for opt in options if allowed(s, opt, policy)]
            if len(states) > 10000:
                raise ValueError('Перебор неполон')
    return [tuple(ids for _, ids, _ in s) for s in states
            if len({i for _, ids, _ in s for i in ids}) == len(panes)]


def strip(doc, key, scale):
    name, box = STRIPS[key]
    pic = render(doc[0], box, scale, True)[:, :, 0]
    return [[round(float(v+box[0])*MM[name], 2) for v in pair] for pair in gaps(pic, scale, 5)]


def source_data(doc, scale):
    origin = VIEWS['aug'][1][0] * MM['aug']
    panes = [(round(a+origin, 2), b, round(c+origin, 2), d)
             for a, b, c, d in fields(doc, 'aug', scale-2)]
    return [strip(doc, k, scale) for k in ('lower', 'upper')], sorted(panes)


def changes(plan):
    low, high = plan
    axis = low[0][0]+low[-1][1]
    yield 'plain', plan
    yield 'repeat', [high[:2]+low, high]
    yield 'flip', [[(axis-b, axis-a) for a, b in reversed(low)], high]
    yield 'shift', [[(a+100, b+100) for a, b in low], high]
    for i in range(len(high)-1):
        gap = (high[i][0], high[i+1][1])
        yield f'omit_{i}', [low, high[:i]+[gap]+high[i+2:]]


def trial(plan, panes):
    counts, ids = {}, {}
    for key, changed in changes(plan):
        counts[key] = {}
        for rule in Policy:
            results = [solutions(changed, panes, tol, rule) for tol in LIMITS]
            counts[key][rule] = list(map(len, results))
            if rule is not Policy.FREE:
                ids[f'{key}_{rule}'] = [r[0] if len(r) == 1 else None for r in results]
    return dict(plan=plan, panes=panes, counts=counts, choices=ids)


def main():
    import pymupdf

    with pymupdf.open(source('aug.pdf')) as doc:
        report = {str(s): trial(*source_data(doc, s)) for s in (4, 6)}
    (BASE / 'assignments.json').write_text(json.dumps(report, indent=2)+'\n')
    for s, case in report.items():
        print(s)
        for key, counts in case['counts'].items():
            print(key, *counts.values())


if __name__ == '__main__':
    main()
