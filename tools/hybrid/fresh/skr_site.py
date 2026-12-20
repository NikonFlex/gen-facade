"""F11a. Парное чтение планов и трёх новых видов Vitsippan, координаты снаружи."""
import csv
import hashlib
import json
from pathlib import Path

import numpy

from tools.hybrid.fresh import skr, vocab

DIR = skr.DIR / 'site'
REGISTRY = Path('docs/hybrid/skr-site.tsv')
EXTENT, SPAN, RETREAT = 4., 5.62, .30
INTERNAL = ('E1.2', 'E1.3')
VIEWS = {'N': (0, 571.11, 508.32), 'S': (1, 533.01, 654.42), 'E': (1, 533.04, 295.56)}
# Координаты трёх выпусков стен и низа облицовки в PDF A-05 и A-06.
REFERENCE = {'VN': (277.05, 508.32), 'VS': (713.73, 654.42), 'VE': (498.45, 295.56)}


def pages(key):
    import pymupdf

    with REGISTRY.open() as stream:
        row, = [v for v in csv.DictReader(stream, delimiter='\t') if v['key'] == key]
    path = DIR / f'{key}.pdf'
    if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
        raise ValueError(f'Другая редакция {key}')
    with pymupdf.open(path) as doc:
        if len(doc) != int(row['pages']):
            raise ValueError('Неполный комплект')
        yield from doc


def street(corners, road, scale):
    ne, nw, se, sw = corners
    delta = road[1] - road[0]
    normal = numpy.array([-delta[1], delta[0]]) / numpy.linalg.norm(delta)
    pairs = dict(N=(nw, ne), E=(ne, se), S=(se, sw), W=(sw, nw))
    distance = {k: abs(float(normal @ ((a+b)/2 - road[0])))/scale for k, (a, b) in pairs.items()}
    norm = numpy.linalg.norm
    return dict(nearest=min(distance, key=distance.get), distance=distance,
                width=float(norm(ne-nw)/scale), depth=float(norm(ne-se)/scale))


def site():
    page_iter = pages('landscape')
    page = next(page_iter)
    matrix = page.rotation_matrix
    # A-02, 1:200. Сторона улицы определена по подписи и длинной кромке у въезда.
    paths = page.get_drawings()
    rings = [points for p in paths if round(p['width'] or 0, 2) == .54
             for kind, points, *_ in p['items'] if kind == 'qu' and p['rect'].get_area() > 20000]
    ring, = rings
    corners = numpy.array([tuple(pt * matrix) for pt in ring])
    line, = [[tuple(pt * matrix) for pt in items] for p in paths
             for kind, *items in p['items'] if kind == vocab.PDF_LINE and p['rect'].width > 400
             and abs((items[0]*matrix).x - 203.13) < .1]
    result = street(corners, numpy.asarray(line), skr.SCALE/2)
    if abs(result['width']-skr.LENGTH) > .1 or abs(result['depth']-skr.DEPTH) > .1:
        raise ValueError('Неверная привязка ситуационного плана')
    return dict(result, road=line, corners=corners.tolist())


def exterior(edges):
    result = {}
    for key in REFERENCE:
        length = SPAN if key == 'VE' else EXTENT
        pair, = skr.gaps(edges[key], length, key in ('VN', 'VE'))
        result[key] = pair
    return result


def extension(page):
    edges = {k: set() for k in REFERENCE}
    for (x, y), (a, b) in skr.lines(page):
        if abs(abs(x-a)-8.8) < .2 and abs(max(x, a)-782.55) < .1:
            edges['VE'].add((y-283.32)/skr.SCALE)
        if abs(abs(y-b)-8.8) < .2 and 670 < x < 773 and abs(x-a) < .1:
            for side, expected in [('VN', 283.32), ('VS', 433.86)]:
                if abs(min(y, b)-expected) < .1:
                    edges[side].add((x-669.21)/skr.SCALE)
    return exterior(edges)


def original():
    data = list(skr.openings())
    skr.section(data)
    return {o['id']: o for o in data}


def plans():
    old = original()
    result = {}
    for level, page in enumerate(pages('add-plan')):
        for side, pairs in skr.plan(page):
            for i, gap in enumerate(pairs, 1):
                key = f'{side}{level+1}.{i}'
                previous = old[key]
                delta = [(b-a)*1000 for a,b in zip(previous['gap'], gap, strict=True)]
                result[key] = dict(gap=gap, delta_mm=[round(d, 1) for d in delta])
        if not level:
            extra = extension(page)
    if result.keys() != old.keys():
        raise ValueError('Не все исходные места опознаны')
    return old, result, extra


def panes(page, side):
    # Северный блок дан тремя видимыми рамами, южный и восточный — общим контуром.
    matrix = page.rotation_matrix
    rects = []
    for path in page.get_drawings():
        width = round(path['width'] or 0., 2)
        x, y, a, b = path['rect'] * matrix
        if width == .36 and side == 'VN' and 295<x<355 and 448<y<449 and 24<a-x<25 and 15<b-y<17:
            rects.append((x, y, a, b))
        if width == .36 and side == 'VE' and 525<x<526 and 235<y<236 and 105<a-x<106:
            rects.append((x, y, a, b))
        if width == .54 and side == 'VS' and 726<x<727 and 594<y<595 and 78<a-x<79:
            rects.append((x, y, a, b))
    return sorted(set(rects))


def coordinates(rect, ref, level):
    left, base = ref
    floor = base - .54 - level * skr.PITCH * skr.SCALE
    x, y, a, b = rect
    return tuple(round(z / skr.SCALE, 5) for z in (x - left, a - left, floor - b, floor - y))


def veranda(page, side, gap):
    frames = [coordinates(r, REFERENCE[side], 0) for r in panes(page, side)]
    if len(frames) != (3 if side == 'VN' else 1):
        raise ValueError(f'Изменилось число рам {side}')
    frame = frames[0][0], frames[-1][1], min(r[2] for r in frames), max(r[3] for r in frames)
    kind = 'glazed_door' if side == 'VS' else 'window'
    return dict(id=side+'1.1', wall=side, level=0, kind=kind, panes=frames, divisions=4
                if side == 'VE' else 3, source='addition', **skr.compare(gap, frame))


def measure():
    _, updated, gaps = plans()
    new = {}
    for page in pages('add-facades'):
        for side in (['VN'] if page.number == 0 else ['VS', 'VE']):
            o = veranda(page, side, gaps[side])
            new[o['id']] = o
    return dict(site=site(), revised=updated, new=new)


def main():
    result = measure()
    updated, new = result['revised'], result['new']
    (DIR/'geometry.json').write_text(json.dumps(result, indent=2, allow_nan=False))
    print(result['site'])
    print({k:v['delta_mm'] for k,v in updated.items() if max(map(abs,v['delta_mm']))>5})
    print({k:(v['gap'],v['frame'],v['flags']) for k,v in new.items()})


if __name__ == '__main__':
    main()
