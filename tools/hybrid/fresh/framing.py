"""Полуавтоматические измерения каркаса. Ручная привязка на листе высотой 1100."""
import hashlib
import json

import numpy

from tools.hybrid.fresh.extract import ROOT

SOURCES = ROOT / 'sources'
DIGEST = {8: '37a158d738950b857862e4e9644f1d23fa3331cb4d42ee876d968a39896c74b0',
          16: 'e636e54a5b2b8a7967ac0364d45f64c6b6dae5f8a1316160947f403bfd2f4050',
          20: '17f988839cad9e6e7d65639ff9901b67febd09dc83dd3082ddab868bda5d00a7'}
# Код, лист, горизонтальная база 96″ (192″ на длинной стене), отметка пола,
# (левая, верх, правая, низ), подпись R.O., размер из перечня. Порядок снаружи.
LABELS = {
    8: [
        ('F1', 6, (267, 573), 591, (312, 324, 415, 446), (32, 38), (32, 38)),
        ('FD', 6, (267, 573), 591, (425, 324, 530, 586), (32.5, 82), (32.5, 82)),
        ('FG', 6, (267, 573), 591, (382, 234, 458, 292), (18, 24), (24, 19)),
        ('B1', 7, (256, 562), 590, (303, 323, 406, 446), (32, 38), (32, 38)),
        ('BG', 7, (256, 562), 590, (370, 233, 446, 291), (18, 24), (24, 19)),
        ('L1', 8, (269, 575), 564, (425, 297, 528, 420), (32, 38), (32, 38)),
    ],
    16: [
        ('F1', 7, (274, 580), 543, (312, 276, 389, 398), (23, 38), (32, 38)),
        ('FD', 7, (274, 580), 543, (443, 276, 547, 538), (32.5, 82), (32.5, 82)),
        ('B1', 8, (269, 575), 611, (383, 371, 460, 448), (24, 24), (24, 24)),
        *[(f'R{i}{tier}', 10, (114, 726), 637, (x, y, a, b), (32, height), (32, height))
          for i, (x, a) in enumerate([(160, 263), (273, 376), (387, 489)], 1)
          for tier, y, b, height in [('l', 384, 558, 54), ('u', 266, 343, 23)]],
    ]}


def stroke(image, guess, radius, axis):
    # axis=0 для вертикальной стойки. Единственная непрерывная полоса тёмных пикселей.
    values = (image < 170).mean(axis=axis)
    near = abs(numpy.arange(len(values)) + .5 - guess) <= radius
    indices = numpy.flatnonzero((values > (.8 if axis == 0 else .35)) & near)
    if not len(indices) or numpy.any(numpy.diff(indices) > 1):
        raise ValueError(f'Нет единственной границы {guess:.1f}, ось {axis}')
    return int(indices[0]), int(indices[-1] + 1)


def locate(image, guess, radius, axis):
    a, b = stroke(image, guess, radius, axis)
    return (a + b) / 2


def raster(page):
    import pymupdf

    matrix = pymupdf.Matrix(2550 / 468, 2550 / 468)
    pix = page.get_pixmap(matrix=matrix, clip=pymupdf.Rect(72, 72, 540, 540),
                          colorspace=pymupdf.csGRAY)
    return numpy.frombuffer(pix.samples, dtype=numpy.uint8).reshape((pix.height, pix.width))


def pixel(x):
    return (x - 100) * 2550 / 650


def limits(image, hints):
    x, y, a, b = hints
    vertical = image[round(pixel(y + 3)):round(pixel(b - 3)), :]
    horizontal = image[:, round(pixel(x + 3)):round(pixel(a - 3))]
    bands = [stroke(vertical, pixel(x), 6, 0), stroke(horizontal, pixel(y), 6, 1),
             stroke(vertical, pixel(a), 6, 0), stroke(horizontal, pixel(b), 6, 1)]
    inner = [bands[2][0] - bands[0][1], bands[3][0] - bands[1][1]]
    return [(lo + hi) / 2 for lo, hi in bands], inner


