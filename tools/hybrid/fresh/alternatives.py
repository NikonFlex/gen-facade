"""F12. Парные варианты на вымышленных планах. Внутренние размеры в мм."""
import hashlib
import json
import tomllib
from pathlib import Path

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.envelope import contact_pairs
from tools.hybrid.fresh.rebuild import walls
from tools.hybrid.fresh.volume import VIEW, build_wall

PATH = Path(__file__).with_suffix('.toml')
CONFIG = tomllib.loads(PATH.read_text())
AUDIT = Path('docs/hybrid/alternatives.json')


def variant(house, option):
    rows = [[[cut[-1] if option and len(cut) == 5 else cut[0], *cut[1:4], 'window']
             for cut in row] for row in house['rows']]
    w, h = CONFIG['door']
    rows[0].extend([x, w, 0, h, 'door'] for x in house['doors'])
    zone = None
    if 'zone_order' in house:
        zone = [house['doors'][0], *CONFIG['zones'][option ^ house['zone_order']]]
    return dict(rows=[sorted(row) for row in rows], zone=zone)


def collection():
    return [dict(size=h['size'], mode='given' if 'zone_order' in h else 'blind',
                 entry=h['doors'][0], variants=[variant(h, k) for k in (0, 1)])
            for h in CONFIG['house']]


def plan(case, option):
    rows = case['variants'][option]['rows']
    return [[[x, w, kind] for x, w, _, _, kind in row
             if kind == vocab.DOOR or case['mode'] == 'given'] for row in rows]


def wall_parts(wall, row, pitch):
    inset = wall['thickness'] if wall['id'] in 'EW' else 0
    cuts = []
    for i, (x, w, z, h, kind) in enumerate(row):
        if w <= 0 or h <= 0 or kind not in (vocab.WINDOW, vocab.DOOR):
            raise ValueError('Неверные размеры или тип')
        cuts.append(dict(offset=x-inset, width=w, sill=z, height=h, kind=kind, rooms=[],
                         id=f"{wall['level']}{wall['id']}-{i}"))
    config = dict(floor_to_floor=pitch, wall_height=pitch)
    return list(build_wall(config, wall, cuts, {}))


def shell(case, option):
    width, depth, pitch, rise = case['size']
    rows = case['variants'][option]['rows']
    if len(rows) not in (4, 8) or min(width, depth, pitch, rise) <= 0:
        raise ValueError('Габариты дома')
    dims = width, depth, CONFIG['thickness']
    parts = []
    for level in range(len(rows)//4):
        for i, wall in enumerate(walls(level, dims)):
            parts.extend(wall_parts(wall, rows[level*4+i], pitch))
    if list(contact_pairs(parts)) or sum('id' in p for p in parts) != sum(map(len, rows)):
        raise ValueError('Стены пересекаются или потеряны проёмы')
    return parts


def colored(case, option):
    alt = case['variants'][option]
    if case['mode'] == vocab.BLIND:
        if alt['zone'] is not None:
            raise ValueError('Изменение отделки при свободных осях')
        return 0
    x, w, h = alt['zone']
    if x != case['entry'] or min(x, case['size'][0]-x)*2 < w or not 0 < h <= case['size'][2]:
        raise ValueError('Зона вне входа или этажа')
    door = None
    for a, b, z, height, kind in alt['rows'][0]:
        if (a, kind) == (x, vocab.DOOR) and b < w and z == 0 and height < h:
            door = b*height
        elif 2*abs(a-x) < w+b and z < h:
            raise ValueError('Зона заходит на другой проём')
    if not door:
        raise ValueError('Зона не охватывает главный вход')
    return w*h-door


def verify(case):
    a, b = case['variants']
    if plan(case, 0) != plan(case, 1) or a == b:
        raise ValueError('Нарушен план или нет различия')
    changed = 0
    for first, second in zip(a['rows'], b['rows'], strict=True):
        for x, y in zip(first, second, strict=True):
            if x == y:
                continue
            if case['mode'] != vocab.BLIND or x[1:] != y[1:] or x[-1] != vocab.WINDOW:
                raise ValueError('Изменён запрещённый параметр')
            changed += 1
    area = colored(case, 0)
    if area != colored(case, 1):
        raise ValueError('Изменилась видимая площадь отделки')
    frames = [len(shell(case, i)) for i in [0, 1]]
    return dict(n=sum(map(len, a['rows'])), changed_axes=changed, accent_mm2=area, solids=frames)


def entrance(c, show):
    alt = max(c['variants'], key=lambda v: v['zone'][2])
    result = dict(size=c['size'], rows=[row if i%4 == 0 else []
                                       for i, row in enumerate(alt['rows'])])
    if show:
        result['zone'] = alt['zone']
    return result


def entry_decks(version):
    hashes = {}
    for i, case in enumerate(collection()):
        if case['mode'] != 'given':
            continue
        for show in (False, True):
            data = dict(front=entrance(case, show), colors=CONFIG['palettes'][0], version=version)
            name = f'entry-{i}-{int(show)}.json'
            content = json.dumps(data, sort_keys=True).encode()
            (VIEW/name).write_bytes(content)
            hashes[name] = hashlib.sha256(content).hexdigest()
    return hashes


def prepare():
    cases = collection()
    results = [dict(mode=c['mode'], size=c['size'], **verify(c)) for c in cases]
    if len(cases) != 8 or len({tuple(c['size']) for c in cases}) != len(cases):
        raise ValueError('Число или повтор габаритов')
    public = [dict(size=c['size'], mode=c['mode'], plan=plan(c, 0), variants=c['variants'])
              for c in cases]
    # У пар есть видимая зона входа. Проба без подсказки загружает отдельный вид.
    deck = dict(cases=public, palettes=CONFIG['palettes'], thickness=CONFIG['thickness'])
    encoded = json.dumps(deck, sort_keys=True, allow_nan=False).encode()
    report = dict(sha256=hashlib.sha256(encoded).hexdigest(),
                  config=hashlib.sha256(PATH.read_bytes()).hexdigest(), cases=results)
    return encoded, report, [c['entry'] for c in cases]


def main():
    encoded, report, entries = prepare()
    (VIEW / 'pairs.json').write_bytes(encoded)
    report['entry_hashes'] = entry_decks(report['sha256'])
    manifest = dict(version=report['sha256'], files=report['entry_hashes'])
    (VIEW/'pair-files.json').write_text(json.dumps(manifest))
    key = dict(sha256=report['sha256'], entries=entries)
    (VIEW.parent / 'pair-key.json').write_text(json.dumps(key))
    AUDIT.write_text(json.dumps(report, indent=2)+'\n')
    print(report)


if __name__ == '__main__':
    main()
