"""F10. Срезы на всех выбранных отметках без назначения окна на конкретный лист."""
import json
from collections import Counter

import numpy
import shapely

from tools.hybrid.fresh.od_links import local
from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_plan import BASE, EXTRA, HEIGHTS_M
from tools.hybrid.fresh.od_rooms import section
from tools.hybrid.fresh.od_views import load
from tools.hybrid.fresh.od_voids import triangles

FLOORS = {
    'Aalseth_Residence': ('BOAT HOUSE', 'BASEMENT', 'LR', 'GARAGE', '2ND FLOOR'),
    'Accessory_Dwelling_Unit': ('BASEMENT', '1ST FLOOR'),
    'Lake_Kegonsa_Home': ('Basement', '1st Floor', '2nd Floor', 'Garage', '3rd Floor', '4th Floor')
}


def sheets(rows, levels, heights):
    visits = Counter()
    own = set()
    for i, row in enumerate(rows):
        bottom, top = row['box'][1::2]
        for key, z in levels.items():
            n = sum(round(bottom-z, 7) < h < round(top-z, 7) for h in heights)
            if n:
                visits[i] += n
                if row['level'] == key:
                    own.add(i)
    repeated = sum(n > 1 for n in visits.values())
    return dict(n=len(visits), omitted=len(rows)-len(visits), repeated=repeated, own=len(own),
                foreign_only=len(visits)-len(own), raw=visits.total())


def sample(row, body, y, z):
    left, low, right, high = row['box']
    if not low < z < high:
        return None
    local_z = z - row['origin']
    vertical = shapely.from_wkt(row['shape'])
    line = shapely.LineString([(left, local_z), (right, local_z)])
    span = line.intersection(vertical)
    if span.length == 0:
        return dict(n=0, mismatch=1, blocked_mm=None)
    plan = section(body, local_z)
    shifted = shapely.transform(span, lambda xy: xy + [0., y-local_z])
    n = sum(shapely.contains_xy(plan, left + (right-left)*q, y) for q in (.25, .5, .75))
    return dict(n=3, mismatch=int(n), blocked_mm=round((plan & shifted).length*1000, 3))


def validate(rows, contexts, levels):
    measurements = []
    for row in rows:
        body, y = contexts[row['host']]
        for level in levels.values():
            for height in HEIGHTS_M:
                result = sample(row, body, y, level+height)
                if result:
                    measurements.append(result)
    return dict(spans=len(measurements), tests=sum(v['n'] for v in measurements),
                hits_in_solid=sum(v['mismatch'] for v in measurements),
                max_blocked_mm=max((v['blocked_mm'] or 0.) for v in measurements))


def contexts(record, rows):
    path = (DIR / record['id']).with_suffix('.links.json')
    links = json.loads(path.read_text())
    if links['source'] != record['sha256']:
        raise ValueError('Другая редакция стен')
    walls = triangles(load(record), {r['host'] for r in rows})
    result = {}
    for host, body in walls.items():
        wall = links['walls'][str(host)]
        frame = numpy.asarray(wall['pose'])
        y = (wall['bounds'][1] + wall['bounds'][4]) / 2
        result[host] = local(body, frame, links['scale']), y
    return result


def compare(rows, levels):
    result = {str(h): sheets(rows, levels, [h]) for h in HEIGHTS_M}
    result['both'] = sheets(rows, levels, [BASE, EXTRA])
    return dict(levels=list(levels), slices=result)


def run(record):
    path = (DIR / record['id']).with_suffix('.levels.json')
    data = json.loads(path.read_text())
    if data['source'] != record['sha256']:
        raise ValueError('Другая редакция полостей')
    floors = data['floors']
    rows = data['rows']
    names = FLOORS[record['id']]
    chosen = {int(k): f['z'] for k, f in floors.items() if f['name'] in names}
    if len(chosen) != len(names):
        raise ValueError('Проверить уровни')
    all_levels = {int(k): f['z'] for k, f in floors.items()}
    check = validate(rows, contexts(record, rows), all_levels)
    return dict(source=data['source'], chosen=compare(rows, chosen),
                all_levels=compare(rows, all_levels), verification=check)


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-sheets.json').write_text(text + '\n')
    for key, item in report.items():
        print(key, item['verification'], item['chosen']['slices']['1.2'],
              item['chosen']['slices']['both'], item['all_levels']['slices']['both'])
