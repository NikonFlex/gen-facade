"""F18b. Растровые полосы планов и синие поля стекла. Только две заданные вёрстки."""
import json
from statistics import mean

import numpy

from tools.hybrid.fresh.storefront import BASE, PLANS, SETS, source

MM = {'aug': 25.4/3, 'oct': 25.4/1.5}
VIEWS = {'aug': (0, (300, 310, 1340, 680)), 'oct': (3, (220, 560, 780, 770))}
STRIPS = {'lower': ('aug', (560, 946, 1340, 961)), 'upper': ('aug', (300, 1328, 1340, 1343)),
          'combined': ('oct', (1506, 240, 1514, 767))}


def render(page, box, scale, grey):
    import pymupdf

    mode = pymupdf.csGRAY if grey else pymupdf.csRGB
    px = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), clip=pymupdf.Rect(*box),
                         colorspace=mode)
    return numpy.frombuffer(px.samples, dtype=numpy.uint8).reshape((px.height, px.width, px.n))


def gaps(pic, scale, join):
    dark = (pic < 140).mean(axis=0) > .67
    runs = numpy.where(numpy.diff(numpy.r_[False, dark, False].astype(int)))[0].reshape(-1, 2)/scale
    posts = []
    for a, b in runs:
        if b-a < .5:
            continue
        if posts and a-posts[-1][1] <= join:
            posts[-1][1] = b
        else:
            posts.append([a, b])
    posts = [(a, b) for a, b in posts if b-a >= 5]
    return [(b, c) for (_, b), (c, _) in zip(posts[:-1], posts[1:], strict=True)]


def plan(doc, scheme, scale):
    name, box = STRIPS[scheme]
    pic = render(doc[0], box, scale, True)[:, :, 0]
    intervals = gaps(pic[::-1].T, scale, 2) if name == 'oct' else gaps(pic, scale, 5)
    return {k: [round(float(x)*MM[name], 2) for x in span]
            for k, span in zip(PLANS[scheme], intervals, strict=True)}


def layout(panes):
    tall = sorted(b for b in panes if b[3]-b[1] > 1000)
    top = sorted(b for b in panes if b[3]-b[1] <= 1000)
    if len(tall) != 8 or len(top) != 6:
        raise ValueError('Не совпал состав стёкол')
    left, right = tall[3:5]
    door = (left[0], min(left[1], right[1]), right[2], max(left[3], right[3]))
    low = tall[2:3] + [door] + tall[5:]
    return dict(zip(PLANS['combined']+SETS['transom'], tall[:2]+low+top, strict=True))


def fields(doc, name, scale):
    import cv2

    page, box = VIEWS[name]
    r, g, b = render(doc[page], box, scale, False).astype(int).transpose(2, 0, 1)
    mask = ((b-r > 90) & (g-r > 45)).astype(numpy.uint8)
    components = cv2.connectedComponentsWithStats(mask)[2][1:]
    panes = [tuple(round(float(v)*MM[name]/scale, 2) for v in (x, -y-h, x+w, -y))
             for x, y, w, h, area in components if area > 375*scale**2]
    return panes


def glass(doc, name, scale):
    panes = fields(doc, name, scale)
    return dict(panes=len(panes), boxes=layout(panes))


def align(xs, ys):
    delta = [x-y for x, y in zip(xs, ys, strict=True)]
    return [round(x-mean(delta), 2) for x in delta]


def compare(sample, ref):
    xs = [(a+c)/2 for a, _, c, _ in sample.values()]
    ys = [(ref[k][0]+ref[k][2])/2 for k in sample]
    zs = [(b+d)/2 for _, b, _, d in sample.values()]
    ws = [(ref[k][1]+ref[k][3])/2 for k in sample]
    delta = {}
    for k, dx, dz in zip(sample, align(xs, ys), align(zs, ws), strict=True):
        a, b, c, d = sample[k]
        x, y, u, v = ref[k]
        delta[k] = dict(dx=dx, dz=dz, dw=round(c-a-u+x, 2), dh=round(d-b-v+y, 2))
    return delta


def score_plan(spans, ref):
    boxes = {k: (a, 0, b, 0) for k, (a, b) in spans.items()}
    delta = compare(boxes, ref)
    return dict(spans=spans, dx={k: v['dx'] for k, v in delta.items()},
                dw={k: v['dw'] for k, v in delta.items()})


def main():
    import pymupdf

    wall = json.loads((BASE / 'wall.json').read_text())
    plans, elevations = {}, {}
    for name in VIEWS:
        with pymupdf.open(source(name+'.pdf')) as doc:
            for scale in (2, 4):
                view = glass(doc, name, scale)
                view['diff'] = compare(view['boxes'], wall['boxes'])
                elevations[f'{name}_{scale}'] = view
            for key, (date, _) in STRIPS.items():
                if date == name:
                    for scale in (4, 6):
                        plans[f'{key}_{scale}'] = score_plan(plan(doc, key, scale), wall['boxes'])
    delta = compare(elevations['oct_4']['boxes'], elevations['aug_4']['boxes'])
    result = dict(ifc=wall, plans=plans, elevations=elevations, oct_minus_aug=delta)
    (BASE / 'storefront.json').write_text(json.dumps(result, indent=2)+'\n')
    print({k: max(map(abs, v['dx'].values())) for k, v in plans.items()})
    print({k: max(abs(d['dx']) for d in v['diff'].values()) for k, v in elevations.items()})


if __name__ == '__main__':
    main()
