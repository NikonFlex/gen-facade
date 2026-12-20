"""F20. Контуры и происхождение наблюдений. Ни одна запись не разрешает обучение."""
import hashlib
import json
from collections import Counter
from pathlib import Path

from tools.hybrid.fresh import kit, lev, skr, vocab
from tools.hybrid.fresh.cases import DATA
from tools.hybrid.fresh.extract import ROOT
from tools.hybrid.fresh.lev_cases import CASES
from tools.hybrid.fresh.screening import signature
from tools.hybrid.fresh.volume import VIEW

EDITION = 'gf783-observation-v1'
OUT = ROOT / 'passports'
FILES = ('given', 'blind', 'truth')


def verify(path, expected):
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if sha != expected:
        raise ValueError(f'Не совпадает редакция {path.name}')
    return sha


def mm(v):
    return round(v * 1000, 5)


def scheduled(name, item):
    width, height = item['unit']
    gap, sill = item['gap'], item['sill']
    role = 'window' if name.startswith('W') else 'door'
    if (sill is None) != (role == vocab.DOOR) or (item['leaf'] is None) != (role == vocab.WINDOW):
        raise ValueError('Не совпадает тип блока и ведомости')
    origin = dict(offset='plan_axis' if gap is None else 'plan_gap',
                  width='schedule_unit' if gap is None else 'plan_gap',
                  sill='schedule' if sill is not None else 'unknown', height='schedule_unit')
    flags = ['threshold_unknown'] if sill is None else []
    if gap is not None and gap != width:
        flags.append('gap_differs_from_unit')
    if gap is None:
        flags.append('no_plan_gap')
    if role == vocab.DOOR and gap is None:
        flags.append('approximate_width')
    return dict(id=name, side=item['side'], level=0, origin=origin, flags=flags,
                kind='glazed_door' if name in ('D02', 'D102') else role,
                offset=item['centre'], width=gap if gap is not None else width,
                height=height, sill=sill, assumed_sill=0 if sill is None else None,
                unit=item['unit'], leaf=item['leaf'], gap=gap,
                locator=dict(plan=3, schedule=item['page'], at_pt=item['at_pt']))


def swedish(item):
    a, b = item['gap']
    frame = list(map(mm, item['frame']))
    page = skr.VIEWS[item['wall']][0]+1
    section = list(map(mm, item['section'])) if 'section' in item else None
    return dict(id=item['id'], side=item['wall'], level=item['level'], kind=item['kind'],
                offset=mm((a+b)/2), width=mm(b-a), sill=frame[2], height=mm(
                    item['frame'][3]-item['frame'][2]), frame=frame, section=section,
                origin=dict(offset='plan_gap', width='plan_gap', sill='frame', height='frame'),
                frame_minus_section=None if not section else
                [round(frame[2+i]-section[i], 4) for i in range(2)],
                flags=item['flags'], frame_minus_plan=[item['center_mm'], item['width_mm']],
                locator=dict(plan=item['level']+1, facades=page, section=1 if section else None))


def ifc(item, pitch):
    role = 'window' if item['kind'] == vocab.GLASS else 'door'
    outline = item['profile']['outline']
    xmin, xmax = min(x for x, _ in outline), max(x for x, _ in outline)
    zmin, zmax = min(z for _, z in outline), max(z for _, z in outline)
    if abs(mm(xmax-xmin-item['width'])) > .1 or abs(mm(zmax-zmin-item['height'])) > .1:
        raise ValueError('Профиль не совпадает с габаритом')
    sign = -1 if item['side'] in ('W', 'N') else 1
    contour = [[mm(item['offset']+sign*(x-(xmin+xmax)/2)), mm(z-pitch*item['level'])]
               for x, z in outline]
    return dict(id=item['id'], side=item['side'], level=item['level'], offset=mm(item['offset']),
                width=mm(xmax-xmin), height=mm(zmax-zmin), sill=mm(zmin-pitch*item['level']),
                kind='glazed_door' if item['id'] == 31079 else role,
                origin=dict.fromkeys(('offset', 'width', 'sill', 'height'), 'ifc_cut'),
                locator=dict(wall=item['wall'], void=item['cut'], fill=item['id']),
                flags=item['flags'], rooms=item['rooms'], contour=contour,
                rectangular=item['profile']['rectangular'])


