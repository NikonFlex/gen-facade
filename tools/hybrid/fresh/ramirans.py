"""F24. Технический разбор рис. 10 Muñiz, Mosquera, Corral (CSIC, 2022), CC BY 4.0."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path

import numpy
from PIL import Image

from tools.hybrid.fresh import vocab

DIR = Path('tmp/hybrid/fresh/csic')
DOC = Path('docs/hybrid')
STRIPS = {
    # Штрихи между модулями и отдельная полоса для проверки заполнения.
    'top': (19, 25, 5, 19, 25),
    'bottom': (201, 208, 6, 201, 208),
    'left': (129, 146, 12, 137, 143),
    'right': (1258, 1275, 12, 1261, 1267),
}


def original():
    import pymupdf

    with (DOC/'csic.tsv').open() as stream:
        record, = (r for r in csv.DictReader(stream, delimiter='\t') if r['id'] == '6118')
    path = DIR/'6118.pdf'
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if record['pdf_license'] != 'CC-BY-4.0' or actual != record['sha256']:
        raise ValueError('Неизвестный исходник')
    with pymupdf.open(path) as doc:
        page = doc[7]
        item, = (x for x in page.get_images() if x[2:4] == (1464, 715))
        raw = doc.extract_image(item[0])['image']
        rect, = page.get_image_rects(item[0])
    image = numpy.array(Image.open(io.BytesIO(raw)).convert('RGB'), dtype=numpy.int16)
    ratio = (rect.width/1464)/(rect.height/715)
    return dict(source=record, jpeg=hashlib.sha256(raw).hexdigest(),
                figure=10, pixel_aspect=ratio), image


def lines(stripe, required, gap):
    spans = []
    for i in numpy.flatnonzero(stripe.sum(axis=0) >= required).tolist():
        if spans and i-spans[-1][1] <= gap+1:
            spans[-1][1] = i
        else:
            spans.append([i, i])
    return [(left+right)/2 for left, right in spans]


def check_grid(nodes, tolerance):
    if len(nodes) < 3 or any(a >= b for a, b in zip(nodes[:-1], nodes[1:], strict=True)):
        raise ValueError('Нужны оси по порядку')
    step = (nodes[-1]-nodes[0])/(len(nodes)-1)
    delta = [v-nodes[0]-i*step for i, v in enumerate(nodes)]
    if max(map(abs, delta)) > tolerance:
        raise ValueError('Нерегулярный шаг или пропуск')
    return dict(axes=nodes, step=round(step, 4), residual=round(max(map(abs, delta)), 4))


def compare(plan, section):
    if len(section) != 2*len(plan)-1:
        raise ValueError('Разная кратность элементов на плане и разрезе')
    delta = [a-b for a, b in zip(section[::2], plan, strict=True)]
    if max(map(abs, delta)) > 5:
        raise ValueError('Нарушена общая привязка листа')
    return dict(delta=delta, maximum=max(map(abs, delta)))


def chains(kinds):
    gaps = []
    for i, name in enumerate(kinds, 1):
        if name != 'gap':
            continue
        if gaps and gaps[-1][1] == i-1:
            gaps[-1][1] = i
        else:
            gaps.append([i, i])
    return gaps


def classify(rgb, axes, chroma):
    red, green, blue = rgb.astype(float).transpose(2, 0, 1)
    warm = (red > 160) & (green > 100) & (blue < 150) & (red-blue > chroma)
    covers = []
    for a, b in zip(axes[:-1], axes[1:], strict=True):
        margin = .22*(b-a)
        mid = warm[:, math.ceil(a+margin):math.floor(b-margin)]
        if not mid.size:
            raise ValueError('Пустая область проверки')
        covers.append(float(mid.mean()))
    types = ['panel' if v > .5 else 'gap' if v < .05 else 'unknown' for v in covers]
    return dict(types=types, fraction=[round(v, 4) for v in covers], chains=chains(types))


def dimensions(nx, ny, step, nominal):
    area = nx*ny*step**2
    return dict(axis_area=round(area, 5), x_m=round(nx*step, 4), y_m=round(ny*step, 4),
                implied_step=round(math.sqrt(nominal/(nx*ny)), 5), default_step=step,
                nominal=nominal)


def measure(rgb, ink, chroma, strips=STRIPS):
    result = {}
    dark = rgb.mean(axis=2) < ink
    bars = lines(dark[333:342], 7, 8)
    for name, (a, b, count, lo, hi) in strips.items():
        x = name in (vocab.TOP_EDGE, 'bottom')
        band = dark[a:b] if x else dark[:220, a:b].T
        color = rgb[lo:hi] if x else rgb[:220, lo:hi].transpose(1, 0, 2)
        axes = lines(band, count, 8)
        result[name] = dict(**check_grid(axes, 4), **classify(color, axes, chroma))
        if x:
            result[name]['section'] = compare(axes, bars)
    if len(result['left']['axes']) != len(result['right']['axes']):
        raise ValueError('Разные торцы')
    z = [v for v in lines(dark[320:490, 145:1250].T, 541, 0) if 25 <= v <= 147]
    if len(z) != 2:
        raise ValueError('Неоднозначная высота сечения')
    return dict(plan=result, beam=check_grid(bars, 4), z=[v+320 for v in z])


def sensitivity(image, original):
    series = []
    for level in (55, 90, 125, 155):
        for chroma in (60, 85, 110):
            try:
                result = measure(image, level, chroma)
            except ValueError as err:
                series.append(dict(ink=level, chroma=chroma, refused=str(err)))
                continue
            different = {s: [i+1 for i, (x, y) in enumerate(zip(r['types'], original[s]['types'],
                                                                  strict=True)) if x != y]
                         for s, r in result['plan'].items()}
            series.append(dict(ink=level, chroma=chroma, different=different))
    return series


def changes(first, second):
    return [i for i, (a, b) in enumerate(zip(first, second, strict=True), 1) if a != b]


def shifted(strip, delta):
    a, b, count, lo, hi = strip
    return a+delta, b+delta, count, lo+delta, hi+delta


def drift(image, detail):
    for name in STRIPS:
        for delta in (-3, -2, -1, 1, 2, 3):
            config = dict(STRIPS, **{name: shifted(STRIPS[name], delta)})
            item = dict(wall=name, shift=delta)
            try:
                row = measure(image, 90, 85, config)['plan'][name]
                old = detail['plan'][name]
                item['changed'] = changes(old['types'], row['types'])
                item['unknown'] = row['types'].count('unknown')
                item['movement'] = max(abs(a-b) for a, b in zip(row['axes'], old['axes'],
                                                                  strict=True))
            except ValueError as err:
                item['refused'] = str(err)
            yield item


def translate(detail):
    for delta in (-6, -3, -1, 0, 1, 3, 6):
        axes = [x+delta for x in detail['beam']['axes']]
        try:
            distances = [compare(detail['plan'][s]['axes'], axes)['maximum']
                         for s in ('top', 'bottom')]
            yield dict(dx=delta, maximum=max(distances))
        except ValueError as err:
            yield dict(dx=delta, refused=str(err))


def main():
    source, image = original()
    detail = measure(image, 90, 85)
    plan = detail['plan']
    nx, ny = (len(plan[s]['axes'])-1 for s in ('top', 'left'))
    scale = dimensions(nx, ny, 1.24, 130)
    ratio = (detail['z'][1]-detail['z'][0])/(2*detail['beam']['step']*source['pixel_aspect'])
    report = dict(**source, **detail, scales=scale, relative_clear_height=round(ratio, 5),
                  grid_sensitivity=sensitivity(image, plan), shifts=list(drift(image, detail)),
                  registration=list(translate(detail)))
    (DOC/'ramirans.json').write_text(json.dumps(report, indent=2, ensure_ascii=False)+'\n')
    print(scale, ratio, [(k, v['chains']) for k, v in plan.items()])


if __name__ == '__main__':
    main()
