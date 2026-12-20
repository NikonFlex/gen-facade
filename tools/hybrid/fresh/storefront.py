"""F18b. Ручная привязка узла к восточной стене, проверка вырезов и срезов в мм."""
import csv
import hashlib
import json
from pathlib import Path

import shapely

from tools.hybrid.fresh.od_mesh import DIR, mesh
from tools.hybrid.fresh.od_rooms import FRACTIONS, section

BASE = DIR / 'page2'
SETS = {'higher': ['H1', 'H2'], 'lower': [f'L{i+1}' for i in range(5)],
        'transom': [f'T{i+1}' for i in range(6)]}
PLANS = dict(lower=SETS['lower'], upper=SETS['higher'] + SETS['transom'],
             combined=SETS['higher'] + SETS['lower'])


def source(name):
    with Path('docs/hybrid/opening-supplement.tsv').open() as f:
        row = next(r for r in csv.DictReader(f, delimiter='\t') if r['local'] == name)
    path = BASE / name
    if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
        raise ValueError('Другая редакция')
    return path


def visible(boxes, z):
    return sorted(k for k, (_, low, _, high) in boxes.items() if low < z < high)


def bands(boxes):
    heights = sorted({z for box in boxes.values() for z in box[1::2]})
    return [(a, b, visible(boxes, (a+b)/2)) for a, b in zip(heights[:-1], heights[1:], strict=True)]


def observed(boxes, levels, delta):
    ids = [visible(boxes, z+delta) for z in levels]
    hits = set().union(*ids)
    return dict(raw=sum(map(len, ids)), unique=len(hits), missing=sorted(set(boxes)-hits),
                ids=ids, delta=delta)


def wall_slice(parts, x):
    return {i: section(p[t][:, :, [1, 2, 0]], x) for i, p, t in parts}


def check_slice(parts, host, full, fraction):
    p = full[0][1][:, 0]
    x = p.min() + fraction * (p.max()-p.min())
    before = wall_slice(full, x)[host]
    cuts = wall_slice(parts, x)
    after = cuts.pop(host)
    removed = before - after
    declared = shapely.union_all(list(cuts.values()))
    discrepancy = ((before & declared) ^ removed).area * 1e6
    if discrepancy > 1:
        raise ValueError(f'Вырез и вычитание стены отличаются на {discrepancy} мм²')
    report = dict(fraction=fraction, error_mm2=round(discrepancy, 4),
                  cavities=len(shapely.get_parts(removed)),
                  outside_mm2=round((declared-before).area * 1e6, 3))
    return report, {k: v & before for k, v in cuts.items()}


def label(shapes, classes):
    groups = {k: [] for k in SETS}
    for i, shape in shapes.items():
        if classes[i] is None:
            continue
        if not shape.equals(shapely.box(*shape.bounds)):
            raise ValueError('Вырез не прямоугольный')
        a, b, c, d = [round(v*1000, 2) for v in shape.bounds]
        key = 'transom' if b > 3000 else ('higher' if b > 1800 else 'lower')
        groups[key].append(((a, b, c, d), i))
    boxes, info = {}, {}
    for key, items in groups.items():
        for k, (box, i) in zip(SETS[key], sorted(items), strict=True):
            boxes[k] = box
            info[k] = dict(cut=i, kind=classes[i])
    if {k for k in info if info[k]['kind'] == 'IfcDoor'} != {'H1', 'L2'}:
        raise ValueError('Нарушена ручная привязка дверей')
    return boxes, info


def geometry(model):
    wall = model.by_id(333235)
    cuts = [r.RelatedOpeningElement for r in wall.HasOpenings]
    classes = {}
    for cut in cuts:
        fill = [r.RelatedBuildingElement.is_a() for r in cut.HasFillings]
        if len(fill) > 1 or (fill and fill[0] not in ('IfcDoor', 'IfcWindow')):
            raise ValueError('Неоднозначное заполнение')
        classes[cut.id()] = fill[0] if fill else None
    parts = list(mesh(model, [wall, *cuts]))
    full = list(mesh(model, [wall], uncut=True))
    reports, cases = [], []
    for fraction in FRACTIONS:
        report, shapes = check_slice(parts, wall.id(), full, fraction)
        if shapes.keys() != classes.keys():
            raise ValueError("Потерян вырез")
        reports.append(report)
        cases.append(label(shapes, classes))
    if any(item != cases[0] for item in cases):
        raise ValueError('Состав проёмов зависит от глубины среза')
    empty = sorted(i for i, kind in classes.items() if not kind)
    return dict(host=wall.id(), slices=reports, empty=empty, boxes=cases[0][0], info=cases[0][1])


def main():
    import ifcopenshell
    from ifcopenshell.util.unit import calculate_unit_scale

    model = ifcopenshell.open(str(source('s.ifc')))
    result = geometry(model)
    units = calculate_unit_scale(model) * 1000
    levels = [round(model.by_id(i).Elevation * units, 2) for i in (142, 160)]
    boxes = result['boxes']
    zones = bands(boxes)
    matched = {k: [(a, b) for a, b, ids in zones if sorted(seq) == ids]
               for k, seq in PLANS.items()}
    scans = [observed(boxes, levels, d) for d in (900, 1200, 1350, 1500)]
    result.update(levels=levels, bands=zones, matches=matched, scans=scans)
    print(result['slices'], matched, [(r['raw'], r['unique']) for r in scans])
    (BASE / 'wall.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    main()