def card(deck, docs, hashes):
    keys = [k for k, v in docs.items() if v['hashes'] == hashes]
    if len(keys) != 1 or keys[0] not in deck['cards']:
        raise ValueError('Не установлена привязка просмотра')
    k = keys[0]
    if signature([deck['version'], docs[k], deck['cards'][k]]) != k:
        raise ValueError('Изменились карточка либо документы')
    return k


def is_target(block, glazed):
    return block['kind'] == vocab.WINDOW or (glazed and block['kind'] == 'glazed_door')


def compare_truth(blocks, answers, glazed):
    targets = {b['id']: b for b in blocks if is_target(b, glazed)}
    if len(answers) != len(targets) or {a['id'] for a in answers} != targets.keys():
        raise ValueError('Потеря или дубль целей')
    for a in answers:
        b = targets[a['id']]
        if a['kind'] != vocab.WINDOW or any(a[k] != b[k] for k in ('level', 'side')):
            raise ValueError('Изменены тип или адрес')
        for k in ('offset', 'width', 'height', 'sill'):
            expected = b['assumed_sill'] if b[k] is None else b[k]
            if abs(mm(a[k])-expected) > .1:
                raise ValueError(f'Изменён размер {k} у {b["id"]}')
        if 'contour' in b and [[mm(x), mm(z)] for x, z in a['contour']] != b['contour']:
            raise ValueError('Изменился профиль выреза')
        if vocab.FRAME_FIELD in b and list(map(mm, a['frame'])) != b['frame']:
            raise ValueError('Изменилась рама')


def shell(rows):
    address = {}
    for row in rows:
        fields = {'level', 'side', 'length', 'pitch', 'edge', 'peak'}
        key = (row['level'], row['side'])
        if key in address or row.keys() != fields | {'doors', 'windows'}:
            raise ValueError('Дубль ряда или неизвестные данные')
        address[key] = {k: row[k] for k in fields}
    return address


def consistent_shells(a, b):
    if not a or shell(a) != shell(b):
        raise ValueError('Несогласованный состав стен')


def check_inputs(rows, blocks, glazed, blind):
    shell(rows)
    expected = Counter()
    seen = Counter()
    for b in blocks:
        target = is_target(b, glazed)
        if not (target and blind):
            kind = 'window' if target else b['kind']
            expected[b['level'], b['side'], b['offset'], b['width'], kind] += 1
    for row in rows:
        for key in ('windows', 'doors'):
            fields = {'offset', 'width'}
            if key == 'doors':
                fields.add('role')
            for item in row[key]:
                if item.keys() != fields:
                    raise ValueError('Нарушена схема входа')
                loc = (row['level'], row['side'], mm(item['offset']), mm(item['width']))
                seen[(*loc, item.get('role', 'window'))] += 1
    if seen != expected:
        raise ValueError('Расхождение с планом')


