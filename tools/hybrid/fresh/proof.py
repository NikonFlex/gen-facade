"""F34. Печатный лист по проверенным телам F29, проекциям F30 и условной высоте."""
import json
from html import escape

import numpy
from defusedxml import ElementTree
from shapely import MultiPoint, union_all

from tools.hybrid.fresh import measured_check, portable, vocab
from tools.hybrid.fresh.reproduce import DOC, ROOT, digest

OUT = ROOT/'sheets'
SIDES = dict(N='Север', E='Восток', S='Юг', W='Запад')
NAMES = dict(lev2='Tasmanian Homestead', lev3='Tasmanian Cottage')
STYLE = """
text{font-family:DejaVu Sans,sans-serif;font-size:3.1px;fill:#203948}
.title{font-size:7.8px;font-weight:bold}
.name{font-size:4.2px;font-weight:bold}
.mid{text-anchor:middle}
.small{font-size:2.8px}
.label{font-size:2.9px;fill:#246257;font-weight:bold}
.rule{stroke:#adbdc0;stroke-width:.2}
"""


def text(x, y, value, style=''):
    return f'<text class="{style}" x="{x}" y="{y}">{escape(str(value))}</text>'


def outline(roof, side, size):
    pts = numpy.vstack(roof).reshape(-1, 3)
    spans = [measured_check.project(side, p, size) for p in pts]
    hull = MultiPoint(numpy.round(numpy.array(spans)*10, 4)).convex_hull
    return list(hull.exterior.coords)[:-1]


def glyph(key, item):
    a, b, c, d = [round(v/100, 4) for v in item['block']]
    if b < 0 or a >= c or b >= d:
        raise ValueError(key)
    kind = item['kind']
    fill = dict(window='#98c8cc', door='#c79972', glazed_door='#86aeab')[kind]
    xw = f'x="{a}" width="{c-a:.4f}"'
    shape = (f'<rect {xw} y="{-d}" height="{d-b:.4f}" fill="{fill}" '
             'stroke="#25465a" stroke-width=".34"/>')
    if kind == vocab.WINDOW:
        shape += (f'<rect {xw} y="-21" height="12" fill="none" stroke="#ad3b1a" '
                  'stroke-width=".47" stroke-dasharray="1.25 .65"/>')
    return f'<g id="{key}">'+shape+text((a+c)/2, 5, key, 'mid small')+'</g>'


