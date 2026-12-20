"""F9c. Контроль сечений прямым пересечением луча и треугольников без построения полигонов."""
import json
from collections import Counter
from itertools import product

import numpy
import shapely

from tools.hybrid.fresh.od_links import local
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, mesh, model_for, projects
from tools.hybrid.fresh.od_rooms import FRACTIONS
from tools.hybrid.fresh.od_views import load
from tools.hybrid.fresh.od_voids import triangles


def cross(body, points):
    a = body[:, 0]
    u, v = body[:, 1] - a, body[:, 2] - a
    det = u[:, 0]*v[:, 2] - v[:, 0]*u[:, 2]
    ids = numpy.flatnonzero(abs(det) > 1e-12)
    dx = points[:, 0, None] - a[ids, 0]
    dz = points[:, 1, None] - a[ids, 2]
    s = (dx * v[ids, 2] - dz * v[ids, 0]) / det[ids]
    t = (dz * u[ids, 0] - dx * u[ids, 2]) / det[ids]
    hit = (s >= -1e-10) & (t >= -1e-10) & (s+t <= 1.+1e-10)
    y = a[ids, 1] + s * u[ids, 1] + t * v[ids, 1]
    return [numpy.unique(row[inside].round(8)).tolist() for row, inside in zip(y, hit, strict=True)]


def through(depths, plane):
    return [sum(y < plane for y in row) % 2 == 1 for row in depths]


def fraction(a, b, q):
    return a + (b-a)*q


def probes(layer, selected):
    regions = [p for p in layer['components']
               if any(selected.get(str(k)) == 'IfcWindow' for k in p['cuts'])]
    boxes = [shapely.from_wkt(p['shape']).bounds for p in regions]
    result = []
    for (x, z, right, top), part in zip(boxes, regions, strict=True):
        shape = shapely.from_wkt(part['shape'])
        for q, h in product(FRACTIONS, repeat=2):
            pos = fraction(x, right, q), fraction(z, top, h)
            if shape.contains(shapely.Point(pos)):
                result.append(dict(point=pos, cuts=part['cuts'], cavity=True))
        for h in FRACTIONS:
            y = fraction(z, top, h)
            start = min((a for a, b, _, t in boxes if b < y < t and a > right), default=None)
            if start is not None:
                result.append(dict(point=((start+right)/2, y), gap_mm=round((start-right)*1000, 3),
                                   cavity=False))
    for row in result:
        hits = [c for c in layer['components']
                if shapely.from_wkt(c['shape']).contains(shapely.Point(row['point']))]
        row.update(expected=bool(hits), door=any(selected.get(str(k)) == 'IfcDoor'
                                                 for c in hits for k in c['cuts']))
    return result


def supports(points, bodies, frame):
    pose, scale, low, high = frame
    result = [[] for _ in points]
    for key, body in bodies.items():
        local_body = local(body, pose, scale)
        if local_body[:, :, 1].min() > high or local_body[:, :, 1].max() < low:
            continue
        for row, ys in zip(result, cross(local_body, points), strict=True):
            if any(low <= y <= high for y in ys) or (ys and ys[0] < low and ys[-1] > high):
                row.append(key)
    return result


def check(rows, before, after, frame):
    points = numpy.asarray([r['point'] for r in rows])
    pose, scale, low, high = frame
    full = cross(local(before, pose, scale), points)
    final = cross(local(after, pose, scale), points)
    in_body = through(full, (low+high)/2)
    remains = through(final, (low+high)/2)
    for i, row in enumerate(rows):
        same = len(full[i]) == 2 and numpy.allclose(full[i], [low, high], rtol=0., atol=.0001)
        row.update(uncut=full[i], after=final[i], local_matches=bool(same),
                   middle_clear=in_body[i] and not remains[i],
                   odd=bool(len(full[i]) % 2 or len(final[i]) % 2))


def verify(data, links, voids, model):
    walls = [model.by_id(int(k)) for k in voids['walls']]
    solids = {i: p[f] for i, p, f in mesh(model, walls, uncut=True)}
    props = {k for k, kind in zip(data['ids'], data['kinds'], strict=True)
             if kind in ('IfcMember', 'IfcColumn')}
    bodies = triangles(data, props | set(solids))
    other = {int(k): bodies[k] for k in props}
    results = {}
    for host, layers in voids['walls'].items():
        wall = links['walls'][host]
        rows = probes(layers[1], voids['selected'])
        if not rows:
            continue
        frame = numpy.asarray(wall['pose']), links['scale'], wall['bounds'][1], wall['bounds'][4]
        check(rows, solids[int(host)], bodies[int(host)], frame)
        contacts = supports(numpy.asarray([r['point'] for r in rows]), other, frame)
        for row, keys in zip(rows, contacts, strict=True):
            row['supports'] = sorted(keys)
        results[host] = rows
    return results


def stats(rows):
    return dict(n=len(rows), door=sum(r['door'] for r in rows),
                mismatch=sum(r['expected'] != r['middle_clear'] for r in rows),
                local_mismatch=sum(not r['local_matches'] for r in rows),
                odd=sum(r['odd'] for r in rows), clear=sum(r['middle_clear'] for r in rows),
                empty_ray=sum(not r['after'] for r in rows),
                support_hits=sum(bool(r['supports']) for r in rows))


def run(record):
    path = DIR / record['id']
    links, voids = [json.loads(path.with_suffix(s).read_text())
                    for s in ('.links.json', '.voids.json')]
    if not links['source'] == voids['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    model = model_for(record)
    walls = verify(load(record), links, voids, model)
    labels = Counter(o.InteriorOrExteriorSpace for o in model.by_type('IfcSpace'))
    output = dict(walls=walls, source=record['sha256'], labels=labels)
    path.with_suffix('.rays.json').write_text(json.dumps(output, allow_nan=False))
    rows = [r for wall in walls.values() for r in wall]
    return dict(source=record['sha256'], labels=labels,
                cavity=stats([r for r in rows if r['cavity']]),
                between=stats([r for r in rows if not r['cavity']]),
                shared=stats([r for r in rows if len(r.get('cuts', [])) > 1]))


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-rays.json').write_text(text + '\n')
    print(text)
