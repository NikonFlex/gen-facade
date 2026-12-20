"""F18d. Отдельная проверка стоек в полосе фасада между полями стёкол."""
import json

import numpy

from tools.hybrid.fresh.storefront import BASE, source
from tools.hybrid.fresh.storefront_match import (
    LIMITS,
    Policy,
    changes,
    joins,
    solutions,
    source_data,
)
from tools.hybrid.fresh.storefront_pdf import MM, VIEWS, render

SHADES = (120, 160, 200)


def lines(cut, mm, threshold):
    dark = ((cut < threshold).mean(axis=0) >= .5).nonzero()[0]
    x = (dark+.5)*mm
    inside = x[(x > 15) & (x < cut.shape[1]*mm-15)]
    return int(bool(len(inside))) + int((numpy.diff(inside) > 25).sum())


def area(pic, pair, mm):
    (_, b, c, d), (x, y, _, v) = sorted(pair)
    low, high = max(b, y), min(d, v)
    border = (high-low)/5
    west = VIEWS['aug'][1][0]*MM['aug']
    i, j = round((c-west)/mm), round((x-west)/mm)
    u, w = round((border-high)/mm), round((-low-border)/mm)
    if not (0 <= i < j <= pic.shape[1] and 0 <= u < w <= pic.shape[0]):
        raise ValueError('Граница вне фрагмента')
    return pic[u:w, i:j]


def controls(cut, mm, shade):
    if cut.shape[1]*mm <= 50:
        raise ValueError("Для контрольного штриха недостаточно места")
    centre = cut.shape[1]//2
    one = numpy.full_like(cut, 255)
    one[:, centre] = 0
    more = cut.copy()
    more[:, round(35/mm)] = 0
    return dict(observed=lines(cut, mm, shade), one=lines(one, mm, shade),
                added=lines(more, mm, shade), erased=lines(one*0+255, mm, shade))


def valid(choice, evidence, mode):
    return all(len(ids) == 1 or evidence[ids][mode] == 1 for ids in choice)


def assess(scenes, evidence):
    return {key: {mode: sum(valid(solution, evidence, mode) for solution in options)
                  for mode in ('observed', 'one', 'added', 'erased')}
            for key, options in scenes.items()}


def evaluate(plan, panes, pic, mm):
    out = {}
    for tol in LIMITS:
        scenes = {k: solutions(p, panes, tol, Policy.ORDERED) for k, p in changes(plan)}
        pairs = {ids: area(pic, [panes[i] for i in ids], mm)
                 for ids, _ in joins(panes, tol) if len(ids) == 2}
        out[tol] = {}
        for shade in SHADES:
            evidence = {k: controls(cut, mm, shade) for k, cut in pairs.items()}
            out[tol][shade] = dict(lines={str(k): v['observed'] for k, v in evidence.items()},
                                   counts=assess(scenes, evidence))
    return out


def main():
    import pymupdf

    page, box = VIEWS['aug']
    reports = {}
    with pymupdf.open(source('aug.pdf')) as doc:
        for s in (4, 6):
            pic = render(doc[page], box, s-2, True)[:, :, 0]
            reports[s] = evaluate(*source_data(doc, s), pic, MM['aug']/(s-2))
    (BASE / 'posts.json').write_text(json.dumps(reports, indent=2)+'\n')
    for s, report in reports.items():
        for tol, shades in report.items():
            for shade, item in shades.items():
                counts = item['counts']
                silent = sum(v['observed'] for k, v in counts.items() if k.startswith('omit'))
                print(s, tol, shade, counts['plain'], silent, list(item['lines'].values()))


if __name__ == '__main__':
    main()
