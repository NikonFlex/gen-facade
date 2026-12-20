"""Исследовательская сверка выходов 20Vision. Без распаковки произвольных путей."""
import hashlib
import io
import json
import math
import re
import tarfile
from collections import Counter, defaultdict

import ezdxf
import numpy
from ezdxf import units

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.extract import ROOT

ARCHIVE = ROOT / 'concepts.tar.gz'
SHA = '0699ec384accc8eeb3ebfffeccada22e7dccec11c4c94157edcf750b2cdac96f'
REV = '45652185832bb97ccd45fd67f560263f5b5f962b'
TOL = 0.001


def canonical(a, b):
    left, right = sorted((a, b))
    return (*left, *right)


def segment(w, o):
    dx, dy = w['x2'] - w['x1'], w['y2'] - w['y1']
    length = math.hypot(dx, dy)

    def xy(t):
        return w['x1'] + dx * t / length, w['y1'] + dy * t / length

    return canonical(xy(o['offset'] - o['width'] / 2), xy(o['offset'] + o['width'] / 2))



def traces(wall, opening):
    x, y, a, b = segment(wall, opening)
    factor = wall['thickness'] / (2 * math.hypot(a - x, b - y))
    for k in (-1, 0, 1):
        dx, dy = k * (y - b) * factor, k * (a - x) * factor
        yield x + dx, y + dy, a + dx, b + dy


def bijection(predicted, observed):
    p = numpy.asarray(predicted).reshape(-1, 4)
    q = numpy.asarray(observed).reshape(-1, 4)
    error = numpy.abs(p[:, None] - q[None, :]).max(axis=2)
    adj = error <= TOL
    forward, reverse = adj.sum(axis=1), adj.sum(axis=0)
    return dict(verified=bool((forward == 1).all() and (reverse == 1).all()),
                missing=int(sum(forward == 0)), ambiguous=int(sum(forward > 1)),
                extra=int(sum(reverse == 0)), reused=int(sum(reverse > 1)),
                expected=len(p), actual=len(q), max_m=float(error[adj].max(initial=0)))


def stratum(slug, d):
    p = d['program']
    txt = ' '.join((slug, p['title'], p['summary'])).lower()
    if p.get('building_type') != 'residential':
        return 'nonresidential'
    if p.get('dwellings', 1) > 1 or len(p.get('unit_entrances', [])) > 1:
        return 'multiunit'
    if p.get('party_walls') or any(w.get('party') for w in d['walls']):
        return 'party'
    if re.search(r'town.?house|semi.?detached|terraced house|\brow.?house|duplex|dual.?occupancy',
                 txt):
        return 'possibly_attached'
    if re.search(r'\badu\b|granny|in.?law|annex|apartment|accessory dwelling|multi.?generation|'
                 r'multi.?family|guest.?house|pool.?house|backyard.?cottage|casita', txt):
        return 'accessory_or_suite'
    if sum(r['type'] == 'kitchen' for r in d['rooms']) != 1:
        return 'check_program'
    return 'candidate'


def verify_levels(d, lines, walls):
    predicted = defaultdict(list)
    for o in d['openings']:
        if o['kind'] in (vocab.WINDOW, 'patio_door') and o['wall'] in walls:
            predicted[o['level']].extend(traces(walls[o['wall']], o))
    return {i: bijection(predicted[i], observed) for i, observed in lines.items()}


def glazing(stream):
    drawing = ezdxf.read(io.StringIO(stream.read().decode('utf-8', errors='replace')))
    if drawing.units not in (units.IN, units.MM, units.M, units.CM, units.FT):
        raise ValueError(f'unknown_units_{drawing.units}')
    scale = units.conversion_factor(drawing.units, units.M)
    return [canonical(tuple(e.dxf.start.xy * scale)[:2], tuple(e.dxf.end.xy * scale)[:2])
            for e in drawing.modelspace().query('LINE[layer=="A-GLAZ"]')]


def window_result(target, lines):
    error = min((max(abs(a - b) for a, b in zip(target, line, strict=True))
                 for line in lines), default=None)
    return dict(status='matched' if error is not None and error <= TOL else 'unmatched',
                max_error_m=error, segment=target)


def levels(archive, prefix, n):
    result, errors = {}, {}
    for i in range(n):
        try:
            result[i] = glazing(archive.extractfile(f'{prefix}/plan-level{i + 1}.dxf'))
        except (KeyError, ValueError, ezdxf.DXFError) as err:
            errors[i] = str(err)
    return result, errors


def quality(d):
    flags = Counter()
    walls = {w['id']: w for w in d['walls']}
    rooms = {r['id']: r for r in d['rooms']}
    if len(walls) != len(d['walls']) or len(rooms) != len(d['rooms']):
        flags['duplicate'] += 1
    cuts = defaultdict(list)
    for o in d['openings']:
        w = walls.get(o['wall'])
        if not w or o['level'] != w['level']:
            flags['bad_wall'] += 1
            continue
        if any(r not in rooms or rooms[r]['level'] != o['level'] for r in o['rooms']):
            flags['bad_room'] += 1
        length = math.hypot(w['x2'] - w['x1'], w['y2'] - w['y1'])
        lo, hi = o['offset'] - o['width'] / 2, o['offset'] + o['width'] / 2
        if lo < -TOL or hi > length + TOL or hi <= lo:
            flags['off_wall'] += 1
        if o['sill'] < -TOL or o['height'] <= 0 or o['sill'] + o['height'] > d['wall_height'] + TOL:
            flags['bad_height'] += 1
        if any(min(hi, b) - max(lo, a) > TOL for a, b in cuts[o['wall']]):
            flags['overlap_x'] += 1
        cuts[o['wall']].append((lo, hi))
    return flags


def inspect(archive, path):
    raw = archive.extractfile(path).read()
    d = json.loads(raw)
    prefix = path.rsplit('/', 1)[0]
    lines, errors = levels(archive, prefix, d['levels'])
    walls = {w['id']: w for w in d['walls']}
    results = {}
    for o in d['openings']:
        if o['kind'] != vocab.WINDOW:
            continue
        w = walls.get(o['wall'])
        if w is None or o['level'] not in lines:
            results[o['id']] = dict(status='missing')
        else:
            results[o['id']] = window_result(segment(w, o), lines[o['level']])
    if len(results) != sum(o['kind'] == vocab.WINDOW for o in d['openings']):
        raise ValueError(f'{path}: duplicate window ID')
    return dict(slug=prefix.split('/')[-1], sha256=hashlib.sha256(raw).hexdigest(),
                stratum=stratum(prefix.split('/')[-1], d), checks=verify_levels(d, lines, walls),
                kind=d['program']['building_type'], levels=d['levels'], windows=results,
                flags=quality(d), errors=errors, walls=len(walls), rooms=len(d['rooms']))


def main():
    if hashlib.sha256(ARCHIVE.read_bytes()).hexdigest() != SHA:
        raise ValueError('Неверная версия 20Vision')
    with tarfile.open(ARCHIVE) as archive, (ROOT / 'audit.jsonl').open('w') as stream:
        paths = sorted(p.name for p in archive if p.name.endswith('/building.json'))
        for i, path in enumerate(paths, 1):
            item = inspect(archive, path)
            stream.write(json.dumps(item, allow_nan=False) + '\n')
            if i % 25 == 0:
                stream.flush()
                print(i, flush=True)
    print(len(paths), 'plans')


if __name__ == '__main__':
    main()
