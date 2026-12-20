"""Модель оболочки SKR по плану, разрезу и четырём фасадам для проверочной смотрелки."""
import json
import math
from collections import Counter

from tools.hybrid.fresh.skr import DEPTH, DIR, LENGTH, PITCH, SCALE, VIEWS, sheets
from tools.hybrid.fresh.volume import VIEW, build_wall

THICKNESS = .31
EAVE = (482.10 - 316.08) / SCALE
RIDGE = (482.10 - 261.48) / SCALE
SOURCE = 'https://skr.se/byggandeochbostaderplanering/exempelritningarforbygglov.9178.html'


def walls(level, dimensions=(LENGTH, DEPTH, THICKNESS), names="SENW"):
    x, y, t = dimensions
    # Торцы подрезаны на толщину продольных стен, чтобы в углах не было двойного объёма.
    for side, start, end in [
        (names[0], (0., t / 2), (x, t / 2)), (names[1], (x - t / 2, t), (x - t / 2, y - t)),
        (names[2], (x, y - t / 2), (0., y - t / 2)), (names[3], (t / 2, y - t), (t / 2, t)),
    ]:
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = math.hypot(dx, dy)
        yield dict(id=side, level=level, x1=start[0], y1=start[1], x2=end[0], y2=end[1],
                   thickness=t, exterior=True, normal=[dy / length, -dx / length])


def parts(wall, data):
    level, side = wall['level'], wall['id']
    config = dict(floor_to_floor=PITCH, wall_height=EAVE - PITCH if level else PITCH)
    inset = THICKNESS if side in 'EW' else 0
    cuts = [dict(o, offset=o['offset'] - inset, rooms=[]) for o in data.values()
            if o['level'] == level and o['wall'] == side]
    for part in build_wall(config, wall, cuts, {}):
        if 'id' in part:
            part['observation'] = data[part['id']]
        yield part


def roof():
    # Габарит скатов по A-05. Вынос торцов по внешнему контуру кровли A-04.
    half = DEPTH / 2
    overhang = (383.55 - 369.39) / SCALE
    slope = (RIDGE - EAVE) / half
    return dict(width=LENGTH, depth=DEPTH, eave=EAVE, ridge=RIDGE, overhang=overhang,
                degrees=math.degrees(math.atan(slope)), thickness=THICKNESS)


def evidence():
    # Вырезки в исходных координатах PDF, 3 пикселя на пункт.
    import pymupdf

    for page in sheets('facades'):
        for side, (index, mid, base) in VIEWS.items():
            if index != page.number:
                continue
            clip = pymupdf.Rect(mid - 205, base - 252, mid + 205, base + 14)
            page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=clip).save(VIEW / f'{side}.png')
    for page in sheets('section'):
        clip = pymupdf.Rect(320, 227, 820, 521)
        page.get_pixmap(matrix=pymupdf.Matrix(3, 3), clip=clip).save(VIEW / 'section.png')


def main():
    data = {o['id']: o for o in json.loads((DIR / 'observations.json').read_text())}
    shell = [w for level in range(2) for w in walls(level)]
    boxes = [part for w in shell for part in parts(w, data)]
    if Counter(b['id'] for b in boxes if 'id' in b) != Counter(data.keys()):
        raise ValueError('Проём продублирован или потерян')
    house = dict(id='vitsippan', title='Vitsippan 1:1 · Швеция', levels=2, pitch=PITCH,
                 height=EAVE, roof=roof(), walls=shell, boxes=boxes, rooms=[], source=SOURCE,
                 origin=dict(x='plan', z='measured_elevation', roof='section', label='manual'),
                 stratum='permit_example', family_id='SKR-Vitsippan', scale=SCALE)
    VIEW.mkdir(parents=True, exist_ok=True)
    evidence()
    (VIEW / 'skr.json').write_text(json.dumps(house, allow_nan=False))
    print(len(data), Counter(o['kind'] for o in data.values()), house['roof'])
    print(Counter(f for o in data.values() for f in o['flags']))


if __name__ == '__main__':
    main()
