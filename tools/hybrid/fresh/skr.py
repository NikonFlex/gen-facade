"""Полуавтоматический разбор листов SKR Vitsippan A-03…07. Метры, Z вверх."""
import hashlib
import json
from collections import defaultdict

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.extract import ROOT

DIR = ROOT / 'skr'
SHA = {
    'plan': '454a6af19f53358192f767ad90a0bb7037ab8331b275b12e337be3b3eb9c5ae4',
    'facades': '2f3fc00f51e4a9c7ea663aad3bc078da5a976d4f589de47bc1ccf155eb126346',
    'section': '65e4aa732e80d5d16619b539966fbb76e9a47d41ec1fcf3c14e56f937308d9b2',
}
SCALE = 72 / 2.54
LENGTH, DEPTH, PITCH = 12.8, 9.4, 2.9
# Метки листов, центр проекции, нижний край облицовки; последний на 0.54 pt ниже пола по A-05.
VIEWS = {'W': (0, 528.90, 295.56), 'N': (0, 528.87, 654.48),
         'E': (1, 522.66, 295.56), 'S': (1, 522.69, 654.42)}
# Ручная классификация по дугам на A-03/04, слева направо снаружи.
LABELS = {'W': ('dw', 'wfw'), 'N': ('wwdww', 'www'),
          'S': ('www', 'www'), 'E': ('fwf', 'wfw')}
TYPES = {'w': 'window', 'd': 'door', 'f': 'glazed_door'}


def sheets(name):
    import pymupdf

    path = DIR / f'{name}.pdf'
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA[name]:
        raise ValueError(f'Незнакомая редакция {path}')
    with pymupdf.open(path) as doc:
        yield from doc


def gaps(edges, length, reverse):
    values = sorted(length - x if reverse else x for x in edges)
    if len(values) % 2:
        raise ValueError('Непарный торец стены')
    return list(zip(values[::2], values[1::2], strict=True))


def lines(page):
    for path in page.get_drawings():
        if round(path['width'] or 0, 2) != .54:
            continue
        for kind, *items in path['items']:
            if kind == vocab.PDF_LINE:
                yield [tuple(round(v, 2) for v in point * page.rotation_matrix) for point in items]


def plan(page):
    edges = defaultdict(set)
    for (x, y), (a, b) in lines(page):
        # Торец у наружной грани, включая косой откос на втором этаже.
        if abs(abs(b - y) - 8.8) < .2 and abs(x - a) < 1:
            if abs(min(y, b) - 274.8) < .1:
                edges['N'].add(x if y < b else a)
            if abs(max(y, b) - 541.32) < .1:
                edges['S'].add(x if y > b else a)
        if abs(abs(a - x) - 8.8) < .2 and abs(y - b) < 1:
            if abs(min(x, a) - 306.33) < .1:
                edges['W'].add(y if x < a else b)
            if abs(max(x, a) - 669.21) < .1:
                edges['E'].add(y if x > a else b)
    for side in VIEWS:
        start, length = (306.33, LENGTH) if side in 'NS' else (274.8, DEPTH)
        yield side, gaps([(x - start) / SCALE for x in edges[side]], length, side in 'NE')


def outer_frames(rectangles):
    def inside(r, s):
        return r != s and s[0] <= r[0] and s[1] <= r[1] and r[2] <= s[2] and r[3] <= s[3]

    return sorted(set(r for r in rectangles if not any(inside(r, s) for s in rectangles)))


def frames(page):
    candidates = []
    for path in page.get_drawings():
        if round(path['width'] or 0, 2) != .36 or len(path['items']) != 1:
            continue
        x, y, a, b = path['rect'] * page.rotation_matrix
        if 14 < a - x < 90 and 14 < b - y < 75:
            candidates.append((x, y, a, b))
    return outer_frames(candidates)


def elevation(rectangles, side, level):
    _, mid, base = VIEWS[side]
    length = LENGTH if side in 'NS' else DEPTH
    left = mid - length / 2 * SCALE
    floor = base - .54 - level * PITCH * SCALE
    for x, y, a, b in rectangles:
        if left <= x and a <= 2 * mid - left and 0 < (floor - y) / SCALE < PITCH:
            yield tuple(round(z / SCALE, 5) for z in (x - left, a - left, floor - b, floor - y))


def compare(gap, frame):
    lo, hi = gap
    a, b, sill, top = frame
    center_mm = round(500 * (a + b - lo - hi), 1)
    width_mm = round(1000 * (b - a - hi + lo), 1)
    flags = []
    if abs(center_mm) > 10:
        flags.append('axis')
    if abs(width_mm) > 60:
        flags.append('width')
    if sill < 0 or top > PITCH:
        flags.append('floor')
    return dict(gap=gap, frame=frame, offset=(lo + hi) / 2, width=hi - lo,
                sill=max(0, sill), height=top - max(0, sill), flags=flags,
                center_mm=center_mm, width_mm=width_mm)


def openings():
    views = [frames(page) for page in sheets('facades')]
    for level, page in enumerate(sheets('plan')):
        for side, pairs in plan(page):
            rects = list(elevation(views[VIEWS[side][0]], side, level))
            labels = LABELS[side][level]
            if len(pairs) != len(rects) or len(pairs) != len(labels):
                raise ValueError(f'{side}{level}: {len(pairs)}, {len(rects)}, {len(labels)}')
            for i, (gap, rect, label) in enumerate(zip(pairs, rects, labels, strict=True), 1):
                yield dict(id=f'{side}{level + 1}.{i}', level=level, wall=side,
                           kind=TYPES[label], **compare(gap, rect))


def cross_check(data, target, x, bounds):
    side, level = target
    local = LENGTH - x if side == 'N' else x
    matched = [o for o in data if (o['wall'], o['level']) == target
               and o['gap'][0] < local < o['gap'][1]]
    if len(matched) != 1:
        raise ValueError(f'Сечение {target} попало в {len(matched)} проёмов')
    o = matched[0]
    o['section'] = bounds
    o['section_mm'] = [round((a - b) * 1000, 1)
                       for a, b in zip(o['frame'][2:], bounds, strict=True)]
    if max(map(abs, o['section_mm'])) > 60:
        o['flags'].append('section')


def section(data):
    # Стрелка А–А смотрит на восток. Слева в разрезе — северный фасад.
    cuts = defaultdict(set)
    for page in sheets('section'):
        for (x, y), (a, b) in lines(page):
            if y != b or not 330 < y < 470 or abs(abs(a - x) - 8.8) > .2:
                continue
            for side, edge in [('N', 383.55), ('S', 641.25)]:
                if abs(min(x, a) - edge) < .1:
                    cuts[side].add(y)
    for side in 'NS':
        if len(cuts[side]) != 4:
            raise ValueError(f'Неполный разрез {side}')
        for level, axis in enumerate([591.57, 591.63]):
            bottom, top = sorted(cuts[side], reverse=True)[2 * level:2 * level + 2]
            floor = 482.10 - level * PITCH * SCALE
            bounds = [(floor - y) / SCALE for y in (bottom, top)]
            cross_check(data, (side, level), (axis - 306.33) / SCALE, bounds)


def main():
    data = list(openings())
    section(data)
    for item in data:
        print(item['id'], item['kind'], item['center_mm'], item['width_mm'],
              item.get('section_mm'), item['flags'])
    (DIR / 'observations.json').write_text(json.dumps(data, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
