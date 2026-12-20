"""Специально сконструированные задачи неидентифицируемости. Все длины в метрах."""
import json
from itertools import product

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.envelope import collisions
from tools.hybrid.fresh.extract import ROOT
from tools.hybrid.fresh.generate import violations
from tools.hybrid.fresh.rebuild import walls
from tools.hybrid.fresh.volume import build_wall

DIR = ROOT / 'twins'
SIDES = 'SENW'
STANDARD = (.75, 2.25)
HIGH = (1.65, 2.45)
TALL = (.05, 2.45)
THICKNESS = .25


def spans(index, level, side):
    n = SIDES.index(side)
    if side == 'S' and not level:
        return [.8] * 5
    count = 1 + (index + 2 * level + n) % (3 if n % 2 else 4)
    if side == 'N' and level and index % 2:
        count = 5
    return [1.2 if (i + index + n) % 4 else 1.5 for i in range(count)]


def fixture(index):
    rows = []
    pitch = 2.8 + (index % 3) * .2
    for level, side in product((0, 1), SIDES):
        length = 10 + 1.2 * (index % 6) if side in 'SN' else 7 + index // 6
        doors = [dict(offset=1., width=1., role='door')] if side == 'W' and not level else []
        start = 1.5 if doors else 0
        widths = spans(index, level, side)
        step = (length - start) / len(widths)
        windows = [dict(offset=round(start + step * (i + .5), 6), width=w)
                   for i, w in enumerate(widths)]
        rows.append(dict(length=length, pitch=pitch, level=level, side=side,
                         edge=pitch, peak=pitch, windows=windows, doors=doors))
    return rows


def schemes(rows):
    items = [row for row in rows for _ in row['windows']]
    result = dict(uniform=[STANDARD] * len(items))
    for level in (0, 1):
        result[f'tall_{level}'] = [TALL if r['level'] == level else STANDARD for r in items]
    result['band'] = [HIGH if r['side'] == 'S' and not r['level'] else STANDARD for r in items]
    for side in SIDES:
        result[f'high_{side}'] = [HIGH if r['side'] == side else STANDARD for r in items]
    return result


def pieces(row, wall, labels):
    inset = THICKNESS if wall['id'] in 'EW' else 0.
    cuts = []
    for gap in row['windows']:
        i, (sill, top) = next(labels)
        w = dict(gap, sill=sill, height=top - sill)
        if violations(row, w):
            raise ValueError('Окно не проходит проверку границ')
        cuts.append(dict(w, id=f'w{i}', offset=w['offset'] - inset, rooms=[], kind='window'))
    for door in row['doors']:
        cuts.append(dict(door, sill=0., height=2.1, offset=door['offset'] - inset,
                         rooms=[], id='entry', kind='door'))
    config = dict(floor_to_floor=row['pitch'], wall_height=row['pitch'])
    yield from build_wall(config, wall, cuts, {})


def geometry(rows, values):
    width, depth = (row['length'] for row in rows[:2])
    labels = enumerate(values)
    for level in (0, 1):
        ring = list(walls(level, (width, depth, THICKNESS)))
        for wall, row in zip(ring, rows[4 * level:4 * level + 4], strict=True):
            if (row['side'], row['level']) != (wall['id'], level):
                raise ValueError('Иной порядок сторон')
            yield from pieces(row, wall, labels)
    if next(labels, None) is not None:
        raise ValueError('Лишняя метка')


def validate_shell(rows, values):
    boxes = list(geometry(rows, values))
    if sum(b['kind'] == vocab.GLASS for b in boxes) != len(values):
        raise ValueError('Потерян проём')
    if any(collisions(boxes).values()):
        raise ValueError('Коллизия в оболочке')
    return True


def main():
    DIR.mkdir(exist_ok=True)
    count = 0
    for i in range(24):
        rows = fixture(i)
        answers = schemes(rows)
        if len(set(map(tuple, answers.values()))) != len(answers):
            raise ValueError('Повтор варианта')
        for labels in answers.values():
            validate_shell(rows, labels)
            count += 1
        for kind, data in [('plan', rows), ('answers', answers)]:
            (DIR / f'{kind}-{i:02}.json').write_text(json.dumps(data, allow_nan=False))
    print(count, 'shells')


if __name__ == '__main__':
    main()
