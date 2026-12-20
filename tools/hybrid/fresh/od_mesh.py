"""F9. Локальная геометрия для чтения архитектурных IFC OpeningDesign, без метаданных лиц."""
import csv
import hashlib
import json
from pathlib import Path

import numpy

from tools.hybrid.fresh.extract import ROOT

DIR = ROOT / 'od'
REGISTER = Path('docs/hybrid/opening-design.tsv')
SKIP = ('IfcOpeningElement', 'IfcDistributionElement', 'IfcFurnishingElement',
        'IfcVirtualElement', 'IfcFeatureElementSubtraction')


def projects():
    with REGISTER.open() as stream:
        return [r for r in csv.DictReader(stream, delimiter='\t') if r['ifc'] != '-']


def model_for(record):
    import ifcopenshell

    path = DIR / (record['id'] + '.ifc')
    if hashlib.sha256(path.read_bytes()).hexdigest() != record['sha256']:
        raise ValueError('Не совпадает редакция модели')
    return ifcopenshell.open(str(path))


def coverage(kinds, drawn):
    found = set(drawn)
    counts = {}
    for i, key in sorted(kinds.items()):
        group = counts.setdefault(key, dict(total=0, drawn=0, missing=[]))
        group['total'] += 1
        if i in found:
            group['drawn'] += 1
        else:
            group['missing'].append(i)
    return counts


def mesh(model, selected, *, uncut=False):
    import ifcopenshell.geom

    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    if uncut:
        settings.set(settings.DISABLE_OPENING_SUBTRACTIONS, True)
    iterator = ifcopenshell.geom.iterator(settings, model, include=selected)
    if not iterator.initialize():
        raise ValueError('Нет видимой геометрии')
    while True:
        shape = iterator.get()
        geom = shape.geometry
        vertices = numpy.frombuffer(geom.verts_buffer, dtype='d').reshape(-1, 3).copy()
        faces = numpy.frombuffer(geom.faces_buffer, dtype='i').reshape(-1, 3).copy()
        if len(faces) and len(vertices):
            if (not numpy.isfinite(vertices).all() or faces.min() < 0
                    or faces.max() >= len(vertices)):
                raise ValueError('Повреждённая сетка')
            yield shape.id, vertices, faces
        if not iterator.next():
            break


def collect(parts):
    vertices, triangles, ids, offsets = [], [], [], [0]
    for key, pts, faces in parts:
        ids.append(key)
        triangles.append(faces + offsets[-1])
        offsets.append(offsets[-1] + len(pts))
        vertices.append(pts)
    if len(set(ids)) != len(ids):
        raise ValueError('Повторная геометрия элемента')
    return dict(points=numpy.concatenate(vertices), faces=numpy.concatenate(triangles),
                offsets=numpy.array(offsets), ids=numpy.array(ids))


def process(record):
    import ifcopenshell.util.unit

    model = model_for(record)
    objects = [o for o in model.by_type('IfcElement') if not any(o.is_a(k) for k in SKIP)]
    kinds = {o.id(): o.is_a() for o in objects}
    data = collect(mesh(model, objects))
    path = DIR / record['id']
    data['kinds'] = numpy.array([kinds[i] for i in data['ids']])
    numpy.savez(path.with_suffix('.npz'), **data, source=record['sha256'])
    counts = coverage(kinds, data['ids'])
    result = dict(coverage=counts, triangles=len(data['faces']), units='m', source=record,
                  scale=ifcopenshell.util.unit.calculate_unit_scale(model))
    path.with_suffix('.json').write_text(json.dumps(result, indent=2))
    print(record['id'], len(objects), len(data['ids']), len(data['faces']), flush=True)


if __name__ == '__main__':
    for record in projects():
        process(record)


def run_report(run, filename):
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name(filename).write_text(text + '\n')
    return report


def checked_data(record, suffix):
    path = (DIR / record['id']).with_suffix(f'.{suffix}.json')
    data = json.loads(path.read_text())
    if data['source'] != record['sha256']:
        raise ValueError(f'Другая редакция модели {path.name}')
    return data
