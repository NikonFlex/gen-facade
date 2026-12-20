"""Оболочка двух каркасных примеров из измеренных контуров. Дюймы → метры."""
import json
from collections import Counter

import numpy
import shapely

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.framing import DIGEST, ROOT
from tools.hybrid.fresh.volume import VIEW

INCH = .0254
T = 3.5
BASE = 'https://tinyhousedesign.com/wp-content/uploads/2009/'
LINKS = {8: BASE + '03/8x8-tiny-house-plans-v3.pdf',
         16: BASE + '04/8x16-tiny-solar-house-plans-v2.pdf'}


def pierce(shape, holes):
    wall = shapely.Polygon(shape)
    openings = [shapely.box(*b) for b in holes]
    if not wall.is_valid or any(not wall.contains_properly(o) for o in openings):
        raise ValueError('Проём за границей профиля')
    for i, hole in enumerate(openings):
        if any(hole.intersects(other) for other in openings[:i]):
            raise ValueError('Пересечение проёмов')
    return wall.difference(shapely.union_all(openings))


def sections(length):
    # Начальная точка и единичный вектор снаружи, с поправкой на торцевые стены.
    if length == 8:
        yield 'F', (0., 0.), (1., 0.), (0, 96)
        yield 'B', (96., 96.), (-1., 0.), (0, 96)
        yield 'L', (0., 96.), (0., -1.), (T, 96 - T)
        yield 'R', (96., 0.), (0., 1.), (T, 96 - T)
    else:
        yield 'F1', (0., 0.), (1., 0.), (T, 48)
        yield 'FD', (0., 9.), (1., 0.), (44.5, 96 - T)
        yield 'recess', (48., 0.), (0., 1.), (T, 9.)
        yield 'B', (96., 192.), (-1., 0.), (T, 96 - T)
        yield 'L', (0., 192.), (0., -1.), (0, 192)
        yield 'R', (96., 0.), (0., 1.), (0, 192)


def top(length, point):
    x = point[0]
    return 86.5 + min(x, 96 - x) if length == 8 else 98 + x / 3


def xy(wall, u, depth):
    _, (x, y), (a, b), _ = wall
    return x + a * u - b * depth, y + b * u + a * depth


def silhouette(length, wall):
    lo, hi = wall[3]
    xs = [hi, 48., lo] if length == 8 and wall[0] in ('B', 'F') else [hi, lo]
    return [(lo, 0), (hi, 0)] + [(x, top(length, xy(wall, x, 0))) for x in xs]


def triangles(poly):
    # Две плоскости и торцы по периметру каждого кольца.
    faces = shapely.constrained_delaunay_triangles(poly)
    if abs(faces.area - poly.area) > 1e-6:
        raise ValueError('Потеря площади')
    for face in faces.geoms:
        triangle = list(face.exterior.coords)[:3]
        yield [(x, y, 0) for x, y in triangle]
        yield [(x, y, T) for x, y in reversed(triangle)]
    for ring in [poly.exterior, *poly.interiors]:
        points = list(ring.coords)
        for a, b in zip(points, points[1:], strict=False):
            yield [(*a, 0), (*b, 0), (*b, T)]
            yield [(*a, 0), (*b, T), (*a, T)]


def mesh(length, wall, poly):
    indices, points, faces = {}, [], []
    for tri in triangles(poly):
        for u, z, depth in tri:
            point = xy(wall, u, depth)
            if abs(z - top(length, xy(wall, u, 0))) < 1e-6:
                z = top(length, point)
            key = tuple(round(v * INCH, 7) for v in (*point, z))
            if key not in indices:
                indices[key] = len(points)
                points.append(key)
            faces.append(indices[key])
    edges = Counter(tuple(sorted((a, b))) for face in numpy.reshape(faces, (-1, 3))
                    for a, b in zip(face, numpy.roll(face, 1), strict=True))
    if any(n != 2 for n in edges.values()):
        raise ValueError('Незамкнутая стенка')
    return dict(level=0, kind='outside', points=points, faces=faces, id=wall[0],
                sections=plan_cut(poly, wall), loft=plan_cut(poly, wall, 2.6))


