"""F10d. Восстановление линейно меняющейся ширины по двум срезам."""
import json
from collections import Counter
from itertools import pairwise

import numpy
import shapely

from tools.hybrid.fresh.measure import iou
from tools.hybrid.fresh.od_events import event_edges
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_scan import extract, slice_at
from tools.hybrid.fresh.od_strip_scores import assess, summarize

EPS = .00003


def steps(bounds, layers):
    lo, hi = bounds
    mid = (lo+hi)/2
    return [shapely.box(x, a, right, b)
            for (a, b), (_, spans) in zip([(lo, mid), (mid, hi)], layers, strict=True)
            for x, right in spans]


def slab(bounds, layers):
    lo, hi = bounds
    left, right = [row for _, row in layers]
    if len(left) != len(right):
        return steps(bounds, layers), 'count'
    if not left:
        return [], None
    a, b = numpy.array(left), numpy.array(right)
    faces = [1.5*a - .5*b, 1.5*b - .5*a]
    for face in faces:
        if numpy.any(face[:, 0] > face[:, 1]+EPS):
            return steps(bounds, layers), 'width'
        if numpy.any(face[:-1, 1] > face[1:, 0]+EPS):
            return steps(bounds, layers), 'overlap'
        small = face[:, 1] - face[:, 0] < EPS
        face[small] = face[small].mean(axis=1, keepdims=True)
    parts = [shapely.Polygon([(x, lo), (r, lo), (s, hi), (y, hi)])
             for (x, r), (y, s) in zip(*faces, strict=True)]
    return [p for p in parts if p.area], None


def crossing_edges(pair, y):
    faces = numpy.concatenate(pair)
    next_point = numpy.roll(faces, -1, axis=1)
    crossing = (faces[:, :, 1] < y) != (next_point[:, :, 1] < y)
    a, b = faces[crossing], next_point[crossing]
    ratio = (y-a[:, 1]) / (b[:, 1]-a[:, 1])
    zs = a[:, 2] + ratio*(b[:, 2]-a[:, 2])
    return sorted(set(event_edges(pair)) | set(zs.round(6).tolist()))


def scan(body, crossings=False):
    pair, origin, lo, hi, y = body
    edges = crossing_edges(pair, y) if crossings else event_edges(pair)
    samples, linear, baseline, failures = [], [], [], Counter()
    for a, b in pairwise(edges):
        probes = [a + (b-a)*t for t in (.25, .75)]
        layers = [[z, slice_at(pair, y, z)] for z in probes]
        parts, reason = slab((a, b), layers)
        if reason:
            failures[reason] += 1
        samples.extend(layers)
        linear.extend(parts)
        baseline.extend(steps((a, b), layers))
    data = dict(bounds=[lo, hi], layers=samples)
    return data, origin, failures, dict(linear=linear, steps=baseline)


def evaluate(items, goals):
    planes, flags = set(), Counter()
    scores = {'linear': [], 'steps': []}
    worst = dict(linear=1., steps=1.)
    for (data, origin, failures, variants), targets in zip(items, goals, strict=True):
        planes.update(round(z+origin, 6) for z, _ in data['layers'])
        flags.update(failures)
        for tag, parts in variants.items():
            shapes = list(shapely.get_parts(shapely.union_all(parts)))
            scores[tag].append(assess(data, targets, shapes))
            for t in targets:
                best = max((iou(p, t) for p in shapes), default=0.)
                worst[tag] = min(worst[tag], best)
    summary = {k: summarize(v, len(planes)) for k, v in scores.items()}
    return dict(fallback=flags, min_best_iou=worst, **summary)


def run(record):
    path = DIR / record['id']
    links, voids = [json.loads(path.with_suffix(f'.{s}.json').read_text())
                    for s in ('links', 'voids')]
    if not record['sha256'] == links['source'] == voids['source']:
        raise ValueError('Другая редакция модели')
    keys = sorted(map(int, voids['walls']))
    bodies = extract(record, keys, links)
    items = [scan(b) for b in bodies]
    enhanced = [scan(b, crossings=True) for b in bodies]
    goals = [[shapely.from_wkt(v['shape']) for v in voids['walls'][str(k)][1]['components']]
             for k in keys]
    return dict(source=record['sha256'], vertices=evaluate(items, goals),
                intersections=evaluate(enhanced, goals))


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-sweep.json').write_text(text + '\n')
    for key, item in report.items():
        print(key, item)