def elevation(index, side, view, silhouette):
    span = view['datum']['length']/100
    center = 110+200*(index % 2)
    floor = 101+86*(index//2)
    points = ' '.join(f'{x},{-z}' for x, z in silhouette)
    out = text(center-94, floor-60, SIDES[side], 'name')
    out += text(center+64, floor-60, f'{span*100:.0f} мм', 'label')
    out += f'<g id="view-{side}" transform="translate({center-span/2} {floor})">'
    out += (f'<rect y="-30" width="{span}" height="30" fill="#faf6ea" '
            'stroke="#203948" stroke-width=".26"/>')
    out += f'<polygon fill="#536778" points="{points}"/>'
    out += f'<path d="M-5 0 H{span+5}" stroke="#203948" stroke-width=".28"/>'
    out += ''.join(glyph(k, item) for k, item in view['marks'].items())
    return out+'</g>'


def line(col, index, cells):
    x, y = 16+200*col, 219+6.6*index
    out = f'<path class="rule" d="M{x} {y+1.6} h187"/>'
    for pos, cell in zip([0, 21, 47, 74, 113, 139, 165], cells, strict=True):
        out += text(x+pos, y, cell, 'label' if index == 0 else '')
    return out


def table(heads):
    labels = ['Марка', 'Вид', 'Ось', 'Блок Ш × В', 'Низ', 'Верх', 'Лист']
    values = sorted(heads.values(), key=lambda o: ('NESW'.index(o['side']), o['offset']))
    rows = (len(values)+1)//2
    output = ''
    for i, o in enumerate(values):
        col, row = divmod(i, rows)
        if row == 0:
            output += line(col, 0, labels)
        sill = o['sill']
        w, h = o['unit']
        cells = [o['id'], SIDES[o['side']], o['offset'], f'{w} × {h}',
                 sill if sill is not None else '0 *', (sill or 0)+h, o['locator']['schedule']]
        output += line(col, row+1, cells)
    return output


def notes(key):
    more = ('У Homestead оси подписаны на плане. Ширина проёма условно равна ширине блока.'
            if key == 'lev2' else 'У Cottage разрывы дверей на 20 мм шире блоков. '
            'Подъём конька принят 2353 мм, в другом месте указан 2333 мм.')
    return (text(16, 275, 'Ось слева при взгляде снаружи. * Пороги приняты на уровне пола. '
                 'Дверные блоки включают фрамуги. Все размеры в мм.')
            +text(16, 281, more)
            +text(16, 288, 'Исследовательская реконструкция по рабочим листам Jiri Lev, architect. '
                  'Без отделки стен, узлов, участка и свесов. Для строительства не предназначена.',
                  'small'))


def sheet(key, views, heads, roof):
    size = measured_check.ENVELOPES[key][:2]
    result = ('<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" '
              'viewBox="0 0 420 297"><style>'+STYLE+'</style>'
              '<rect width="420" height="297" fill="white"/>')
    result += text(16, 13, 'ПРОВЕРКА ПО ЧЕРТЕЖАМ    /    783    /    ЛИСТ 0'+str(int(key[-1])-1),
                   'label')
    result += text(16, 25, NAMES[key], 'title')
    result += text(266, 15, 'Jiri Lev, architect    /    Проект WIP')
    result += text(266, 23, 'План 03    ·    Фасады 04    ·    Масштаб 1:100 на A3')
    result += '<path class="rule" d="M16 31 H403 M16 113 H403 M16 198 H403"/>'
    for index, side in enumerate(SIDES):
        result += elevation(index, side, views[side], outline(roof, side, size))
    for x, fill, label in [(16, '#98c8cc', 'Окно'), (45, '#c79972', 'Дверь'),
                           (76, '#86aeab', 'Остеклённая дверь')]:
        result += f'<rect x="{x}" y="203" width="7" height="4" fill="{fill}"/>'
        result += text(x+10, 206.2, label)
    result += ('<path d="M142 205 h11" stroke="#ad3b1a" stroke-width=".55" '
               'stroke-dasharray="1.25 .65"/>')
    result += text(157, 206.2, 'Те же оси и ширины окон при условных отметках 900 и 2100 мм')
    result += '<path d="M350 205 h50 M350 203 v4 M400 203 v4" stroke="#25465a" stroke-width=".4"/>'
    result += text(335, 206.2, '5 м')
    return result+table(heads)+notes(key)+'</svg>\n'


def project(key, info):
    path = ROOT/'measured'/(key+'.glb')
    if digest(path) != info['glb']:
        raise ValueError('Модель изменилась')
    dims = measured_check.ENVELOPES[key]
    _, pieces, heads, roof = measured_check.read_geometry(*measured_check.parse(path), dims[:2])
    measured_check.verify_roof(roof, dims)
    for (name, side), parts in pieces.items():
        mark = info['sides'][side]['marks'][name]
        bounds = numpy.array(union_all(parts).bounds)*1000
        if max(abs(bounds-mark['block'])) > .0001 or mark['kind'] != heads[name]['kind']:
            raise ValueError(name)
    svg = sheet(key, info['sides'], heads, roof)
    marks = [
        n.get("id")
        for n in ElementTree.fromstring(svg).findall(".//{*}g")
        if n.find("{*}rect") is not None and not n.get("id").startswith("view-")
    ]
    if sorted(marks) != sorted(heads):
        raise ValueError('Нарушен состав марок')
    return svg


def main():
    portable.verify(ROOT/'measured', json.loads((DOC/'measured-gallery.json').read_text()))
    views = json.loads((ROOT/'measured/facade-check.json').read_text())
    OUT.mkdir(exist_ok=True)
    for key in NAMES:
        (OUT/(key+'.svg')).write_text(project(key, views[key]))


if __name__ == '__main__':
    main()
