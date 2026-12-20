"""F9c. Проверка соседства по фактическим сечениям пустот, с контролем глубины."""
import json
from collections import Counter

import numpy
import shapely

from tools.hybrid.fresh.od_mesh import DIR, REGISTER, projects
from tools.hybrid.fresh.od_rooms import (
    DEPTHS,
    FRACTIONS,
    classify,
    evidence,
    load_rooms,
    section,
    to_wall,
)


def sample(region, z, y, rooms):
    left, _, right, _ = region.bounds
    span = region & shapely.LineString([(left, z), (right, z)])
    if not span.length:
        return {}
    probe = shapely.transform(span, lambda xy: xy + [0., y - z])
    overlaps = {k: (probe & room).length for k, room in rooms.items()}
    return {k: d / span.length for k, d in overlaps.items() if d > .0001}


def measure(region, wall, spaces):
    samples = []
    _, bottom, _, top = region.bounds
    for fraction in FRACTIONS:
        z = bottom + fraction * (top - bottom)
        rooms = {k: section(body, z) for k, body in spaces.items()}
        for depth in DEPTHS:
            sides = {'-': wall[1] - depth, '+': wall[4] + depth}
            samples.append({k: sample(region, z, y, rooms) for k, y in sides.items()})
    return samples


def consistent(items):
    if len(items) != len(FRACTIONS) or any(row['status'] != 'stable' for row in items):
        return False
    return len({(tuple(r['cuts']), r['room'], r['side']) for r in items}) == 1


def sensitivities(samples, patios):
    indoors = [{s: {k: v for k, v in side.items() if k not in patios}
                for s, side in pair.items()} for pair in samples]
    return dict(p80=classify(samples, .8), p90=classify(samples, .9),
                no_patio=classify(indoors), center=evidence([samples[len(samples)//2]]))


def wall_rows(items, context, selected, patios):
    wall, spaces = context
    result = []
    for layer in items:
        for part in layer['components']:
            keys = [k for k in part['cuts'] if selected.get(str(k)) == 'IfcWindow']
            if not keys:
                continue
            region = shapely.from_wkt(part['shape'])
            row = dict(cuts=part['cuts'], windows=keys, fraction=layer['fraction'])
            if spaces:
                samples = measure(region, wall['bounds'], spaces)
                row.update(**classify(samples), samples=samples, **sensitivities(samples, patios))
            else:
                row.update(status='no_space_data')
            result.append(row)
    return result


def gather(path, links, voids):
    rooms = load_rooms(path, links)
    patios = {o['id'] for o in links['spaces'] if 'PATIO' in (o['name'] or '').upper()}
    results = {}
    for host, items in voids['walls'].items():
        wall = links['walls'][host]
        spaces = to_wall(rooms, numpy.asarray(wall['pose']), links['scale'])
        results[host] = wall_rows(items, (wall, spaces), voids['selected'], patios)
    return results


def layer_stats(rows, selected):
    actual = [part for row in rows for part in row['components']]
    groups = [''.join(sorted(selected.get(str(k), 'other') for k in p['cuts'])) for p in actual]
    raw = [keys for row in rows for keys in row['unclipped_groups']]
    count = sum(any(selected.get(str(k)) == 'IfcWindow' for k in keys) for keys in raw)
    metrics = ('full_mm2', 'added_mm2', 'removed_mm2', 'delta_mm2', 'outside_mm2')
    return dict(groups=Counter(groups), unclipped_window_groups=count,
                **{k: sum(row[k] for row in rows) for k in metrics},
                split=sum(str(k) in selected for row in rows for k in row['split']),
                lost=sum(str(k) in selected for row in rows for k in row['lost']))


def contact_stats(rows, original):
    middle = [v for v in rows if v['fraction'] == .5]
    options = ('p80', 'p90', 'no_patio', 'center')
    criteria = {key: Counter(v[key]['status'] for v in middle if key in v) for key in options}
    pairs = Counter()
    for v in middle:
        for key in v['windows']:
            old = original[str(key)]
            change = old['status'] + '_' + v['status']
            if change == 'stable_stable' and (old['room'], old['side']) != (v['room'], v['side']):
                change = 'reassigned'
            pairs[change] += 1
    all_ids = {k for v in rows for k in v['windows']}
    absent = sorted(all_ids - {k for v in middle for k in v['windows']})
    by_cut = {k: [r for r in rows if k in r['windows']] for k in all_ids}
    keys = [k for k, items in by_cut.items() if consistent(items)]
    return dict(middle=Counter(v['status'] for v in middle), transitions=pairs, variants=criteria,
                missing_middle=absent, consistent_windows=len(keys),
                consistent_voids=len({tuple(by_cut[k][0]['cuts']) for k in keys}))


def run(record):
    path = DIR / record['id']
    links, voids, original = [json.loads(path.with_suffix(s).read_text())
                              for s in ('.links.json', '.voids.json', '.contacts.json')]
    if not links['source'] == voids['source'] == original['source'] == record['sha256']:
        raise ValueError('Другая редакция модели')
    contacts = gather(path, links, voids)
    output = dict(source=record['sha256'], walls=contacts)
    path.with_suffix('.cavities.json').write_text(json.dumps(output, allow_nan=False))
    layers = [layer_stats(rows, voids['selected'])
              for rows in zip(*voids['walls'].values(), strict=True)]
    rows = [r for group in contacts.values() for r in group]
    return dict(source=record['sha256'], walls=len(contacts), fractions=FRACTIONS, layers=layers,
                contacts=contact_stats(rows, original['result']))


if __name__ == '__main__':
    report = {r['id']: run(r) for r in projects()}
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    REGISTER.with_name('opening-sections.json').write_text(text + '\n')
    for name, row in report.items():
        print(name, row['contacts'])
