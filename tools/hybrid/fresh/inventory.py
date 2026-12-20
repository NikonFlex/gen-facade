"""Идентичность планов и валидность геометрии, без оценки композиции."""
import hashlib
import json
import re
import tarfile
from collections import Counter
from itertools import product

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.concepts import ARCHIVE, SHA, quality, stratum
from tools.hybrid.fresh.envelope import inspect_levels, tile
from tools.hybrid.fresh.extract import ROOT
from tools.hybrid.fresh.volume import eligible, model

TAGS = ('barndominium', 'cabin', 'tiny', 'container')


def digest(value):
    return hashlib.sha256(value).hexdigest()


def transform(tiles, swap, sx, sy):
    for level, outside, x, y, a, b in tiles:
        if swap:
            x, y, a, b = y, x, b, a
        u, v = sorted((x * sx, a * sx))
        p, q = sorted((y * sy, b * sy))
        yield level, outside, u, p, v, q


def normalize(items, rank):
    xs = sorted({x for t in items for x in t[2::2]})
    ys = sorted({y for t in items for y in t[3::2]})
    u = {x: i if rank else x - xs[0] for i, x in enumerate(xs)}
    v = {y: i if rank else y - ys[0] for i, y in enumerate(ys)}
    return sorted((level, out, u[x], v[y], u[a], v[b]) for level, out, x, y, a, b in items)


def signatures(tiles):
    views = [list(transform(tiles, *m)) for m in product((False, True), (1, -1), (1, -1))]
    return tuple(digest(json.dumps(min(normalize(v, rank) for v in views)).encode())
                 for rank in (False, True))


def projects():
    if digest(ARCHIVE.read_bytes()) != SHA:
        raise ValueError('Неверная версия 20Vision')
    lines = (ROOT / 'audit.jsonl').read_text().splitlines()
    index = {r['slug']: r for r in map(json.loads, lines)}
    if len(index) != len(lines):
        raise ValueError('Повторы в описи')
    with tarfile.open(ARCHIVE) as archive:
        for member in archive:
            if not member.name.endswith('/building.json'):
                continue
            record = index.pop(member.name.split('/')[-2])
            raw = archive.extractfile(member).read()
            if digest(raw) != record['sha256']:
                raise ValueError('Источник изменился')
            yield json.loads(raw), record
    if index:
        raise ValueError('Лишние записи в описи')


def window_clashes(d, levels):
    axis = {w['id']: int(w['x1'] == w['x2']) for w in d['walls']}
    windows = {o['id'] for o in d['openings'] if o['kind'] == vocab.WINDOW}
    return [event['overlap_mm'][axis[event['host']]] for level in levels
            for event in level['intrusions'] if event['opening'] in windows]


def contact_counts(walls, levels):
    exterior = {w['id']: w['exterior'] for w in walls}
    events = [i for level in levels for i in level['intrusions']]
    outside = {i['opening'] for i in events if exterior[i['host']]}
    inside = {i['opening'] for i in events if not exterior[i['host']]}
    return dict(exterior=len(outside), interior=len(inside), events=len(events))


def inspect(d, record):
    name = record['slug']
    if quality(d) != record['flags'] or stratum(name, d) != record['stratum']:
        raise ValueError('Устаревшая опись')
    exact, order = signatures([tile(room) for room in d['rooms']])
    p = d['program']
    text = ' '.join((name, p['title'], p['summary'])).lower()
    result = dict(slug=name, exact=exact, order=order, candidate=eligible(record),
                  tags=[t for t in TAGS if re.search(r'\b' + t + r's?\b', text)],
                  separation_mm=round((d['floor_to_floor'] - d['wall_height']) * 1000)
                  if d['levels'] > 1 else None)
    if record['flags']:
        return dict(result, rejected=record['flags'])
    built = model(d, record)
    levels = inspect_levels(d, built['boxes'])
    blocked = {k for level in levels for k in level['blocked']}
    kinds = Counter(o['kind'] for o in d['openings'] if o['id'] in blocked)
    return dict(result, levels=levels, blocked_kinds=kinds,
                window_clashes=window_clashes(d, levels),
                contacts=contact_counts(d['walls'], levels))


def summarize(rows):
    built = [r for r in rows if 'levels' in r]
    stats = dict(projects=len(rows), built=len(built), levels=sum(len(r['levels']) for r in built))
    for k in ('exact', 'order'):
        groups = Counter(r[k] for r in rows)
        stats[k] = dict(unique=len(groups), repeated=sum(n > 1 for n in groups.values()),
                        members=sum(n for n in groups.values() if n > 1))
    stats['tags'] = Counter(tag for r in rows for tag in r['tags'])
    stats['tagged'] = sum(bool(r['tags']) for r in rows)
    stats['separation_mm'] = Counter(r['separation_mm'] for r in built
                                     if r['separation_mm'] is not None)
    for k in ('missing_mm', 'extra_mm', 'duplicate_mm', 'room_overlap_mm2', 'corner_pairs',
              'blocked', 'cross'):
        stats[k] = sum(any(level[k] for level in r['levels']) for r in built)
    stats['blocked_kinds'] = sum((Counter(r['blocked_kinds']) for r in built), Counter())
    for key in ('exterior', 'interior', 'events'):
        counts = [r['contacts'][key] for r in built]
        stats[key] = dict(projects=sum(map(bool, counts)), total=sum(counts))
    stats['window_projects'] = sum(bool(r['window_clashes']) for r in built)
    stats['window_contact_widths_mm'] = Counter(x for r in built for x in r['window_clashes'])
    return stats


def main():
    rows = [inspect(d, record) for d, record in projects()]
    report = dict(all=summarize(rows), candidates=summarize([r for r in rows if r['candidate']]))
    (ROOT / 'inventory.json').write_text(json.dumps(rows, allow_nan=False))
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
