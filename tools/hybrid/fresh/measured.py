"""F29. Связать паспорт каждого проёма с телами стен, листом и ведомостью."""
import json

from tools.hybrid.fresh import lev, vocab
from tools.hybrid.fresh.reproduce import DOC, ROOT, digest


def room(page, opening):
    # Ровно одна строка Room для каждой из ведомостей Cottage, шаг столбцов 40 мм.
    x, y = opening['locator']['at_pt']
    words = page.get_text('words')
    label, = (w for w in words if w[4] == 'Room' and 37 < w[1]-y < 43)
    key, = (w for w in words if abs(w[0]-x) < .1 and abs(w[1]-y) < .1)
    if key[4] != opening['id']:
        raise ValueError('Нарушена привязка ведомости')
    fields = sorted(w for w in words if x-.1 <= w[0] < x+113 and abs(w[1]-label[1]) < .1)
    name = ' '.join(w[4] for w in fields)
    if name not in {'Bedroom 1', 'Bedroom 2', 'Open plan living', 'Bathroom'}:
        raise ValueError(name)
    return name


def project(home, registered):
    import pymupdf

    key = home['id']
    src = lev.DIR/('house'+key[-1]+'.pdf')
    path = ROOT/'passports'/(key+'.json')
    item = registered[key]
    if digest(path) != item['version'] or digest(src) != item['sha256']['pdf']:
        raise ValueError(key)
    data = json.loads(path.read_text())
    if data['project'] != key or home['sha256'] != data['sha256']['pdf'] or data['train']:
        raise ValueError('Неверная версия')
    with pymupdf.open(src) as doc:
        for o in data['openings']:
            page = doc[o['locator']['schedule']-1]
            o['room_schedule'] = room(page, o) if key == 'lev3' else None
    ids = sorted(o['id'] for o in data['openings'])
    if ids != sorted(b['id'] for b in home['boxes'] if 'id' in b):
        raise ValueError('Нарушен состав заполнений')
    return dict(id=key, title=home['title'], roof=home['roof'], url=data['source'],
                walls=[b for b in home['boxes'] if b['kind'] == vocab.OUTSIDE_FACE],
                openings=data['openings'], passport=item['version'], pdf=home['sha256'])


if __name__ == '__main__':
    models = json.loads((ROOT/'viewer/lev.json').read_text())
    register = json.loads((DOC/'passports.json').read_text())['projects']
    records = [project(h, register) for h in models]
    (ROOT/'measured-input.json').write_text(json.dumps(records, indent=2)+'\n')
