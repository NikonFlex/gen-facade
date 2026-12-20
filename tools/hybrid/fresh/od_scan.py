"""F10b. Разрезы двух сеток. Связи с проёмами в безымянные планы не передаются."""
import hashlib
import json
from itertools import product

import numpy
import shapely

from tools.hybrid.fresh.od_links import local
from tools.hybrid.fresh.od_mesh import DIR, projects
from tools.hybrid.fresh.od_plan import BASE, EXTRA
from tools.hybrid.fresh.od_rooms import section
from tools.hybrid.fresh.od_sheets import FLOORS
from tools.hybrid.fresh.od_views import load
from tools.hybrid.fresh.od_voids import solid_shapes, triangles

STEPS = (1.2, .6, .3, .2, .1)
PHASES = (.125, .375, .625, .875)


def layouts(floors, bounds):
    low, high = bounds
    yield 'single', [z+BASE for z in floors]
    yield 'double', sorted({z+h for z in floors for h in (BASE, EXTRA)})
    for step, phase in product(STEPS, PHASES):
        start = (numpy.floor(low / step) + phase)*step
        heights = numpy.arange(start, high, step).round(7)
        yield f'{step}_{phase}', heights[heights > low].tolist()


def slice_at(pair, y, z):
    before, after = [section(body, z) for body in pair]
    if before.is_empty:
        return []
    x, _, right, _ = before.bounds
    line = shapely.LineString([(x-1., y), (right+1., y)])
    missing = (line & before) - after
    return sorted([float(p.bounds[0]), float(p.bounds[2])] for p in shapely.get_parts(missing)
                  if p.length > 1e-5)


def body_pair(pair, frame, scale):
    pose = numpy.asarray(frame)
    z = float(pose[2, 3]) * scale
    before, after = [local(body, pose, scale) for body in pair]
    low, high = before.min(axis=(0, 1)), before.max(axis=(0, 1))
    return ((before, after), z, float(low[2]), float(high[2]), float((low[1]+high[1])/2))


def anonymous(data, heights):
    pair, origin, lo, hi, y = data
    layers = [[z-origin, slice_at(pair, y, z-origin)] for z in heights if lo < z-origin < hi]
    return dict(bounds=[lo, hi], layers=layers)


def extract(record, keys, links):
    uncut = solid_shapes(record, set(keys))
    actual = triangles(load(record), set(keys))
    return [body_pair((uncut[k], actual[k]), links['walls'][str(k)]['pose'], links['scale'])
            for k in keys]


def store(path, reports, index):
    text = json.dumps(reports, allow_nan=False).encode()
    path.with_suffix('.scan.json').write_bytes(text)
    key = dict(index, sha256=hashlib.sha256(text).hexdigest())
    path.with_suffix('.scan-key.json').write_text(json.dumps(key))


def run(record):
    path = DIR / record['id']
    links, voids, levels = [json.loads(path.with_suffix(f'.{s}.json').read_text())
                            for s in ('links', 'voids', 'levels')]
    if not links['source'] == voids['source'] == levels['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    keys = sorted(map(int, voids['walls']))
    bodies = extract(record, keys, links)
    bounds = min(v[1]+v[2] for v in bodies), max(v[1]+v[3] for v in bodies)
    names = FLOORS[record['id']]
    floors = sorted(v['z'] for v in levels['floors'].values() if v['name'] in names)
    reports = {}
    for key, heights in layouts(floors, bounds):
        reports[key] = dict(n=len(heights), walls=[anonymous(b, heights) for b in bodies])
    store(path, reports, dict(source=record['sha256'], walls=keys))
    print(record['id'], len(keys), len(reports), flush=True)


if __name__ == '__main__':
    for record in projects():
        run(record)
