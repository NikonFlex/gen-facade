"""F29. Проверка GLB по треугольникам после экспорта и размерам из паспортов."""
import json
import struct
from collections import defaultdict

import numpy
from shapely import Polygon, box, union_all

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.reproduce import DOC, ROOT, digest

# В метрах по названиям видов. Привязка не зависит от порядка рёбер чертежа.
ENVELOPES = {'lev2': (17.2, 7.2, 5.188), 'lev3': (6, 10, 5.353)}


def project(side, point, size):
    x, y, z = point
    width, depth = size
    return {'S': (x, y), 'E': (-z, y), 'N': (width-x, y), 'W': (depth+z, y)}[side]


def rectangle(o, unit=False):
    span = (o['unit'][0] if unit else o['width']) / 2000
    x = o['offset'] / 1000
    y = (o['assumed_sill'] if o['sill'] is None else o['sill']) / 1000
    return box(x-span, y, x+span, y+o['unit'][1]/1000)


def opening_error(o, shape):
    return max(abs(a-b)*1000 for a, b in zip(shape.bounds, rectangle(o, True).bounds, strict=True))


def verify_wall(expected, parts):
    actual = union_all(parts)
    delta = (actual ^ expected).area
    if sum(p.area for p in parts)-actual.area > .00001 or delta > .00005:
        raise ValueError(f'Ошибка площади {delta}')
    return delta


def parse(path):
    data = path.read_bytes()
    magic, version, length, size, kind = struct.unpack_from('<4sIII4s', data)
    if (magic, version, length, kind) != (b'glTF', 2, len(data), b'JSON'):
        raise ValueError(path)
    doc = json.loads(data[20:20+size])
    n, tag = struct.unpack_from('<I4s', data, 20+size)
    if tag != b'BIN\0' or n+28+size != length or {'images', 'textures', 'cameras'} & doc.keys():
        raise ValueError('Неожиданный состав')
    return doc, memoryview(data)[28+size:]


def array(doc, data, index):
    info = doc['accessors'][index]
    view = doc['bufferViews'][info['bufferView']]
    dtype = {5123: '<u2', 5125: '<u4', 5126: '<f4'}[info['componentType']]
    dim = {'SCALAR': 1, 'VEC3': 3}[info['type']]
    start = info.get('byteOffset', 0) + view.get('byteOffset', 0)
    stride = numpy.dtype(dtype).itemsize * dim
    if view.get('byteStride', stride) != stride or 'sparse' in info:
        raise ValueError('Неожиданный формат')
    return numpy.frombuffer(data, dtype, info['count']*dim, start).reshape(-1, 3)


def triangles(doc, data, mesh):
    prim, = doc['meshes'][mesh]['primitives']
    points = array(doc, data, prim['attributes']['POSITION']).astype(float)
    if 'indices' in prim:
        return points[array(doc, data, prim['indices'])]
    return points.reshape(-1, 3, 3)


def face(shape, tag, size):
    side = tag['side']
    w, d = size
    x, _, z = shape.reshape(-1, 3).T
    dist = {'S': -z, 'E': w-x, 'N': z+d, 'W': x}[side]
    if min(dist) < -2e-6 or max(dist) > .090002:
        raise ValueError('Не на своей стороне')
    if tag['kind'] == vocab.WALL and (min(dist) > 2e-6 or max(dist) < .089998):
        raise ValueError('Толщина каркаса')
    projected = [Polygon([project(side, p, size) for p in tri]) for tri in shape]
    return union_all([p for p in projected if p.area > 0])


def read_geometry(doc, data, size):
    walls, pieces, heads, roof = defaultdict(list), defaultdict(list), {}, []
    active = list(doc['scenes'][0]['nodes'])
    seen = set()
    while active:
        index = active.pop()
        node = doc['nodes'][index]
        if index in seen or {'matrix', 'rotation', 'scale', 'translation'} & node.keys():
            raise ValueError('Неожиданное преобразование')
        seen.add(index)
        tag = node['extras']
        if 'mesh' not in node:
            if node['name'] in heads:
                raise ValueError('Дубль марки')
            heads[node['name']] = tag
            active.extend(node['children'])
            continue
        shape = triangles(doc, data, node['mesh'])
        if tag['kind'] == vocab.ROOF:
            roof.append(shape)
        elif tag['kind'] == vocab.WALL:
            walls[tag['side']].append(face(shape, tag, size))
        else:
            pieces[tag['mark'], tag['side']].append(face(shape, tag, size))
    if len(seen) != len(doc['nodes']):
        raise ValueError('Потерянная часть')
    return walls, pieces, heads, roof


def verify_roof(roof, dims):
    w, d, z = dims
    faces = numpy.vstack(roof)
    pts = faces.reshape(-1, 3)
    if len(roof) != 4 or abs(pts[:, 1].max()-z) > 2e-6 or abs(pts[:, 1].min()-3) > 2e-6:
        raise ValueError('Отметки')
    verify_wall(box(0, -d, w, 0), [Polygon(t[:, [0, 2]]) for t in faces])


def verify_blocks(openings, heads, pieces):
    if set(heads) != {o['id'] for o in openings} or len(pieces) != len(openings):
        raise ValueError('Состав проёмов')
    errors = {}
    for o in openings:
        key = o['id']
        if any(heads[key][k] != v for k, v in o.items()):
            raise ValueError('Нарушена атрибуция')
        group = pieces[key, o['side']]
        verify_wall(rectangle(o, True), group)
        errors[key] = round(opening_error(o, union_all(group))*1000, 4)
    if max(errors.values()) > 2:
        raise ValueError('Край дальше 2 мкм')
    return errors


def measure(key, report):
    path = ROOT/'measured'/(key+'.glb')
    d, data = parse(path)
    p = ROOT/'passports'/(key+'.json')
    meta = d['scenes'][0]['extras']
    if digest(path) != report['sha256'] or digest(p) != meta['passport_sha256']:
        raise ValueError('Версии')
    openings = json.loads(p.read_text())['openings']
    size = ENVELOPES[key][:2]
    walls, parts, heads, roof = read_geometry(d, data, size)
    verify_roof(roof, ENVELOPES[key])
    errors = verify_blocks(openings, heads, parts)
    area = {}
    for side in 'SENW':
        # F5. Торцы продольных стен занимают по 90 мм с краёв короткой стороны.
        length = size[side in 'EW']
        inset = .09 if length == min(size) else 0
        wall = box(inset, 0, length-inset, 3)
        cuts = [rectangle(o) for o in openings if o['side'] == side]
        area[side] = round(verify_wall(wall-union_all(cuts), walls[side])*1e6, 3)
    return dict(**report, passport=digest(p), max_edge_um=errors, wall_delta_mm2=area,
                rooms={k: v['room_schedule'] for k, v in heads.items() if v['room_schedule']})


if __name__ == '__main__':
    exports = json.loads((ROOT/'measured-exports.json').read_text())
    out = {k: measure(k, exports[k]) for k in ENVELOPES}
    (DOC/'measured-check.json').write_text(json.dumps(out, indent=2)+'\n')
    print(out)
