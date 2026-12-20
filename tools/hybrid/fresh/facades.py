"""F30. Линейные контуры на фасадах Lev, лист 04. Координаты в pt, затем мм."""
from collections import defaultdict

from shapely import box

from tools.hybrid.fresh import vocab

SCALE = 72 / 2540
ORDER = {'lev2': 'NESW', 'lev3': 'ENWS'}


def lines(page):
    for o in page.get_drawings():
        if o['type'] != 's' or abs(o['width']-.283465) > .001 or len(o['items']) != 1:
            continue
        if o['items'][0][0] == vocab.PDF_LINE:
            yield tuple(o['rect'])


def normalize(edge):
    x, y, a, b = edge
    return min(x, a), min(y, b), max(x, a), max(y, b)


def outlines(edges):
    """Две стойки от углов одного верха до одной отметки. У двери низ не обязателен."""
    vertical, horizontal = [], []
    for edge in edges:
        x, y, a, b = normalize(edge)
        if a-x < .01 and 1000*SCALE < b-y < 2900*SCALE:
            vertical.append((x, y, b))
        if b-y < .01 and 300*SCALE < a-x < 3000*SCALE:
            horizontal.append((x, y, a))

    def ends(x, y):
        return [v for u, t, v in vertical if abs(x-u) < .01 and abs(y-t) < .01]

    for x, y, a in horizontal:
        for b in ends(x, y):
            if any(abs(b-c) < .01 for c in ends(a, y)):
                yield x, y, a, b


def frames(edges):
    """Внешняя линия и вложенные контуры, без интерпретации как строительного блока."""
    items = sorted(set(outlines(edges)), key=lambda r: -box(*r).area)
    groups = []
    for item in items:
        parents = [g for g in groups if box(*g[0]).buffer(.01).covers(box(*item))]
        if len(parents) > 1:
            raise ValueError('Пересечение рамок')
        if parents:
            parents[0].append(item)
        else:
            groups.append([item])
    return sorted(groups)


def floors(key, strokes):
    datum, = [b for x, y, a, b in strokes if a < 215 and a-x > 25 and b-y < .01 and 270 < y < 285]
    if key == 'lev2':
        return [datum, None]
    lower, = [b for x, y, a, b in strokes if a < 215 and a-x > 25 and b-y < .01 and 575 < y < 585]
    return [datum, lower]


def register(key, strokes, size):
    clad = [(y, x) for x, y, a, b in strokes
            if a-x < .01 and abs(b-y-92.4) < .45 and y < 560]
    if len(clad) != 8:
        raise ValueError('Не найдены восемь граней облицовки')
    levels = floors(key, strokes)
    for i, side in enumerate(ORDER[key]):
        pairs = sorted((x, y) for y, x in clad if (y > 400) == (i >= 2))
        (left, top), (right, end) = pairs[(i % 2)*2:][:2]
        if abs(top-end) > .01:
            raise ValueError(side)
        floor = levels[i//2]
        if floor is None:
            floor = top + levels[0] - min(clad)[0]
        length = size[side in 'EW']*1000
        yield side, dict(centre=(left+right)/2, floor=floor, length=length,
                         clad_extra=(right-left)/SCALE-length,
                         floor_transferred=levels[i//2] is None)


def convert(edge, ref):
    x, y, a, b = edge
    dx = ref['length']/2-ref['centre']/SCALE
    return x/SCALE+dx, (ref['floor']-b)/SCALE, a/SCALE+dx, (ref['floor']-y)/SCALE


def extract(key, page, size):
    strokes = list(lines(page))
    result = {}
    groups = frames(e for e in strokes if 180 < e[1] and e[3] < 630)
    for side, ref in register(key, strokes, size):
        selected = []
        for g in groups:
            outer = convert(g[0], ref)
            if 0 < outer[0] and outer[2] < ref['length'] and -100 < outer[1] < outer[3] < 3000:
                selected.append(dict(bounds_pt=g[:2], lines=[convert(v, ref) for v in g[:2]]))
        result[side] = dict(datum=ref, frames=selected)
    if sum(len(r['frames']) for r in result.values()) != len(groups):
        raise ValueError('Есть рамка вне границ вида либо неоднозначная привязка')
    return result


def mirror(r, width):
    a, b, x, y = r
    return width-x, b, width-a, y


def residual(a, b):
    # Измерение рисунка минус проекция модели.
    diff = [u-v for u, v in zip(a, b, strict=True)]
    left, low, right, high = diff
    x, y = box(*a), box(*b)
    return dict(edges=diff, axis=(left+right)/2, width=right-left,
                height=high-low, iou=(x & y).area/(x | y).area)


def match(refs, observed):
    left, right = defaultdict(list), defaultdict(list)
    for key, rect in refs.items():
        for i, other in enumerate(observed):
            if abs(residual(rect, other)['axis']) < 300:
                left[key].append(i)
                right[i].append(key)
    pairs = {k: v[0] for k, v in left.items() if len(v) == 1 and len(right[v[0]]) == 1}
    return dict(pairs=pairs, missing=sorted(set(refs)-set(left)),
                extra=sorted(set(range(len(observed)))-set(right)),
                ambiguous=sorted(set(left)-set(pairs)))


def summary(views):
    data = [v for r in views.values() for v in r['marks'].values()]
    windows = [v for v in data if v['kind'] == vocab.WINDOW]
    details = dict(windows=len(windows), blocks=len(data),
                   mirrored_matches=sum(len(r['mirror']['pairs']) for r in views.values()),
                   axis_max_mm=max(abs(v['outer']['axis']) for v in data),
                   width_delta_max_mm=max(abs(v['outer']['width']-140) for v in windows))
    for k in ('inner', 'outer', 'fixed_inner', 'fixed_outer'):
        scores = [v[k]['iou'] for v in windows]
        details[k] = dict(min=min(scores), max=max(scores),
                          at50=sum(x >= .5 for x in scores), at75=sum(x >= .75 for x in scores),
                          at90=sum(x >= .9 for x in scores))
    return details
