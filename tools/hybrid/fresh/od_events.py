"""F10c. Изолированный контроль при известных высотах вершин 3D-сетки стен."""
import json
from itertools import pairwise

import numpy
import shapely

from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_scan import extract, slice_at
from tools.hybrid.fresh.od_strip_scores import assess, score, summarize


def event_edges(pair):
    return numpy.unique(numpy.concatenate([v[:, :, 2].ravel() for v in pair]).round(6)).tolist()


def exact(layers, edges):
    parts = []
    for (z, spans), (lo, hi) in zip(layers, pairwise(edges), strict=True):
        if not lo < z < hi:
            raise ValueError('Срез за пределами слоя')
        parts.extend(shapely.box(a, lo, b, hi) for a, b in spans)
    return list(shapely.get_parts(shapely.union_all(parts)))


def scan(data):
    pair, origin, _, _, y = data
    edges = event_edges(pair)
    layers = []
    for lo, hi in pairwise(edges):
        z = (lo+hi)/2
        layers.append([z, slice_at(pair, y, z)])
    spans = dict(layers=layers, bounds=[edges[0], edges[-1]])
    return dict(data=spans, edges=edges, origin=origin)


def compare(items, goals):
    plain, informed = [], []
    planes, vertices = set(), set()
    gaps = []
    for row, targets in zip(items, goals, strict=True):
        data, edges, origin = row['data'], row['edges'], row['origin']
        planes.update(round(z+origin, 6) for z, _ in data['layers'])
        vertices.update(round(z+origin, 6) for z in edges)
        gaps.extend(b-a for a, b in pairwise(edges))
        plain.append(score(data, targets, True))
        informed.append(assess(data, targets, exact(data['layers'], edges)))
    return dict(unique_world_z=len(vertices), min_mm=round(min(gaps)*1000, 3),
                interpolated=summarize(plain, len(planes)),
                informed=summarize(informed, len(planes)))


def run(record):
    path = DIR / record['id']
    links, voids = [json.loads(path.with_suffix(f'.{s}.json').read_text())
                    for s in ('links', 'voids')]
    if not record['sha256'] == links['source'] == voids['source']:
        raise ValueError('Другая редакция модели')
    keys = sorted(map(int, voids['walls']))
    items = [scan(b) for b in extract(record, keys, links)]
    data = dict(source=record['sha256'], keys=keys, items=items)
    path.with_suffix('.events.json').write_text(json.dumps(data, allow_nan=False))
    goals = [[shapely.from_wkt(v['shape']) for v in voids['walls'][str(k)][1]['components']]
             for k in keys]
    return dict(source=record['sha256'], **compare(items, goals))


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-events.json').write_text(text + '\n')
    for key, item in report.items():
        print(key, item)
