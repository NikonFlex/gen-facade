"""F22. Контроль группировки соседей при неизменных проёмах. Все размеры в мм."""
import hashlib
import json
from itertools import combinations, product
from pathlib import Path

from shapely import box, union_all

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.alternatives import VIEW, shell

SIZE = [12600, 8050, 3000, 1850]
TOP, LOW, INSET = 2650, 250, 220
PAIRS = {'outer': (0, 4), 'inner': (1, 3)}
CHOICES = [p for p in combinations(range(5), 2) if p[1] > p[0]+1]
TYPES = [(500, 1900), (850, 1350), (1350, 750)]
SEQUENCE = {'outer': [0, 0, 1, 2, 0, 0], 'inner': [1, 0, 0, 0, 0, 2], 'equal': [0]*6}


def windows(height):
    return [[1300+i*2000, 900, *TYPES[t], 'window'] for i, t in enumerate(SEQUENCE[height])]


def groups(layout):
    if layout not in CHOICES:
        raise ValueError('Нужны две непересекающиеся пары')
    return [(i, i+1) if i in layout else (i,) for i in range(6) if i-1 not in layout]


def region(rects):
    """Площадь, периметр и удвоенные статические моменты прямоугольников."""
    areas = [(b-a)*(d-c) for a, c, b, d in rects]
    return (sum(areas), sum(2*(b-a+d-c) for a, c, b, d in rects),
            sum((a+b)*v for (a, _, b, _), v in zip(rects, areas, strict=True)),
            sum((c+d)*v for (_, c, _, d), v in zip(rects, areas, strict=True)))


def visible(fields, holes):
    area, length, mx, mz = region(fields)
    void, edges, hx, hz = region(holes)
    expected = [area-void, length+edges, mx-hx, mz-hz]
    poly = union_all([box(*f) for f in fields]) - union_all([box(*h) for h in holes])
    actual = [poly.area, poly.length, poly.centroid.x*2*poly.area, poly.centroid.y*2*poly.area]
    if any(abs(a-b) > 0.001 for a, b in zip(expected, actual, strict=True)):
        raise ValueError('Нарушена геометрия областей')
    return dict(zip(('area', 'perimeter', 'momentX2', 'momentZ2'), expected, strict=True))


def measure(row, layout):
    if len(row) != 6 or any(
        w <= 0 or h <= 0 or w % 2 or k != vocab.WINDOW for _, w, _, h, k in row
    ):
        raise ValueError('Некорректные размеры ряда')
    holes = [(x-w//2, z, x+w//2, z+h) for x, w, z, h, _ in row]
    fields = []
    end = 0
    for ids in groups(layout):
        left, right = holes[ids[0]][0]-INSET, holes[ids[-1]][2]+INSET
        if not end < left < right < SIZE[0]:
            raise ValueError('Граница поля')
        last = left
        for i in ids:
            a, z, b, top = holes[i]
            if not (last < a < b < right and LOW < z < top < TOP):
                raise ValueError('Проём вне поля или пересечение')
            last = b
        fields.append((left, LOW, right, TOP))
        end = right
    return dict(fields=fields, metrics=visible(fields, holes))


def distance(row, i):
    _, _, z, h, _ = row[i]
    _, _, v, d, _ = row[i+1]
    return abs(v-z)+abs(v+d-z-h)


def costs(row, room):
    ref = measure(row, PAIRS['outer'])['metrics']
    origin = ref['momentX2'] / (2 * ref['area'])
    for layout in CHOICES:
        detail = measure(row, layout)
        met = detail['metrics']
        shift = met['momentX2'] / (2 * met['area']) - origin
        height = sum(distance(row, i) for i in layout)
        walls = len(set(layout) - set(PAIRS[room]))
        yield dict(layout=list(layout), height=height, walls=walls,
                   shift=round(shift, 3), **detail)


def tied(scores):
    low = min(scores)
    return [list(c) for c, s in zip(CHOICES, scores, strict=True) if s == low]


def combined(items, penalty):
    return tied([r['height']+penalty*r['walls'] for r in items])


def winners(row, room, penalty=1000):
    items = list(costs(row, room))
    return dict(height=tied([r['height'] for r in items]), room=tied([r['walls'] for r in items]),
                combined=combined(items, penalty))


def tradeoff(row, room):
    """Все ничьи на дискретной шкале. Оба конца каждого диапазона включены."""
    result = []
    items = list(costs(row, room))
    for penalty in range(2001):
        chosen = combined(items, penalty)
        if not result or chosen != result[-1]['best']:
            result.append({'from': penalty, 'best': chosen})
        result[-1]['to'] = penalty
    return result


def building(row):
    rows = [[[2500, 1800, 650, 1550, 'window'], [6300, 1100, 0, 2300, 'door'],
             [10100, 1800, 650, 1550, 'window']], [[4100, 1150, 1050, 1050, 'window']],
            [[3300, 2000, 650, 1650, 'window'], [9300, 2000, 650, 1650, 'window']], [],
            row, [], [[6300, 1700, 950, 1300, 'window']], []]
    return dict(size=SIZE, variants=[dict(rows=rows)])


def verify(row, room):
    case = building(row)
    body = shell(case, 0)
    panels = {k: measure(row, p) for k, p in PAIRS.items()}
    if panels['outer']['metrics'] != panels['inner']['metrics']:
        raise ValueError('Различие площади, периметра или центра')
    walls = [(row[i][0]+row[i+1][0])//2 for i in range(5) if i not in PAIRS[room]]
    return dict(parts=len(body), dividers=walls, panels=panels, best=winners(row, room),
                costs=list(costs(row, room)), ranges=tradeoff(row, room))


def probe(row):
    result = []
    for index, dx in product(range(6), (-50, 50)):
        other = [cut.copy() for cut in row]
        other[index][0] += dx
        a, b = [measure(other, p)['metrics'] for p in PAIRS.values()]
        result.append(dict(window=index+1, dx=dx, delta={k: a[k]-b[k] for k in a}))
    return result


def main():
    report = {}
    for height in SEQUENCE:
        row = windows(height)
        cases = {room: verify(row, room) for room in PAIRS}
        report[height] = dict(rows=building(row)['variants'][0]['rows'],
                              cases=cases, drift=probe(row))
    data = dict(size=SIZE, schemes=PAIRS, examples=report)
    encoded = json.dumps(data, sort_keys=True, indent=2).encode()+b'\n'
    (VIEW/'grouping.json').write_bytes(encoded)
    Path('docs/hybrid/grouping.json').write_bytes(encoded)
    print(hashlib.sha256(encoded).hexdigest())


if __name__ == '__main__':
    main()
