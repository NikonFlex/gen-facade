"""F8. Пилотная колода без авторства и отдельный указатель исходных документов."""
import hashlib
import json

from tools.hybrid.fresh import skr, vocab
from tools.hybrid.fresh.volume import VIEW

VERSION = 'gf783-screen-v1'
PREFIX = 'https://skr.se/download/18.1adb2f31199a3373631acf'
SUFFIX = '%20nybyggnad%20av%20enbostadshus.pdf'
LINKS = {
    'Планы': PREFIX + '12/1759926341294/Planritningar' + SUFFIX,
    'Фасады': PREFIX + '15/1759926341514/Fasadritningar' + SUFFIX,
    'Разрез': PREFIX + '10/1759926341153/Sektionsritning' + SUFFIX,
}


def opening(block, pitch):
    if 'observation' in block:
        left, right, bottom, top = block['observation']['frame']
        values = [(left + right) / 2, right - left, bottom + block['level'] * pitch, top - bottom]
    else:
        z = block['pos'][-1]
        height = block['size'][-1]
        width = max(block['size'][:2])
        values = [block['schedule']['centre'] / 1000, width, z - height / 2, height]
    return [*(round(x, 6) for x in values), block['kind'] == vocab.DOOR]


def crown(roof, short):
    length = roof['depth' if short else 'width']
    hip = roof.get('type') == vocab.HIP
    inset = roof['depth'] / 2 if hip or short else 0
    points = [[0., roof['eave']], [inset, roof['ridge']]]
    if not short:
        points.append([length - inset, roof['ridge']])
    return [*points, [length, roof['eave']]]


def neutral(house):
    sides = [w['id'] for w in house['walls'] if w['level'] == 0]
    if len(set(sides)) != 4 or len(sides) != 4:
        raise ValueError('Ожидались четыре стены')
    roof = house['roof']
    blocks = [v for v in house['boxes'] if 'id' in v]
    if len(set(b['id'] for b in blocks)) != len(blocks):
        raise ValueError('Дубль проёма')
    views = []
    for i, key in enumerate(sides):
        short = bool(i % 2)
        top = crown(roof, short)
        items = [opening(b, house.get('pitch')) for b in blocks if b['wall'] == key]
        views.append(dict(width=top[-1][0], crown=top, openings=sorted(items),
                          gable=short and roof.get('type') != vocab.HIP))
    if sum(len(r['openings']) for r in views) != len(blocks):
        raise ValueError('Потерян проём')
    return dict(views=views)


def sources(house):
    record = dict(title=house['title'], family=house['family_id'],
                  sides=[w['id'] for w in house['walls'] if not w['level']])
    if 'sha256' in house:
        return dict(record, author='Jiri Lev, architect', files={'Листы проекта': house['source']},
                    sheets='Листы 03 и 04, разрез и ведомости проёмов. Рабочая версия.',
                    hashes=dict(pdf=house['sha256']))
    return dict(record, author='SKR / Willers Arkitekter AB', files=LINKS, hashes=skr.SHA,
                sheets='Листы A-03…07. Учебный комплект для оформления разрешения.')


def signature(value):
    data = json.dumps(value, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(data).hexdigest()


def build():
    houses = [json.loads((VIEW / 'skr.json').read_text()),
              *json.loads((VIEW / 'lev.json').read_text())]
    deck, documents = {}, {}
    for house in houses:
        record = sources(house)
        card = neutral(house)
        key = signature([VERSION, record, card])
        if key in deck:
            raise ValueError('Повтор исходного проекта')
        deck[key], documents[key] = card, record
    return dict(version=VERSION, cards=deck), documents


if __name__ == '__main__':
    deck, index = build()
    for name, value in [('screening', deck), ('documents', index)]:
        (VIEW / f'{name}.json').write_text(json.dumps(value, ensure_ascii=False, allow_nan=False))
    for key, card in deck['cards'].items():
        print(key, [len(v['openings']) for v in card['views']])
