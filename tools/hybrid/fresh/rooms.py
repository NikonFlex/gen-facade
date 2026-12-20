"""KIT. Геометрия участков вдоль фасада без доступа к исходным окнам."""
import itertools
import json

import shapely
from shapely.geometry import shape

from tools.hybrid.fresh.generate import DATA, interval, layout, runs, violations

PATH = DATA / 'kit'
DIMS = (12., 10.)


def spans(row, rooms, dimensions, inset):
    x, y = dimensions
    side = row['side']
    lines = {'S': [(0, inset), (x, inset)], 'N': [(x, y - inset), (0, y - inset)],
             'E': [(x - inset, 0), (x - inset, y)], 'W': [(inset, y), (inset, 0)]}
    line = shapely.LineString(lines[side])
    sections = []
    for r in rooms:
        if r['level'] != row['level']:
            continue
        overlap = line.intersection(shape(r['footprint']))
        for part in shapely.get_parts(overlap):
            if part.length <= .001:
                continue
            ends = [round(line.project(shapely.Point(p)), 6) for p in part.coords]
            sections.append((min(ends), max(ends), r['id']))
    return sorted(sections)


def adjacent(o, sections):
    a, b = interval(o)
    return [room for x, y, room in sections if min(b, y) - max(a, x) > .001]


def propose(row, sections, repeated):
    boxes = []
    for left, right, _ in sections:
        for x, y in runs(row):
            a, b = max(left, x), min(right, y)
            if b - a < 1.2:
                continue
            candidates = layout([(a, b)], 3. if repeated else b - a, 1.2)
            boxes.extend(item for item in candidates if not violations(row, item))
    return boxes


def transfer(rows, sections, order):
    moved = []
    for i, row in enumerate(rows):
        j = i // 4 * 4 + order[i % 4]
        ratio = row['length'] / rows[j]['length']
        moved.append([(a * ratio, b * ratio, k) for a, b, k in sections[j]])
    return moved


def free_variants(rows, sections):
    walls = [[(0., row['length'], -1)] for row in rows]
    options = {'wall': walls, 'rooms': sections}
    for order in itertools.permutations(range(4)):
        name = 'move_' + ''.join(map(str, order))
        options[name] = transfer(rows, sections, order)
    return {f'{name}_{int(repeat)}': [propose(r, s, repeat)
                                      for r, s in zip(rows, groups, strict=True)]
            for name, groups in options.items() for repeat in (False, True)}


def role_assignments(rows, sections, rooms):
    ground = [r for r in rooms if not r['level']]
    names = [r['name'] for r in ground]
    ids = [r['id'] for r in ground]
    key = [adjacent(o, s) for r, s in zip(rows, sections, strict=True) for o in r['windows']]
    if any(len(k) != 1 for k in key):
        raise ValueError('Неоднозначная принадлежность заданного проёма')
    for labels in itertools.permutations(names):
        mapping = dict(zip(ids, labels, strict=True))
        yield [mapping.get(k[0], 'Galerie') for k in key]


def main():
    rooms = json.loads((PATH / 'spaces.json').read_text())
    rows = json.loads((PATH / 'blind.json').read_text())
    given = json.loads((PATH / 'given.json').read_text())
    probes = {d: [spans(r, rooms, DIMS, d) for r in rows] for d in (.25, .31, .35, .45, .60)}
    sections = probes[.35]
    if sections != [spans(r, rooms, DIMS, .35) for r in given]:
        raise ValueError('Утечка через известные оси')
    result = dict(probes=probes, free=free_variants(rows, sections),
                  roles=list(role_assignments(given, sections, rooms)))
    (PATH / 'context.json').write_text(json.dumps(result, allow_nan=False))
    print(len(result['free']), 'geometry variants', len(result['roles']), 'role permutations')
    print({d: sum(len(v) for v in group) for d, group in probes.items()})


if __name__ == '__main__':
    main()
