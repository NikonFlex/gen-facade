"""Локальный лист сверки F9c. Геометрия и кредиты хранятся рядом с IFC."""
import html
import json
from pathlib import Path
from string import Template

import shapely

from tools.hybrid.fresh import vocab
from tools.hybrid.fresh.od_audit import packets
from tools.hybrid.fresh.od_mesh import DIR, projects

TEMPLATE = Path(__file__).with_name('od_diagram.html')


def frame(regions):
    left, low, right, high = shapely.total_bounds(regions)
    margin = .04 * max(right-left, high-low)
    return left-margin, -high-margin, right-left+2*margin, high-low+2*margin


def outline(region):
    pieces = []
    for p in shapely.get_parts(region):
        if not isinstance(p, shapely.Polygon):
            continue
        for line in (p.exterior, *p.interiors):
            pieces.append('M' + ' '.join(f'{x:.5f},{-y:.5f}' for x, y in line.coords) + 'Z')
    return ''.join(pieces)


def path(shape, kind, hint=''):
    label = f'<title>{html.escape(hint)}</title>' if hint else ''
    return f'<path class="{kind}" d="{outline(shape)}">{label}</path>'


def category(keys, selected):
    kinds = {selected.get(str(k)) for k in keys}
    if 'IfcWindow' in kinds:
        return 'window'
    if 'IfcDoor' in kinds:
        return 'door'
    return 'other'


def evidence(rows):
    dots = []
    for r in rows:
        x, z = r['point']
        kind = 'hole' if r['middle_clear'] else 'solid'
        desc = 'Просвет' if kind == 'hole' else 'Материал стены'
        if 'gap_mm' in r:
            desc += f" · промежуток {r['gap_mm']:g} мм"
        dots.append(f'<circle cx="{x}" cy="{-z}" r=".023" class="{kind}">'
                    f'<title>{desc}</title></circle>')
    return '<g class="rays">' + ''.join(dots) + '</g>'


def svg(view, body):
    bounds = ' '.join(map(str, view))
    return f'<svg viewBox="{bounds}" fill-rule="evenodd">{body}</svg>'


def panels(host, source):
    voids, links, rays = source
    layers = voids['walls'][host]
    selected = voids['selected']
    boxes = {c['id']: shapely.box(*(c['bounds'][i] for i in (0, 2, 3, 5)))
             for c in links['cuts'] if str(c['host']) == host}
    view = frame([*boxes.values(), *(shapely.from_wkt(v['full_wkt']) for v in layers)])
    raw = ''.join(path(b, category([k], selected), f'Вырез {k}') for k, b in boxes.items())
    windows = [c for c in links['cuts'] if c['id'] in boxes
               and category([c['id']], selected) == vocab.WINDOW]
    measures = len(windows), len(packets(windows, .001))
    figures = []
    for layer in layers:
        before = path(shapely.from_wkt(layer['full_wkt']), 'wall')
        after = path(shapely.from_wkt(layer['material_wkt']), 'wall')
        regions = layer['components']
        for part in regions:
            kind = category(part['cuts'], selected)
            after += path(shapely.from_wkt(part['shape']), kind, str(part['cuts']))
        if layer['fraction'] == .5:
            after += evidence(rays['walls'].get(host, []))
        count = sum(category(p['cuts'], selected) == vocab.WINDOW for p in regions)
        figures.append(pair(svg(view, before+raw), svg(view, after), measures, count))
    return ''.join(figures)


def pair(left, right, measures, count):
    n, groups = measures
    return (f'<article hidden><figure><figcaption>Оконных блоков {n} · групп {groups}</figcaption>'
            f'{left}</figure><figure><figcaption>Полостей с окнами в сечении {count}'
            f'</figcaption>{right}</figure></article>')


def render(record):
    base = DIR / record['id']
    source = [json.loads(base.with_suffix(f'.{s}.json').read_text())
              for s in ('voids', 'links', 'rays')]
    if any(v['source'] != record['sha256'] for v in source):
        raise ValueError('Другая редакция модели')
    hosts = list(source[0]['walls'])
    hosts.sort(key=lambda k: len(source[2]['walls'].get(k, [])), reverse=True)
    options = ''.join(f'<option>Стена {int(k)}</option>' for k in hosts)
    content = ''.join(panels(k, source) for k in hosts)
    title = html.escape(record['id'].replace('_', ' '))
    text = Template(TEMPLATE.read_text()).substitute(title=title,
                                                    source=html.escape(record['source']),
                                                    options=options, panels=content)
    base.with_suffix('.html').write_text(text)
    print(record['id'], len(hosts), len(text))


if __name__ == '__main__':
    for record in projects():
        render(record)
