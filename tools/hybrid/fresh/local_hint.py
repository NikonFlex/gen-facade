"""F5b. Ограничение переноса и контроль с тем же числом применений."""
import json
from statistics import mean

from tools.hybrid.fresh.anchors import omit, paired_targets, summarize
from tools.hybrid.fresh.generate import DATA, vertical, violations
from tools.hybrid.fresh.measure import score


def close_width(a, b):
    return abs(a['width'] - b['width']) <= .100000001


def contenders(rows, use_width):
    choices = []
    for ri, row in enumerate(rows):
        gaps = row['windows']
        for wi, w in enumerate(gaps):
            count = sum(close_width(w, v) for v in gaps)
            rank = (-count if use_width else 0, -len(gaps), row['level'])
            choices.append((rank, ri, wi))
    best = min(choices)[0]
    return [(ri, wi) for rank, ri, wi in choices if rank == best]


def query(rows):
    def order(index):
        i, j = index
        return rows[i]['side'], rows[i]['windows'][j]['offset']

    return min(contenders(rows, True), key=order)


def variant(row, hint, mask, default='fixed'):
    raw = []
    for w, apply in zip(row['windows'], mask, strict=True):
        if apply:
            raw.append(dict(w, sill=hint['sill'], height=hint['height']))
        else:
            raw.append(vertical(w, row['pitch'], default))
    flags = [code for b in raw for code in violations(row, b)]
    return dict(raw=raw, flags=flags, boxes=[] if flags else raw, applied=sum(mask))


def propose(row, hint):
    floor = row['level'] == hint['level']
    n = len(row['windows'])
    similar = [floor and close_width(w, hint) for w in row['windows']]
    return dict(fixed=variant(row, hint, [False] * n),
                proportional=variant(row, hint, [False] * n, 'proportional'),
                copy=variant(row, hint, [True] * n),
                row=variant(row, hint, [floor and row['side'] == hint['side']] * n),
                floor=variant(row, hint, [floor] * n),
                similar=variant(row, hint, similar))


def expected(count, total, fixed_mm, copy_mm):
    # Аддитивность ошибки до геометрической проверки, без предположения о связях окон.
    return fixed_mm + count * (copy_mm - fixed_mm) / total


def trial(rows, targets, ri, wi):
    sample = targets[ri][wi]
    hint = {k: sample[k] for k in ('sill', 'height', 'side', 'level', 'width')}
    pool = [propose(row, hint) for row in omit(rows, ri, wi)]
    rest = list(targets)
    rest[ri] = targets[ri][:wi] + targets[ri][wi + 1:]
    result = score(pool, rest, 'given')
    scores = result['results']
    for method, data in scores.items():
        n = data['applied'] = sum(r[method]['applied'] for r in pool)
        data['expected_mm'] = expected(n, result['total'], scores['fixed']['mae_mm'],
                                       scores['copy']['mae_mm'])
    return dict(hint=sample['id'], total=result['total'], scores=scores)


def audit(results, base):
    overall = summarize(results)
    for name in ('fixed', 'proportional', 'copy'):
        if overall[name] != base[name]:
            raise ValueError(f'Расхождение с F5 у {name}')
    for name in ('row', 'floor', 'similar'):
        records = [r['scores'][name] for r in results]
        overall[name].update(applied=sum(r['applied'] for r in records),
                             unused=sum(r['applied'] == 0 for r in records),
                             expected_mm=mean(r['expected_mm'] for r in records))
    return overall


def sensitivity(options, targets, results):
    scores = {r['hint']: r['scores'] for r in results}
    keys = [targets[i][j]['id'] for i, j in options]
    output = dict(ids=keys, n=len(keys))
    for control in ('fixed', 'proportional'):
        diffs = [scores[k]['copy']['mae_mm'] - scores[k][control]['mae_mm'] for k in keys]
        output[control] = dict(best=min(diffs), worst=max(diffs), mean=mean(diffs),
                               wins=sum(x < -1e-8 for x in diffs))
    return output


def process(case, base):
    rows = json.loads((case / 'given.json').read_text())
    ri, wi = query(rows)
    options = {name: contenders(rows, flag) for name, flag in [('width', True), ('count', False)]}
    truth = json.loads((case / 'truth.json').read_text())
    targets = paired_targets(rows, truth)
    results = [trial(rows, targets, i, j) for i, group in enumerate(targets)
               for j in range(len(group))]
    (case / 'local-trials.json').write_text(json.dumps(results, allow_nan=False))
    general = audit(results, base)
    key = targets[ri][wi]['id']
    chosen, = [r for r in results if r['hint'] == key]
    selected = {k: dict(mm=r['mae_mm'], applied=r['applied'], f75=r['mask75']['f1'], kept=r['n'])
                for k, r in chosen['scores'].items()}
    print(case.name, key, {n: round(s['mean_mm'], 1) for n, s in general.items()})
    ties = {k: sensitivity(v, targets, results) for k, v in options.items()}
    return dict(overall=general, query=key, selected=selected, ties=ties)


def main():
    report = {}
    base = json.loads((DATA.parent / 'hints.json').read_text())
    for root in [DATA, DATA.parent / 'lev/cases']:
        for case in sorted(root.iterdir()):
            report[case.name] = process(case, base[case.name])
    (DATA.parent / 'local.json').write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
