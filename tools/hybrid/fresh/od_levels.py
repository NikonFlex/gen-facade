"""F10. Сопоставление вертикальных систем отсчёта, только для диагностики по ответам."""
import json

import shapely

from tools.hybrid.fresh.od_contact import consistent
from tools.hybrid.fresh.od_mesh import DIR, model_for, projects


def elevation(obj, scale):
    import ifcopenshell.util.placement

    pose = ifcopenshell.util.placement.get_local_placement(obj.ObjectPlacement)
    return round(float(pose[2, 3]) * scale, 7)


def storey(obj):
    containers = [r.RelatingStructure for r in obj.ContainedInStructure]
    if len(containers) == 1 and containers[0].is_a('IfcBuildingStorey'):
        return containers[0].id()
    return None


def reference(model, scale):
    floors = {}
    for obj in model.by_type('IfcBuildingStorey'):
        z = elevation(obj, scale)
        if abs(z - obj.Elevation * scale) > .0001:
            raise ValueError('Разные системы отметок этажа')
        floors[obj.id()] = dict(z=z, name=obj.Name)
    spaces = {r.id(): elevation(r, scale) for r in model.by_type('IfcSpace')}
    return floors, spaces


def room_id(rows, keys):
    contacts = [r for r in rows if r['cuts'] == keys]
    if consistent(contacts):
        return contacts[0]['room']
    return None


def cases(model, context, voids, contacts):
    cuts, floors, rooms, scale = context
    result = []
    for host, layers in voids['walls'].items():
        wall = model.by_id(int(host))
        z = elevation(wall, scale)
        for part in layers[1]['components']:
            keys = [k for k in part['cuts'] if voids['selected'].get(str(k)) == 'IfcWindow']
            if not keys:
                continue
            group = [storey(model.by_id(cuts[k]['fills'][0])) for k in keys]
            level = group[0] if len(set(group)) == 1 else None
            room = room_id(contacts['walls'][host], part['cuts'])
            polygon = shapely.from_wkt(part['shape'])
            if not isinstance(polygon, shapely.Polygon) or not polygon.is_valid:
                raise ValueError('Не связная полость')
            x, bottom, right, top = polygon.bounds
            result.append(dict(host=int(host), level=level, keys=keys, origin=z,
                               wall=storey(wall), room=room, room_z=rooms.get(room),
                               group=group, level_z=floors.get(level, {}).get('z'),
                               wall_z=floors.get(storey(wall), {}).get('z'),
                               box=[x, bottom+z, right, top+z], shape=part['shape']))
    return result


def run(record):
    base = DIR / record['id']
    links, voids, contacts = [json.loads(base.with_suffix(f'.{s}.json').read_text())
                              for s in ('links', 'voids', 'cavities')]
    if not links['source'] == voids['source'] == contacts['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    model = model_for(record)
    scale = links['scale']
    floors, rooms = reference(model, scale)
    cuts = {c['id']: c for c in links['cuts']}
    rows = cases(model, (cuts, floors, rooms, scale), voids, contacts)
    result = dict(source=record['sha256'], floors=floors, rows=rows)
    base.with_suffix('.levels.json').write_text(json.dumps(result, allow_nan=False))
    print(record['id'], len(rows), sum(a['level'] is None for a in rows), flush=True)


if __name__ == '__main__':
    for record in projects():
        run(record)