def variants(path, blocks):
    result = {}
    for glazed in (False, True):
        base = path.with_name(path.name+'-glazed') if glazed else path
        raw = {k: (base/(k+'.json')).read_bytes() for k in FILES}
        compare_truth(blocks, json.loads(raw['truth']), glazed)
        consistent_shells(json.loads(raw['given']), json.loads(raw['blind']))
        consistent_shells(json.loads(raw['given']), read(path/'given.json'))
        for k in ['blind', 'given']:
            check_inputs(json.loads(raw[k]), blocks, glazed, k == vocab.BLIND)
        targets = [b['id'] for b in blocks if is_target(b, glazed)]
        hashes = {k: hashlib.sha256(v).hexdigest() for k, v in raw.items()}
        if base.name == 'kit':
            spaces = read(base/'spaces.json')
            if spaces != read(VIEW/'kit.json')['rooms']:
                raise ValueError('Изменились комнаты')
            hashes['spaces'] = hashlib.sha256((base/'spaces.json').read_bytes()).hexdigest()
        assumed = [b['id'] for b in blocks if b['id'] in targets and b['sill'] is None]
        disputed = [b['id'] for b in blocks if b['id'] in targets and 'section' in b['flags']]
        result[base.name] = dict(targets=targets, hashes=hashes, assumed_sill=assumed,
                                 section_dispute=disputed)
    return result


def read(path):
    return json.loads(path.read_bytes())


def prepare():
    kit_data = read(VIEW/'kit.json')
    paths = dict(ifc=verify(kit.PATH, kit.SHA))
    blocks = [ifc(b, kit_data['pitch']) for b in kit_data['boxes'] if b['side']]
    yield DATA/'kit', kit_data, paths, blocks
    hashes = {k: verify(skr.DIR/(k+'.pdf'), v) for k, v in skr.SHA.items()}
    blocks = [swedish(o) for o in read(skr.DIR/'observations.json')]
    yield DATA/'skr', read(VIEW/'skr.json'), hashes, blocks
    observations = read(lev.DIR/'observations.json')
    for house in read(VIEW/'lev.json'):
        number = house['id'][-1]
        sha = verify(lev.DIR/f'house{number}.pdf', lev.SHA[int(number)])
        obs = observations[number]
        if house['sha256'] != sha or obs['sha256'] != sha:
            raise ValueError('Перепутаны версии ведомости')
        blocks = [scheduled(k, o) for k, o in obs['openings'].items()]
        yield CASES/house['id'], house, dict(pdf=sha), blocks


def record(path, house, hashes, blocks):
    if len({b['id'] for b in blocks}) != len(blocks):
        raise ValueError('Дубль проёма')
    key = None
    if path.name != 'kit':
        key = card(read(VIEW/'screening.json'), read(VIEW/'documents.json'), hashes)
    if house.get('sha256') and house['sha256'] not in hashes.values():
        raise ValueError('Не совпал первичный документ')
    return dict(edition=EDITION, project=path.name, family=house['family_id'],
                source=house['source'], stratum=house['stratum'], sha256=hashes,
                unit='mm', x='centre_from_left_outside', z='above_local_floor',
                uncertainty_mm=None, scope='technical_only', screen=key,
                admission='manual', train=False, openings=blocks, tasks=variants(path, blocks))


def main():
    OUT.mkdir(exist_ok=True)
    index = {}
    for prepared in prepare():
        item = record(*prepared)
        name = item['project']
        index[name] = {k: item[k] for k in ('family', 'screen', 'scope', 'train', 'sha256')}
        shapes = item['openings']
        index[name].update(count=len(shapes),
                           kinds=Counter(b['kind'] for b in shapes),
                           widths=Counter(b['origin']['width'] for b in shapes),
                           flags=Counter(flag for b in shapes for flag in b['flags']))
        text = json.dumps(item, indent=2, allow_nan=False)
        payload = (text+'\n').encode()
        index[name]['version'] = hashlib.sha256(payload).hexdigest()
        (OUT/f'{name}.json').write_bytes(payload)
        print(name, len(shapes), index[name]['kinds'])
    index_file = Path('docs/hybrid/passports.json')
    report = dict(edition=EDITION, projects=index,
                  deck=hashlib.sha256((VIEW/'screening.json').read_bytes()).hexdigest(),
                  docs=hashlib.sha256((VIEW/'documents.json').read_bytes()).hexdigest())
    index_file.write_text(json.dumps(report, indent=2)+'\n')


if __name__ == '__main__':
    main()
