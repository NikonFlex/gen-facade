"""F18c. Независимая сверка найденных групп в общей относительной системе координат."""
import hashlib
import json

import shapely

from tools.hybrid.fresh.measure import f1, iou, matches
from tools.hybrid.fresh.storefront import BASE
from tools.hybrid.fresh.storefront_match import LIMITS, changes, joins
from tools.hybrid.fresh.storefront_pdf import MM, VIEWS

FLOOR_PT = 667.5  # ось марки 1st Floor, август


def hits(source, target, cutoff):
    links = [[i for i, t in enumerate(target) if iou(s, t) >= cutoff] for s in source]
    return matches(links, len(target))


def rate(boxes, targets):
    sample = [shapely.box(*b) for b in boxes]
    ref = [shapely.box(*b) for b in targets]
    tp75 = hits(sample, ref, .75)
    tp50 = hits(sample, ref, .50)
    horizontal = [shapely.box(x, 0, u, 1) for x, _, u, _ in boxes]
    truth = [shapely.box(x, 0, u, 1) for x, _, u, _ in targets]
    return dict(n=len(boxes), x75=hits(horizontal, truth, .75), tp50=tp50, tp75=tp75,
                f75=round(f1(len(boxes), tp75, len(targets)), 4))


def centre(spans):
    return (min(a for a, _ in spans)+max(b for _, b in spans))/2


def relative(boxes, mid, floor):
    return [(x-mid, y-floor, u-mid, v-floor) for x, y, u, v in boxes]


def grade(case, target, key, tol):
    shape = dict(joins(case['panes'], tol))
    choice = case['choices'][key][LIMITS.index(tol)]
    if not choice:
        return None
    plan = dict(changes(case['plan']))[key.rsplit('_', 1)[0]]
    spans = sum(plan, [])
    # При нескольких появлениях одного блока берём первое в порядке уровней.
    groups = {}
    for ids, span in zip(choice, spans, strict=True):
        groups.setdefault(tuple(ids), span)
    glass = [shape[ids] for ids in groups]
    merged = [(a, b, c, d) for (a, c), (_, b, _, d) in zip(groups.values(), glass, strict=True)]
    floor = (VIEWS['aug'][1][1]-FLOOR_PT)*MM['aug']
    mid = centre(spans)
    return dict(groups=list(groups), glass=rate(relative(glass, mid, floor), target),
                merged=rate(relative(merged, mid, floor), target))


def score(case, target):
    floor = (VIEWS['aug'][1][1]-FLOOR_PT)*MM['aug']
    raw = case['panes']
    glass = relative(raw, centre([b[::2] for b in raw]), floor)
    trials = {key: [grade(case, target, key, tol) for tol in LIMITS]
              for key in ('plain_ordered', 'repeat_repeated')}
    rejected = {key: values['ordered'] for key, values in case['counts'].items()
                if key.startswith('omit_')}
    silent = [sum(v[i] == 1 for v in rejected.values()) for i in range(len(LIMITS))]
    return dict(counts=case['counts'], silent_joins=silent, raw=rate(glass, target), **trials)


def main():
    data = {}
    for key in ('assignments', 'wall'):
        data[key] = (BASE / (key+'.json')).read_bytes()
    wall = json.loads(data['wall'])
    boxes = list(wall['boxes'].values())
    target = relative(boxes, centre([b[::2] for b in boxes]), wall['levels'][0])
    cases = {s: score(case, target) for s, case in json.loads(data['assignments']).items()}
    report = dict(sha256={k: hashlib.sha256(v).hexdigest() for k, v in data.items()},
                  thresholds=LIMITS, size=len(target), cases=cases)
    (BASE / 'storefront-match.json').write_text(json.dumps(report, indent=2)+'\n')
    for s, r in cases.items():
        print(s, r['raw'], r['silent_joins'], r['plain_ordered'][2], r['repeat_repeated'][2])


if __name__ == '__main__':
    main()
