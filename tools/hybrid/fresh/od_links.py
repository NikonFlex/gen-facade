"""F9b. Связи и тела вырезов, размещение по локальным осям каждой стены."""
import json
from collections import Counter

import numpy

from tools.hybrid.fresh.extract import relations
from tools.hybrid.fresh.od_mesh import DIR, mesh, model_for, projects
from tools.hybrid.fresh.od_views import cluster, focus, load


def local(points, pose, scale):
    return (points - pose[:3, 3] * scale) @ pose[:3, :3]


def leaves(key, children):
    if not children.get(key):
        return {key}
    return set().union(*(leaves(v, children) for v in children[key]))


def assemblies(model, covered):
    children = {o.id(): [p.id() for r in o.IsDecomposedBy for p in r.RelatedObjects]
                for o in model.by_type('IfcElement') if o.IsDecomposedBy}
    records = []
    for key in children:
        descendants = leaves(key, children)
        records.append(dict(id=key, kind=model.by_id(key).is_a(), direct=key in covered,
                            leaves=sorted(descendants), missing=sorted(descendants - covered)))
    return records


def extra(model):
    items = model.by_type('IfcSpace') + model.by_type('IfcOpeningElement')
    shapes = {i: (points, faces) for i, points, faces in mesh(model, items)}
    missing = [obj for obj in items if obj.id() not in shapes and obj.Representation]
    if missing:
        import ifcopenshell.geom

        settings = ifcopenshell.geom.settings()
        settings.set(settings.USE_WORLD_COORDS, True)
        for obj in missing:
            try:
                shape = ifcopenshell.geom.create_shape(settings, obj)
            except RuntimeError:
                continue
            if shape is not None and shape.geometry.faces:
                points = numpy.asarray(shape.geometry.verts).reshape(-1, 3)
                faces = numpy.asarray(shape.geometry.faces).reshape(-1, 3)
                shapes[obj.id()] = (points, faces)
    return shapes


def wall_geometry(wall, points, scale):
    import ifcopenshell.util.placement

    pose = ifcopenshell.util.placement.get_local_placement(wall.ObjectPlacement)
    in_frame = local(points, pose, scale)
    return dict(pose=pose.tolist(), bounds=extent(in_frame),
                vertical=bool(numpy.allclose(pose[:3, 2], [0., 0., 1.], atol=1e-6)))


def extent(points):
    return numpy.r_[points.min(axis=0), points.max(axis=0)].tolist()


def extract_walls(model, points, scale):
    return {w.id(): wall_geometry(w, points[w.id()], scale)
            for w in model.by_type('IfcWall') if w.id() in points and w.ObjectPlacement}


def opening_record(cut, extras, walls, scale):
    hosts = [v.RelatingBuildingElement for v in cut.VoidsElements]
    fills = [f.RelatedBuildingElement.id() for f in cut.HasFillings]
    host = hosts[0].id() if len(hosts) == 1 else None
    data = dict(id=cut.id(), hosts=[h.id() for h in hosts], types=[h.is_a() for h in hosts],
                fills=fills, host=host, shape=cut.id() in extras)
    if host in walls and data['shape'] and walls[host]['vertical']:
        pose = numpy.asarray(walls[host]['pose'])
        data['bounds'] = extent(local(extras[cut.id()][0], pose, scale))
    return data


def product_record(obj, geometry, scale):
    points, walls, nearby, main = geometry
    rel = relations(obj)
    host = rel['hosts'][0] if len(rel['hosts']) == 1 else None
    data = dict(id=obj.id(), kind=obj.is_a(), family=(obj.Name or '').split(':')[0],
                shape=obj.id() in points, near=obj.id() in nearby, main=host in main, **rel)
    if data['shape'] and host in walls:
        pose = numpy.asarray(walls[host]['pose'])
        data['bounds'] = extent(local(points[obj.id()], pose, scale))
    return data


def rooms(model, shapes):
    return [dict(id=o.id(), name=o.LongName, boundaries=len(o.BoundedBy), shape=o.id() in shapes)
            for o in model.by_type('IfcSpace')]


def read(model, data, shapes):
    import ifcopenshell.util.unit

    scale = ifcopenshell.util.unit.calculate_unit_scale(model)
    nearby, _ = focus(data, 3.)
    _, info = cluster(data)
    offsets = data['offsets']
    points = {k: data['points'][offsets[i]:offsets[i + 1]] for i, k in enumerate(data['ids'])}
    walls = extract_walls(model, points, scale)
    geometry = points, walls, set(nearby['ids']), set(info['wall_ids'])
    cuts = [opening_record(o, shapes, walls, scale) for o in model.by_type('IfcOpeningElement')]
    products = [product_record(o, geometry, scale)
                for k in ('IfcWindow', 'IfcDoor') for o in model.by_type(k)]
    return dict(walls=walls, products=products, spaces=rooms(model, shapes), cuts=cuts,
                assemblies=assemblies(model, set(points)), scale=scale)


def process(record):
    path = DIR / record['id']
    data = load(record)
    model = model_for(record)
    shapes = extra(model)
    links = read(model, data, shapes)
    arrays = {f'{i}_{j}': arr for i, pair in shapes.items() for j, arr in enumerate(pair)}
    numpy.savez(path.with_suffix('.extra.npz'), **arrays, source=record['sha256'])
    text = json.dumps(dict(links, source=record['sha256']), allow_nan=False)
    path.with_suffix('.links.json').write_text(text)
    print(record['id'], 'spaces', Counter(o['shape'] for o in links['spaces']),
          'cuts', Counter(('bounds' in o, o['shape']) for o in links['cuts']), flush=True)


if __name__ == '__main__':
    for record in projects():
        process(record)
