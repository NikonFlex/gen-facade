"""F9b. Сечения IFC-комнат в системе стены на трёх отметках каждого реального выреза."""
import json
from collections import Counter
from itertools import product

import numpy
import shapely

from tools.hybrid.fresh import od_links
from tools.hybrid.fresh.od_mesh import DIR, projects
from tools.hybrid.fresh.od_views import cluster, load

FRACTIONS = (.25, .50, .75)
DEPTHS = (.01, .05, .15)


def section(triangles, z):
    # Полуоткрытая грань даёт чётное число пересечений у каждой грани.
    following = numpy.roll(triangles, -1, axis=1)
    below = triangles[:, :, 2] <= z
    hit = below != numpy.roll(below, -1, axis=1)
    if not hit.any():
        return shapely.Polygon()
    a, b = triangles[hit], following[hit]
    t = ((z - a[:, 2]) / (b[:, 2] - a[:, 2]))[:, None]
    xy = a[:, :2] + t * (b[:, :2] - a[:, :2])
    lines = shapely.linestrings(xy.reshape(-1, 2, 2))
    edges = shapely.union_all(lines, grid_size=.00001)
    return shapely.build_area(edges)


def classify(samples, minimum=.95):
    if len(samples) != len(FRACTIONS) * len(DEPTHS):
        raise ValueError('Не все пробы на месте')
    return evidence(samples, minimum)


def evidence(samples, minimum=.95):
    hits = [[(side, room, width) for side, rooms in pair.items() for room, width in rooms.items()]
            for pair in samples]
    if not any(hits):
        return dict(status='none')
    if any(len(row) > 1 for row in hits):
        return dict(status='multiple')
    if any(not row or row[0][2] < minimum for row in hits):
        return dict(status='partial')
    keys = {(side, room) for row in hits for side, room, _ in row}
    if len(keys) != 1:
        return dict(status='mixed')
    side, room = keys.pop()
    return dict(status='stable', room=room, side=side)


def overlap(interval, transverse, regions):
    a, b = interval
    probe = shapely.LineString([(a, transverse), (b, transverse)])
    values = {room: probe.intersection(region).length for room, region in regions.items()}
    return {room: length / (b - a) for room, length in values.items() if length > .0001}


def measure(cut, wall, spaces):
    left, _, bottom, right, _, top = cut['bounds']
    if right <= left or top <= bottom:
        raise ValueError('Вырожденная граница')
    samples = []
    for fraction in FRACTIONS:
        z = bottom + fraction * (top - bottom)
        regions = {i: section(room, z) for i, room in spaces.items()}
        for sides in probes(wall):
            pair = {k: overlap((left, right), y, regions) for k, y in sides.items()}
            samples.append(pair)
    return dict(classify(samples), samples=samples)


def probes(wall):
    for depth in DEPTHS:
        yield {'-': wall[1] - depth, '+': wall[4] + depth}


def to_wall(rooms, pose, scale):
    return {i: od_links.local(points, pose, scale)[faces] for i, (points, faces) in rooms.items()}


def load_rooms(path, links):
    with numpy.load(path.with_suffix('.extra.npz')) as file:
        if str(file['source']) != links['source']:
            raise ValueError('Другая редакция комнат')
        ids = [r['id'] for r in links['spaces'] if r['shape']]
        return {i: (file[f'{i}_0'], file[f'{i}_1']) for i in ids}


def run(record):
    path = DIR / record['id']
    links = json.loads(path.with_suffix('.links.json').read_text())
    if links['source'] != record['sha256']:
        raise ValueError('Другая редакция модели')
    rooms = load_rooms(path, links)
    _, info = cluster(load(record))
    result = {}
    for key in info['wall_ids']:
        wall = links['walls'][str(key)]
        cuts = [c for c in links['cuts'] if c['host'] == key and 'bounds' in c]
        spaces = to_wall(rooms, numpy.asarray(wall['pose']), links['scale'])
        for cut in cuts:
            if spaces:
                result[cut['id']] = measure(cut, wall['bounds'], spaces)
            else:
                result[cut['id']] = dict(status='no_space_data')
    output = dict(source=record['sha256'], grid=list(product(FRACTIONS, DEPTHS)), result=result)
    path.with_suffix('.contacts.json').write_text(json.dumps(output, allow_nan=False))
    print(record['id'], Counter(v['status'] for v in result.values()), flush=True)


if __name__ == '__main__':
    for record in projects():
        run(record)
