"""Перечитать готовый PDF. Сверить векторные контуры с данными паспортов."""
import json
from collections import Counter

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.reproduce import DOC, ROOT, compare, fingerprints

OUT = ROOT/'sheets'
SCALE = 25.4/72
TOL = .01  # мм на листе


def error(actual, targets):
    if len(actual) != len(targets):
        raise ValueError('Разное число контуров')
    delta = max((abs(a-b) for x, y in zip(sorted(actual), sorted(targets), strict=True)
                 for a, b in zip(x, y, strict=True)), default=0.)
    if delta > TOL:
        raise ValueError('Положение на листе')
    return delta


def expected(openings, side, wall):
    x, _, _, floor = wall
    blocks, controls = [], []
    for item in openings:
        if item['side'] != side:
            continue
        w, h = item['unit']
        left = x+(item['offset']-w/2)/100
        right = left+w/100
        bottom = floor-(item['sill'] or 0)/100
        blocks.append([left, bottom-h/100, right, bottom])
        if item['kind'] == vocab.WINDOW:
            controls.append([left, floor-21, right, floor-9])
    return blocks, controls


def rectangles(page):
    items = []
    for op in page.get_drawings():
        if len(op['items']) != 1 or op['items'][0][0] != 're':
            continue
        bounds = [x*SCALE for x in op['rect']]
        if bounds[3] < 198:
            items.append((bounds, op['type']))
    return items


def verify(page, openings, widths):
    size = zip(page.rect, (0, 0, 420, 297), strict=True)
    if page.get_images() or max(abs(a*SCALE-b) for a, b in size) > TOL:
        raise ValueError('Размер листа или растр')
    words = Counter(w[4] for w in page.get_text('words'))
    if any(words[o['id']] != 2 for o in openings):
        raise ValueError('Марка на виде и в ведомости')
    rows = rectangles(page)
    blocks, controls, errors = [], [], []
    for i, side in enumerate('NESW'):
        walls = [r for r, _ in rows if (r[0] > 210) == (i % 2) and (r[3] > 113) == (i > 1)
                 and abs(r[3]-r[1]-30) < TOL]
        wall, = walls
        errors.append(abs(wall[2]-wall[0]-widths[i % 2]))
        b, c = expected(openings, side, wall)
        blocks.extend(b)
        controls.extend(c)
    errors.append(error([r for r, t in rows if r[3]-r[1] < 29 and t == 'fs'], blocks))
    errors.append(error([r for r, t in rows if t == 's'], controls))
    if max(errors) > TOL or len(rows) != len(blocks)+len(controls)+4:
        raise ValueError('Масштаб или лишние контуры')
    return dict(blocks=len(blocks), fixed=len(controls), max_delta_paper_mm=round(max(errors), 5))


def main():
    import pymupdf

    files = fingerprints(OUT, ['lev2.svg', 'lev3.svg', 'facades.pdf'])
    index = json.loads((DOC/'passports.json').read_text())['projects']
    checks = {}
    with pymupdf.open(OUT/'facades.pdf') as pdf:
        if len(pdf) != 2:
            raise ValueError('Нужно два листа')
        for n, (key, widths) in enumerate([('lev2', (172, 72)), ('lev3', (60, 100))]):
            name = key+'.json'
            base = ROOT/'passports'
            if compare(base, {name: index[key]['version']}):
                raise ValueError('Паспорт')
            openings = json.loads((base/name).read_text())['openings']
            checks[key] = verify(pdf[n], openings, widths)
    report = dict(files=files, pages=checks)
    (DOC/'proof.json').write_text(json.dumps(report, indent=2)+'\n')
    print(report)


if __name__ == '__main__':
    main()