def measure(image, label):
    key, page, (left, right), floor, hints, note, bill = label
    # Горизонтальная калибровка по внешним стойкам. Нижняя линия — подошва каркаса.
    band = image[round(pixel(floor - 215)):round(pixel(floor - 8)), :]
    start = locate(band, pixel(left), 6, 0)
    end = locate(band, pixel(right), 6, 0)
    base = locate(image[:, round(start):round(end)], pixel(floor), 6, 1)
    scale = (end - start) / (192 if page == 10 else 96)
    (x, y, a, b), inner = limits(image, hints)
    actual = [(x - start) / scale, (base - b) / scale, (a - start) / scale, (base - y) / scale]
    size = ((a - x) / scale, (b - y) / scale)
    return dict(id=key, page=page, origin='framing_RO', inner_in=[d / scale for d in inner],
                bounds_in=actual, px_per_in=scale, pixels=[x, y, a, b],
                size_in=size, label=note, bill=bill, conflict=note != bill,
                differs_from_note=any(abs(p - q) > .75 for p, q in zip(size, note, strict=True)))


# Ручные ориентиры на плане каркаса. Одна и та же пара стоек R содержит два яруса.
# Ось сканирования, полоса, торцы стены, проём, обращение X, длина стены.
PLAN = {
    8: {
        'F1': (0, (554, 563), (272.3, 578.6), (317, 419.8), False, 96),
        'FD': (0, (554, 563), (272.3, 578.6), (430.2, 535.6), False, 96),
        'B1': (0, (257, 267), (272.3, 578.6), (428.2, 531.9), True, 96),
        'L1': (1, (274, 283), (256.4, 564.4), (412.9, 516), False, 96),
    },
    16: {
        'F1': (0, (704, 714), (283.8, 590), (322.4, 399.9), False, 96),
        'FD': (0, (676, 686), (283.8, 590), (453.2, 557.9), False, 96),
        'B1': (0, (104, 114), (283.8, 590), (398.5, 475.9), True, 96),
        'R1': (1, (580, 589), (103.4, 715.3), (567.5, 670.5), True, 192),
        'R2': (1, (580, 589), (103.4, 715.3), (455, 557.7), True, 192),
        'R3': (1, (580, 589), (103.4, 715.3), (342.4, 445.3), True, 192),
    }}


def plan_interval(wall, gap, length, reverse):
    values = [(x - wall[0]) * length / (wall[1] - wall[0]) for x in gap]
    return [length - x for x in reversed(values)] if reverse else values


def compare_plan(image, length, observations):
    for o in observations:
        key = o['id'][:2]
        if key not in PLAN[length]:
            o['plan'] = None
            continue
        axis, (a, b), wall, gap, reverse, span = PLAN[length][key]
        z = image if axis == 0 else image.T
        band = z[round(pixel(a)):round(pixel(b))]
        edges = [locate(band, pixel(x), 5, 0) for x in gap]
        left, right = plan_interval(list(map(pixel, wall)), edges, span, reverse)
        x, _, y, _ = o['bounds_in']
        o['plan'] = dict(id=key, gap_in=[left, right], delta_mm=round((x + y - left - right)
                         * 12.7, 2), width_delta_mm=round((y - x - right + left) * 25.4, 2))


def main():
    import pymupdf

    out = {}
    for length, labels in LABELS.items():
        path = SOURCES / f'th8x{length}.pdf'
        if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST[length]:
            raise ValueError('Неверная редакция')
        with pymupdf.open(path) as doc:
            pages = {n: raster(doc[n - 1]) for n in {item[1] for item in labels}}
            out[length] = [measure(pages[item[1]], item) for item in labels]
            compare_plan(raster(doc[3 if length == 8 else 4]), length, out[length])
        for o in out[length]:
            print(length, o['id'], [round(v, 2) for v in o['bounds_in']],
                  [round(v, 2) for v in o['size_in']], o['conflict'], o['differs_from_note'],
                  o['plan'] and o['plan']['delta_mm'])
    (ROOT / 'framing.json').write_text(json.dumps(out, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
