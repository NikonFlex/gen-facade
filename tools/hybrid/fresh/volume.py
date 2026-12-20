"""Проверочная 3D-оболочка по плану и ведомости проёмов. Без гипотез о крыше."""
import json
import math
import tarfile
from collections import Counter, defaultdict

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.concepts import ARCHIVE, REV, TOL
from tools.hybrid.fresh.extract import ROOT

VIEW = ROOT / 'viewer'


def solid(length, height, cuts):
    pieces = []
    start = 0.
    for cut in sorted(cuts, key=lambda x: x['offset']):
        a = cut['offset'] - cut['width'] / 2
        b = a + cut['width']
        sill = cut['sill']
        top = sill + cut['height']
        if a < start - TOL or b > length + TOL or sill < -TOL or top > height + TOL:
            raise ValueError('Проём вне стены или пересекает соседний')
        pieces.extend([(start, a, 0, height), (a, b, 0, sill), (a, b, top, height)])
        start = b
    pieces.append((start, length, 0, height))
    return [(a, b, c, d) for a, b, c, d in pieces if b > a and d > c]


def block(wall, rect, z, kind):
    a, b, c, d = rect
    dx, dy = wall['x2'] - wall['x1'], wall['y2'] - wall['y1']
    length = math.hypot(dx, dy)
    if not length or (abs(dx) > TOL and abs(dy) > TOL):
        raise ValueError('В прототипе нужны ортогональные участки')
    t = wall['thickness']
    size = [b - a, t] if abs(dx) > TOL else [t, b - a]
    mid = (a + b) / (2 * length)
    return dict(pos=[wall['x1'] + mid * dx, wall['y1'] + mid * dy, z + (c + d) / 2],
                size=[*size, d - c], kind=kind, level=wall['level'], wall=wall['id'])


def build_wall(d, w, cuts, verified):
    z = w['level'] * d['floor_to_floor']
    length = math.hypot(w['x2'] - w['x1'], w['y2'] - w['y1'])
    material = 'outside' if w['exterior'] else 'inside'
    for rect in solid(length, d['wall_height'], cuts):
        yield block(w, rect, z, material)
    for o in cuts:
        a = o['offset'] - o['width'] / 2
        rect = (a, a + o['width'], o['sill'], o['sill'] + o['height'])
        obj = block(w, rect, z, 'glass' if o['kind'] == vocab.WINDOW else 'door')
        obj.update(id=o['id'], rooms=o['rooms'], sill=o['sill'], width=o['width'],
                   height=o['height'], dxf=verified.get(o['id'], {}).get('status'))
        yield obj


def model(d, record):
    openings = defaultdict(list)
    for o in d['openings']:
        openings[o['wall']].append(o)
    parts = [piece for w in d['walls']
             for piece in build_wall(d, w, openings[w['id']], record['windows'])]
    if {b['id'] for b in parts if 'id' in b} != {o['id'] for o in d['openings']}:
        raise ValueError('Потерян проём')
    rooms = [dict(id=r['id'], name=r['name'], level=r['level'], cell=r['cell'])
             for r in d['rooms'] if not r['outdoor']]
    return dict(id=record['slug'], title=d['program']['title'], levels=d['levels'],
                pitch=d['floor_to_floor'], height=d['wall_height'], boxes=parts, rooms=rooms,
                source=f"https://github.com/20vision/house-plans/tree/{REV}/plans/{record['slug']}")


def eligible(record):
    return (record['stratum'] == 'candidate' and not record['flags'] and not record['errors']
            and len(record['checks']) == record['levels']
            and all(c['verified'] for c in record['checks'].values())
            and bool(record['windows'])
            and all(w['status'] == 'matched' for w in record['windows'].values()))


def main():
    records = [json.loads(line) for line in (ROOT / 'audit.jsonl').read_text().splitlines()]
    if len(records) != 503:
        raise ValueError('Неполная опись')
    counts = Counter(w['status'] for r in records for w in r['windows'].values())
    print(counts, Counter(k for r in records for k in r['flags']))
    print(Counter(r['levels'] for r in records if eligible(r)))
    chosen = [next(r for r in records if eligible(r) and r['levels'] == n) for n in (1, 2)]
    with tarfile.open(ARCHIVE) as archive:
        paths = {m.name.split('/')[-2]: m for m in archive if m.name.endswith('/building.json')}
        data = [model(json.load(archive.extractfile(paths[r['slug']])), r) for r in chosen]
    VIEW.mkdir(parents=True, exist_ok=True)
    (VIEW / 'demo.json').write_text(json.dumps(data, allow_nan=False))
    print([(h['id'], len(h['boxes'])) for h in data])


if __name__ == '__main__':
    main()
