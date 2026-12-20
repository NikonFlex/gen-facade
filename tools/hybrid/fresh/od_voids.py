"""F9c. Проверка действительного вычитания материала через сечения стен до и после."""
import json
from collections import Counter

import numpy
import shapely

from tools.hybrid.fresh.od_links import local
from tools.hybrid.fresh.od_mesh import DIR, mesh, model_for, projects
from tools.hybrid.fresh.od_rooms import FRACTIONS, section
from tools.hybrid.fresh.od_views import load


def mm2(region):
    return round(region.area * 1e6)


def members(part, cuts):
    return sorted(k for k, shape in cuts.items() if mm2(part & shape))


def removed(full, perforated, cuts):
    intended = shapely.union_all(list(cuts.values()))
    raw = [members(p, cuts) for p in shapely.get_parts(intended) if mm2(p)]
    actual = full - perforated
    parts, hit = [], Counter()
    for part in shapely.get_parts(actual):
        if not mm2(part):
            continue
        keys = members(part, cuts)
        hit.update(keys)
        parts.append(dict(cuts=keys, area_mm2=mm2(part),
                          box_mm=[round(v * 1000, 3) for v in part.bounds],
                          shape=shapely.to_wkt(part, rounding_precision=5)))
    return dict(unclipped_groups=sorted(raw),
                full_wkt=shapely.to_wkt(full, rounding_precision=5),
                material_wkt=shapely.to_wkt(perforated, rounding_precision=5),
                components=sorted(parts, key=lambda a: a['box_mm']),
                full_mm2=mm2(full), remaining_mm2=mm2(perforated),
                removed_mm2=mm2(actual), outside_mm2=mm2(intended - full),
                added_mm2=mm2(perforated - full), delta_mm2=mm2(actual ^ (intended & full)),
                lost=sorted(set(cuts) - set(hit)), split=sorted(k for k, v in hit.items() if v > 1))


def solid_shapes(record, ids):
    model = model_for(record)
    walls = [model.by_id(i) for i in sorted(ids)]
    solids = {i: p[f] for i, p, f in mesh(model, walls, uncut=True)}
    if ids != set(solids):
        raise ValueError('Не все исходные стены доступны')
    return solids


def triangles(data, ids):
    keys = data['ids'][numpy.searchsorted(data['offsets'][1:], data['faces'][:, 0], side='right')]
    return {i: data['points'][data['faces'][keys == i]] for i in ids}


def planes(pair, cut_meshes, wall, scale):
    pose = numpy.asarray(wall['pose'])

    def rotate(points):
        return local(points, pose, scale)[:, :, [0, 2, 1]]

    before, after = map(rotate, pair)
    meshes = {k: rotate(v) for k, v in cut_meshes.items()}
    y0, y1 = before[:, :, 2].min(), before[:, :, 2].max()
    result = []
    for fraction in FRACTIONS:
        y = y0 + (y1 - y0) * fraction
        full, perforated = section(before, y), section(after, y)
        cuts = {k: section(triangles, y) for k, triangles in meshes.items()}
        result.append(dict(fraction=fraction, y_mm=round(y*1000, 3),
                           **removed(full, perforated, cuts)))
    return result


def selection(links, audit):
    selected = {i['cut']: kind for kind in ('IfcWindow', 'IfcDoor')
                for i in audit[kind]['items'].values() if 'cut' in i}
    hosts = {c['host'] for c in links['cuts'] if c['id'] in selected}
    return selected, hosts


def run(record):
    path = DIR / record['id']
    links, audit = [json.loads(path.with_suffix(s).read_text())
                    for s in ('.links.json', '.audit.json')]
    if not links['source'] == audit['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    selected, hosts = selection(links, audit)
    solid, perforated = solid_shapes(record, hosts), triangles(load(record), hosts)
    result = {}
    with numpy.load(path.with_suffix('.extra.npz')) as file:
        if str(file['source']) != record['sha256']:
            raise ValueError('Другая редакция вырезов')
        for host in sorted(hosts):
            ids = [c['id'] for c in links['cuts'] if c['host'] == host]
            holes = {i: file[f'{i}_0'][file[f'{i}_1']] for i in ids}
            pair = solid[host], perforated[host]
            result[host] = planes(pair, holes, links['walls'][str(host)], links['scale'])
    output = dict(source=record['sha256'], selected=selected, walls=result)
    path.with_suffix('.voids.json').write_text(json.dumps(output, allow_nan=False))
    print(record['id'], len(result), len(selected), flush=True)


if __name__ == '__main__':
    for record in projects():
        run(record)