def plan_cut(poly, wall, height=1.35):
    z = height / INCH
    cut = poly.intersection(shapely.LineString([(-1, z), (193, z)]))
    result = []
    for piece in shapely.get_parts(cut):
        if piece.is_empty or piece.length < 1e-6:
            continue
        a, b = piece.bounds[0], piece.bounds[2]
        corners = [(a, 0), (a, T), (b, T), (b, 0)]
        result.append([[v * INCH for v in xy(wall, u, d)] for u, d in corners])
    return result


def opening(wall, item):
    a, low, b, high = item['bounds_in']
    axis = 0 if wall[2][0] else 1
    pos = xy(wall, (a + b) / 2, T / 2)
    span = (b - a) * INCH
    height = (high - low) * INCH
    size = [T * INCH, T * INCH, height]
    size[axis] = span
    corners = [(a, low), (a, high), (b, high), (b, low)]
    shape = [[xy(wall, u, 0)[axis] * INCH, z * INCH] for u, z in corners]
    return dict(level=0, wall=wall[0], id=item['id'], rooms=[], frame_data=item,
                pos=[pos[0] * INCH, pos[1] * INCH, (low + high) * INCH / 2], size=size,
                width=span, height=height, sill=low * INCH,
                kind='door' if item['id'] == 'FD' else 'glass',
                profile=dict(axis=axis, rectangular=True, outline=shape, area_m2=span * height))


def roof(length):
    over = 5.5 if length == 8 else 0
    xs = [-over, 48, 96 + over] if length == 8 else [0, 96]
    for x, a in zip(xs, xs[1:], strict=False):
        points = [[u * INCH, y * INCH, top(length, (u, y)) * INCH]
                  for u in (x, a) for y in (-over, length * 12 + over)]
        yield dict(level=0, kind='roof', points=points, faces=[0, 2, 1, 1, 2, 3])


def build(length, data):
    meshes, boxes = list(roof(length)), []
    for wall in sections(length):
        local = [o for o in data if o['id'].startswith(wall[0])]
        poly = pierce(silhouette(length, wall), [o['bounds_in'] for o in local])
        meshes.append(mesh(length, wall, poly))
        boxes.extend(opening(wall, o) for o in local)
    if Counter(o['id'] for o in data) != Counter(b['id'] for b in boxes):
        raise ValueError('Потерян проём')
    return dict(id=f'th8x{length}', title=f'Tiny House 8 × {length} ft', source=LINKS[length],
                sha256=DIGEST[length], origin='framing', family_id='TinyHouseDesign-2009',
                levels=1, pitch=86.5 * INCH if length == 8 else 98 * INCH,
                boxes=boxes, meshes=meshes, rooms=[])


def cut_stats(boxes):
    plans = [b['frame_data']['plan'] for b in boxes if b['frame_data']['plan']]
    windows = [b for b in boxes if b['kind'] == vocab.GLASS]

    def ids(z):
        return {i for i, b in enumerate(windows) if b['sill'] <= z < b['sill'] + b['height']}

    lower, upper = ids(1.35), ids(2.6)
    return dict(gaps=len({p['id'] for p in plans}), linked=len(plans), windows=len(windows),
                lower=len(lower), upper=len(upper), missed_both=len(windows) - len(lower | upper))


def main():
    data = json.loads((ROOT / 'framing.json').read_text())
    models = [build(int(k), v) for k, v in data.items()]
    for m in models:
        m['cut_stats'] = cut_stats(m['boxes'])
        print(m['cut_stats'])
        print(m['id'], len(m['meshes']), Counter(b['kind'] for b in m['boxes']))
    (VIEW / 'tiny.json').write_text(json.dumps(models, allow_nan=False))


if __name__ == '__main__':
    main()
