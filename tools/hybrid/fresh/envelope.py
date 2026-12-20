"""Контроль геометрии 20Vision по контуру комнат и телам стен. Координаты в мм."""
from collections import defaultdict

import numpy
import shapely


def tile(room):
    x, y, w, h = (round(room['cell'][k] * 1000) for k in 'xywh')
    return room['level'], room['outdoor'], x, y, x + w, y + h


def face(w, rooms):
    inside = [rooms[k] for k in w['rooms'] if not rooms[k]['outdoor']]
    if len(inside) != 1:
        raise ValueError('Неоднозначная внешняя нормаль')
    _, _, *bounds = tile(inside[0])
    a, b = [[round(w[k + i] * 1000) for k in 'xy'] for i in '12']
    if sum(x == y for x, y in zip(a, b, strict=True)) != 1:
        raise ValueError('Нужны ортогональные участки ненулевой длины')
    q = int(a[1] == b[1])
    sign = 1 if 2 * a[q] > bounds[q] + bounds[q + 2] else -1
    t = round(w['thickness'] * 1000)
    if 2 * a[q] + sign * t != 2 * bounds[q + 1 + sign]:
        raise ValueError('Грань и комната не совпали')
    a[q] = b[q] = bounds[q + 1 + sign]
    normal = [0, 0]
    normal[q] = sign
    return shapely.LineString([a, b]), tuple(normal)


def boundary(walls, rooms):
    index = {r['id']: r for r in rooms}
    cells = [shapely.box(*tile(r)[2:]) for r in rooms if not r['outdoor']]
    floor = shapely.union_all(cells, grid_size=1)
    pairs = [face(w, index) for w in walls if w['exterior']]
    edges = [e for e, _ in pairs]
    trace = shapely.union_all(edges, grid_size=1)
    return dict(missing_mm=floor.boundary.difference(trace).length,
                extra_mm=trace.difference(floor.boundary).length,
                duplicate_mm=sum(e.length for e in edges) - trace.length,
                room_overlap_mm2=sum(c.area for c in cells) - floor.area,
                directions=len({n for _, n in pairs}), outside_walls=len(pairs))


def contact_pairs(boxes):
    # Проверяем положительный объём после округления граней. Касание на плоскости допустимо.
    center = numpy.array([b['pos'] for b in boxes])
    half = numpy.array([b['size'] for b in boxes]) / 2
    low, high = (numpy.rint(a * 1000).astype(int) for a in (center - half, center + half))
    if (low >= high).any():
        raise ValueError('Пустое тело')
    overlap = numpy.minimum(high[:, None], high) - numpy.maximum(low[:, None], low)
    for i, j in zip(*numpy.where(numpy.triu((overlap > 0).all(axis=2), 1)), strict=True):
        yield boxes[i], boxes[j], overlap[i, j].tolist()


def collisions(boxes):
    blocked, cross, joints = set(), set(), set()
    intrusions = []
    for a, b, extent in contact_pairs(boxes):
        pair = tuple(sorted((a['wall'], b['wall'])))
        if pair[0] == pair[1]:
            raise ValueError('Самопересечение стены')
        cuts = [p['id'] for p in (a, b) if 'id' in p]
        if len(cuts) == 2:
            cross.add(tuple(sorted(cuts)))
        elif cuts:
            blocked.update(cuts)
            opening, obstacle = (a, b) if 'id' in a else (b, a)
            intrusions.append(dict(opening=opening['id'], host=opening['wall'],
                                   obstacle=obstacle['wall'], overlap_mm=extent))
        else:
            joints.add(pair)
    return dict(corner_pairs=len(joints), blocked=sorted(blocked), cross=sorted(cross),
                intrusions=intrusions)


def inspect_levels(d, boxes):
    rooms, walls, parts = defaultdict(list), defaultdict(list), defaultdict(list)
    for items, index in ((d['rooms'], rooms), (d['walls'], walls), (boxes, parts)):
        for item in items:
            index[item['level']].append(item)
    return [dict(boundary(walls[i], rooms[i]), **collisions(parts[i]))
            for i in range(d['levels'])]
