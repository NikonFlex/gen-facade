"""Штампы, подписи и размерные цепи двух рабочих проектов Jiri Lev, architect."""
import hashlib
import json
import re
from itertools import accumulate

from tools.hybrid.fresh.extract import ROOT

DIR = ROOT / 'lev'
SHA = {2: 'b7096af92266eceabf8a664d0643c3d020d64d84018c08e998e4c476ca93a220',
       3: '0c7dc0e7361290d33b997c165c3aa1c774167f6246e93be5d5e258c4f0b9ab28'}

# Вручную указаны строки размерных цепей (пункты PDF), порядок марок и поворот листа.
# На горизонтали читаем слева направо, на вертикали сверху вниз.
LAYOUT = {
    2: [('S', 0, 634, 'W06 W05 D01 W04 W03'), ('E', 1, 927, 'W02'),
        ('N', 0, 151, 'W08 W09 W10 D02 W01'), ('W', 1, 239, 'W07 D03')],
    3: [('E', 0, 549, 'W101 D101 W102'), ('N', 1, 794, 'W103'),
        ('W', 0, 220, 'W105 W104 D102'), ('S', 1, None, '')]}
TOTALS = {2: (17200, 7200), 3: (10000, 6000)}


def chain(values, total, edges, reverse):
    error = sum(values) - total
    if not values or min(values) <= 0 or abs(error) > 1 or (edges and len(values) % 2 == 0):
        raise ValueError('Не замыкается размерная цепь')
    marks = list(accumulate(values))[:-1]
    if edges:
        centres = [(a + b) / 2 for a, b in zip(marks[::2], marks[1::2], strict=True)]
        gaps = values[1::2]
    else:
        centres = marks
        gaps = [None] * len(centres)
    if reverse:
        centres = [total - x for x in centres]
    return dict(values_mm=values, error_mm=error, centres_mm=centres, gaps_mm=gaps)


def cell(words, x, y):
    items = [s for u, v, s in words if abs(x - u) < 2 and abs(y - v) < 2]
    if len(items) != 1:
        raise ValueError(f'Пропуск или спорная подпись {x} {y}')
    return items[0].replace(',', '')


def dimensions(label):
    a, b = map(int, label.split('×'))
    if min(a, b) <= 0:
        raise ValueError('Отрицательный или пустой габарит')
    return [a, b]


def schedule(words, page):
    out = {}
    for x, y, key in words:
        if not re.fullmatch('[WD][0-9]+', key):
            continue
        if key in out:
            raise ValueError(f'Повтор марки {key}')
        a = cell(words, x, y + 10)
        b = cell(words, x, y + 20)
        if key.startswith('W'):
            row = dict(unit=dimensions(a), sill=int(b), leaf=None)
        else:
            row = dict(unit=dimensions(b), sill=None, leaf=dimensions(a))
        out[key] = dict(row, page=page, at_pt=[x, y])
    return out


def alignment(frames):
    def spread(k):
        values = [b[k] for b in frames]
        return round(max(values) - min(values), 4)

    return dict(top_spread_pt=spread(1), bottom_spread_pt=spread(3))


def outermost(rects):
    return [b for b in rects if not any(a != b and a[0] <= b[0] and a[1] <= b[1]
            and a[2] >= b[2] and a[3] >= b[3] for a in rects)]


def north_check(page):
    # На северном виде исключаем дверь по положению между W01 и W10.
    frames = []
    for path in page.get_drawings():
        b = path['rect']
        if path['fill'] != (0., 0., 0.) or not (185 < b.x0 < 650 and 185 < b.y0 < 230):
            continue
        if 52 < b.height < 95 and b.width > 15 and not 300 < b.x0 < 380:
            frames.append(list(b))
    frames = outermost(frames)
    if len(frames) != 4:
        raise ValueError('Не найдены четыре внешние рамки')
    return dict(alignment(frames), bounds_pt=frames, page=4)


def read_table(doc):
    records = {}
    for page in [8, 9]:
        words = [(x, y, label) for x, y, _, _, label, *_ in doc[page - 1].get_text('words')]
        rows = schedule(words, page)
        if not rows or set(records).intersection(rows):
            raise ValueError('Состав ведомости не определён')
        records.update(rows)
    return records


def side_data(plan, number, item):
    side, axis, band, names = item
    span = TOTALS[number][axis]
    if f'{span:,}' not in {s[2] for s in plan}:
        raise ValueError('Нет отметки габарита')
    if band is None:
        return dict(side=side, span=span, keys=[], centres_mm=[], gaps_mm=[])
    cells = sorted((p[axis], int(p[2].replace(',', ''))) for p in plan
                   if abs(p[1 - axis] - band) < 1 and re.fullmatch('[0-9,]+', p[2]))
    dims = chain([v for _, v in cells], span, number == 3, item in LAYOUT[number][1:3])
    return dict(dims, side=side, span=span, keys=names.split(), band_pt=band)


def combine(sides, table, plan):
    found = {}
    for side in sides:
        for key, x, gap in zip(side['keys'], side['centres_mm'], side['gaps_mm'], strict=True):
            if key in found or sum(p[2] == key for p in plan) != 1:
                raise ValueError(f'Нет единственной привязки {key}')
            row = table[key]
            found[key] = dict(row, side=side['side'], centre=x, gap=gap,
                              gap_delta=None if gap is None else gap - row['unit'][0])
    if {k for k in table if k.startswith('W')} != {k for k in found if k.startswith('W')}:
        raise ValueError('Не все окна привязаны к сторонам')
    return found


def read(number):
    import pymupdf

    path = DIR / f'house{number}.pdf'
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA[number]:
        raise ValueError('Редакция комплекта изменилась')
    with pymupdf.open(path) as doc:
        table = read_table(doc)
        plan = [((x + a) / 2, (y + b) / 2, label)
                for x, y, a, b, label, *_ in doc[2].get_text('words')]
        sides = [side_data(plan, number, item) for item in LAYOUT[number]]
        openings = combine(sides, table, plan)
        check = north_check(doc[3]) if number == 2 else None
    return dict(sha256=SHA[number], sheets=[3, 4, 8, 9], sides=sides, openings=openings,
                north=check, interior_doors=sorted(set(table) - set(openings)))


def main():
    result = {n: read(n) for n in LAYOUT}
    for n, data in result.items():
        print(n, 'frames', data['north'])
        for key, row in data['openings'].items():
            print(key, row['side'], row['centre'], row['gap'], row['unit'], row['sill'])
    (DIR / 'observations.json').write_text(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
