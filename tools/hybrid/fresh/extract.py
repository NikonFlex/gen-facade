"""Извлечение из исходного IFC с независимым учётом семантики и геометрии."""
import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy

ROOT = Path('tmp/hybrid/fresh')
REGISTER = Path('docs/hybrid/field-viewer.tsv')
TYPES = ('IfcWall', 'IfcSpace', 'IfcWindow', 'IfcDoor', 'IfcOpeningElement')
MM = 1000


def external_status(opening, wall):
    if opening is None:
        return 'unknown' if wall is None else 'host_only'
    if wall is None:
        return 'opening_only'
    if opening != wall:
        return 'conflict'
    return 'both_external' if opening else 'both_internal'


def storey_status(level, bounds, levels, roofs=()):
    if not bounds or level not in levels:
        return 'unknown'
    low = levels[level]
    high = min((z for k, z in levels.items() if z > low and k not in roofs), default=None)
    if bounds[2] < low:
        return 'conflict'
    if high is None:
        return 'roof_zone' if any(levels[k] >= low for k in roofs) else 'no_upper_bound'
    return 'within' if bounds[5] <= high else 'conflict'


def envelope(parts):
    if not parts:
        return []
    boxes = numpy.asarray(parts)
    return numpy.r_[boxes[:, :3].min(axis=0), boxes[:, 3:].max(axis=0)].tolist()


def coordinates(obj, settings):
    if obj.Representation:
        return dict(source_geometry='direct', **direct(obj, settings))
    children = [c for rel in obj.IsDecomposedBy for c in rel.RelatedObjects]
    if not children:
        return dict(bounds=[], source_geometry='absent', geometry_error='no representation')
    pieces = [coordinates(c, settings) for c in children]
    bad = [c.id() for c, part in zip(children, pieces, strict=True) if part['geometry_error']]
    boxes = [p['bounds'] for p in pieces if p['bounds']]
    return dict(bounds=envelope(boxes), source_geometry='components', components=len(pieces),
                missing=bad, geometry_error='partial' if bad else None)


def direct(obj, settings):
    import ifcopenshell.geom

    try:
        shape = ifcopenshell.geom.create_shape(settings, obj)
    except RuntimeError as err:
        return dict(bounds=[], geometry_error=str(err))
    if shape is None or not shape.geometry.verts:
        return dict(bounds=[], geometry_error='empty')
    points = numpy.array(shape.geometry.verts).reshape(-1, 3) * MM
    bounds = numpy.r_[points.min(axis=0), points.max(axis=0)].round(3).tolist()
    return dict(bounds=bounds, geometry_error=None)


def relations(obj):
    import ifcopenshell.util.element

    cuts = [r.RelatingOpeningElement for r in obj.FillsVoids]
    hosts = [v.RelatingBuildingElement for cut in cuts for v in cut.VoidsElements]
    host = hosts[0] if len(hosts) == 1 else None
    own = ifcopenshell.util.element.get_pset(obj, f'Pset_{obj.is_a()[3:]}Common', 'IsExternal')
    flag = (
        ifcopenshell.util.element.get_pset(host, "Pset_WallCommon", "IsExternal") if host else None
    )
    return dict(cuts=[c.id() for c in cuts], hosts=[h.id() for h in hosts],
                own_external=own, host_external=flag, external_status=external_status(own, flag))


def record(obj, levels, settings, scale):
    import ifcopenshell.util.element
    import ifcopenshell.util.placement

    levels, roofs = levels
    parent = ifcopenshell.util.element.get_container(obj)
    level = parent.id() if parent and parent.is_a('IfcBuildingStorey') else None
    data = dict(id=obj.id(), guid=obj.GlobalId, kind=obj.is_a(), name=obj.Name, level=level,
                **coordinates(obj, settings))
    if obj.is_a('IfcWindow') or obj.is_a('IfcDoor'):
        data.update(relations(obj))
        data['width'] = obj.OverallWidth * scale if obj.OverallWidth is not None else None
        data['height'] = obj.OverallHeight * scale if obj.OverallHeight is not None else None
        data['vertical'] = storey_status(level, data['bounds'], levels, roofs)
    if obj.is_a('IfcSpace'):
        data['room'] = obj.LongName
        data['boundaries'] = len(obj.BoundedBy)
    if obj.is_a('IfcWall'):
        if obj.ObjectPlacement:
            transform = ifcopenshell.util.placement.get_local_placement(obj.ObjectPlacement)
            transform[:3, 3] *= scale
            data['local_to_world'] = transform.tolist()
        data['external'] = ifcopenshell.util.element.get_pset(obj, 'Pset_WallCommon', 'IsExternal')
    return data


def extract(meta):
    import ifcopenshell
    import ifcopenshell.geom
    import ifcopenshell.util.unit

    path = ROOT / 'ifc' / (meta['id'] + '.ifc')
    if hashlib.sha256(path.read_bytes()).hexdigest() != meta['sha256']:
        raise ValueError(f'Чужая ревизия {path}')
    model = ifcopenshell.open(str(path))
    scale = ifcopenshell.util.unit.calculate_unit_scale(model) * MM
    levels = {x.id(): x.Elevation * scale for x in model.by_type('IfcBuildingStorey')
              if x.Elevation is not None}
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    roofs = {int(meta['roof_level'])}
    if not all('Dak' in model.by_id(k).Name for k in roofs):
        raise ValueError('Не совпал вспомогательный уровень')
    objects = [record(x, (levels, roofs), settings, scale)
               for kind in TYPES for x in model.by_type(kind)]
    if len({x['guid'] for x in objects}) != len(objects):
        raise ValueError('Повтор GUID')
    return dict(
        source=meta, version=ifcopenshell.version, units="mm", levels=levels, objects=objects
    )


def main():
    with REGISTER.open() as stream:
        projects = list(csv.DictReader(stream, delimiter='\t'))
    for meta in projects:
        data = extract(meta)
        target = ROOT / (meta['family'] + '.json')
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
        print(meta['family'], Counter(x['kind'] for x in data['objects']))
        print('geometry errors', sum(bool(x['geometry_error']) for x in data['objects']))
        for kind in ('IfcWindow', 'IfcDoor'):
            items = [x for x in data['objects'] if x['kind'] == kind]
            print(kind, Counter(x['external_status'] for x in items),
                  Counter(x['vertical'] for x in items))


if __name__ == '__main__':
    main()
