"""F5. Одно демонстрационное окно как явно дополнительный ввод на заданных осях."""
import json
from statistics import mean

from tools.hybrid.fresh.generate import DATA, given, violations
from tools.hybrid.fresh.measure import score


def max_iou(box, target):
    """Потолок для двух прямоугольников, разрешая любые переносы без изменения сторон."""
    overlap = min(box['width'], target['width']) * min(box['height'], target['height'])
    return overlap / (box['width'] * box['height'] + target['width'] * target['height'] - overlap)


def anchored(row, hint, shift):
    sill, height = hint
    raw = [dict(gap, sill=sill + shift, height=height) for gap in row['windows']]
    flags = [code for b in raw for code in violations(row, b)]
    return dict(raw=raw, flags=flags, boxes=[] if flags else raw)


def proposals(rows, hint):
    pool = []
    for row in rows:
        variants = given(row)
        for label, shift in [('copy', 0.), ('lower', -.15), ('higher', .15)]:
            variants[label] = anchored(row, hint, shift)
        pool.append(variants)
    return pool


def omit(rows, ri, wi):
    result = list(rows)
    windows = rows[ri]['windows']
    result[ri] = dict(rows[ri], windows=windows[:wi] + windows[wi + 1:])
    return result


def paired_targets(rows, truth):
    targets = [sorted([o for o in truth if o['side'] == r['side'] and o['level'] == r['level']],
                      key=lambda o: o['offset']) for r in rows]
    if sum(map(len, targets)) != len(truth) or len(truth) < 2:
        raise ValueError('Нужно однозначное соответствие сторон и минимум два окна')
    if len({o['id'] for o in truth}) != len(truth):
        raise ValueError('Повтор идентификатора')
    for row, target in zip(rows, targets, strict=True):
        if row['windows'] != [dict(offset=t['offset'], width=t['width']) for t in target]:
            raise ValueError('Несогласованный порядок осей')
    return targets


def trials(rows, truth):
    targets = paired_targets(rows, truth)
    for ri, group in enumerate(targets):
        for wi, hint in enumerate(group):
            inputs = omit(rows, ri, wi)
            pool = proposals(inputs, (hint['sill'], hint['height']))
            remaining = list(targets)
            remaining[ri] = group[:wi] + group[wi + 1:]
            scored = score(pool, remaining, 'given')
            if scored['total'] != len(truth) - 1:
                raise ValueError('Демонстрационное окно попало в оценку')
            yield dict(hint=hint['id'], side=hint['side'], rows=inputs, pool=pool,
                       scores=scored['results'], total=scored['total'])


def summarize(trials):
    report = {}
    for name in trials[0]['scores']:
        scores = [t['scores'][name] for t in trials]
        errors = [s['mae_mm'] for s in scores]
        total = sum(t['total'] for t in trials)
        report[name] = dict(n=len(scores), mean_mm=mean(errors), max_mm=max(errors),
                            worst_hints=[trials[i]['hint'] for i, err in enumerate(errors)
                                         if abs(err - max(errors)) < 1e-8],
                            f50=mean(s['mask50']['f1'] for s in scores),
                            f75=mean(s['mask75']['f1'] for s in scores),
                            refused_rows=sum(s['refused_rows'] for s in scores),
                            kept=sum(s['n'] for s in scores), required=total)
    return report


def process(case):
    rows = json.loads((case / 'given.json').read_text())
    truth = json.loads((case / 'truth.json').read_text())
    runs = list(trials(rows, truth))
    (case / 'hint-trials.json').write_text(json.dumps(runs, allow_nan=False))
    result = summarize(runs)
    print(case.name, 'n', len(runs))
    for label, s in result.items():
        print(label, round(s['mean_mm'], 1), round(s['max_mm'], 1),
              round(s['f50'], 3), round(s['f75'], 3), s['refused_rows'], s['kept'], s['required'])
    return result


def main():
    report = {}
    for root in [DATA, DATA.parent / 'lev/cases']:
        for case in sorted(root.iterdir()):
            report[case.name] = process(case)
    out = DATA.parent / 'hints.json'
    out.write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
