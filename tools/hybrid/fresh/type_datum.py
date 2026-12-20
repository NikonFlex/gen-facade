"""F25c. Разности отметок одних и тех же полостей при четырёх началах отсчёта."""
import json
from itertools import combinations
from statistics import mean

import numpy

from tools.hybrid.fresh import type_scores
from tools.hybrid.fresh.od_rooms import load_rooms
from tools.hybrid.fresh.od_types import verify


def bottom(vertices, indices):
    triangles = vertices[indices]
    a, b, c = triangles.transpose(1, 0, 2)
    down = numpy.cross(b-a, c-a)[:, 2] < -1e-8
    if not down.any():
        return None
    low = float(vertices[:, 2].min())
    return low if numpy.max(numpy.abs(triangles[down, :, 2]-low)) <= 1e-6 else None


def offsets(one, two, floors):
    result = {}
    for key in ('level_z', 'wall_z', 'room_z', 'mesh'):
        a, b = [floors.get(o['room']) if key == 'mesh' else o[key] for o in (one, two)]
        if a is None or b is None:
            return None
        result[key] = [round(1000*((two['box'][i]-b)-(one['box'][i]-a)), 4) for i in (1, 3)]
    return result


def compare(rows, data, floors, method):
    pairs = []
    skipped = 0
    for group in type_scores.partition(data, method):
        for i, j in combinations(group, 2):
            values = offsets(rows[i], rows[j], floors)
            if values is None:
                skipped += 1
            else:
                pairs.append(dict(indices=[i, j], delta=values))
    scores = {}
    for key in pairs[0]['delta'] if pairs else []:
        errors = [max(map(abs, p['delta'][key])) for p in pairs]
        scores[key] = dict(confirmed25=sum(v <= 25 for v in errors),
                           mean_mm=round(mean(errors), 4), worst_mm=max(errors))
    changes = [p for p in pairs if len(set(map(tuple, p['delta'].values()))) > 1]
    return dict(pairs=len(pairs), skipped=skipped, scores=scores, changes=changes)


def analyze(record):
    base = type_scores.DIR/record['id']
    data, labels, links = [json.loads(base.with_suffix(f'.{s}.json').read_text())
                           for s in ('types', 'levels', 'links')]
    verify(labels, data)
    if not data['source'] == labels['source'] == links['source'] == record['sha256']:
        raise ValueError('Изменилась редакция')
    floors = {i: bottom(*mesh) for i, mesh in load_rooms(base, links).items()}
    rows = labels['rows']
    usable = [o for o in rows if floors.get(o['room']) is not None]
    mismatch = sum(abs(o['room_z']-floors[o['room']]) > .001 for o in usable)
    refs = {o['room']: round(1000*floors[o['room']], 4) for o in usable}
    summary = {k: compare(rows, data['inputs'], floors, k) for k in ('style', 'style_level')}
    result = dict(available=len(usable), mismatch=mismatch, room_min_mm=refs,
                  groups=summary, metadata=data['metadata'], binding=data['binding'])
    print(record['id'], len(usable), mismatch, [(k, v['pairs'], v['scores'])
                                              for k, v in summary.items()])
    return result


if __name__ == '__main__':
    data = {r['id']: analyze(r) for r in type_scores.projects()}
    type_scores.REGISTER.with_name("opening-type-datum.json").write_text(
        json.dumps(data, indent=2) + "\n"
    )
