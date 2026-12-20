"""F9. Четыре обзорных проекции IFC с буфером глубины. Локальный просмотр."""
import json

import numpy

from tools.hybrid.fresh.od_mesh import DIR, projects

COLORS = {'IfcWindow': (64, 130, 151), 'IfcDoor': (150, 100, 65), 'IfcPlate': (128, 163, 165),
          'IfcMember': (118, 131, 135), 'IfcRoof': (95, 106, 122), 'IfcSlab': (174, 178, 181),
          'IfcRailing': (119, 124, 114), 'IfcBeam': (167, 146, 117)}


def cameras():
    for x, y in [(1, 0), (0, 1), (-1, 0), (0, -1)]:
        yield numpy.array([[x, y, 0], [0, 0, 1], [-y, x, 0]], dtype='f')


def projected(points, camera):
    return points @ camera.T


def load(record):
    with numpy.load((DIR / record['id']).with_suffix('.npz')) as file:
        if str(file['source']) != record['sha256']:
            raise ValueError('Неверная сетка')
        return dict(file)


def prepare(data):
    points = data['points']
    lo, hi = points.min(axis=0), points.max(axis=0)
    colors = [COLORS.get(k, (236, 229, 212)) for k in data['kinds']]
    values = numpy.repeat(colors, numpy.diff(data['offsets']), axis=0)
    center = (hi + lo) / 2
    vertices = numpy.column_stack([points - center, values / 255.])
    return vertices, hi - lo


def bounds(positions, size):
    low = numpy.ceil(positions[:, :, :2].min(axis=1)).astype(int)
    high = numpy.floor(positions[:, :, :2].max(axis=1)).astype(int)
    if numpy.any(low < 0) or numpy.any(high >= size):
        raise ValueError('Кадр обрезал геометрию')
    span = numpy.maximum(0, high - low + 1)
    return low, span[:, 0], span.prod(axis=1)


def samples(boxes, indices):
    low, widths, counts = boxes
    sizes = counts[indices]
    tri = numpy.repeat(indices, sizes)
    local = numpy.arange(len(tri)) - numpy.repeat(sizes.cumsum() - sizes, sizes)
    dy, dx = numpy.divmod(local, widths[tri])
    return tri, low[tri, 0] + dx, low[tri, 1] + dy


def fragments(positions, surface, pixels):
    tri, x, y = pixels
    u, v, normal = surface
    ax, ay, az = positions[tri, 0].T
    dx, dy = x - ax, y - ay
    weight_b = (dx * v[tri, 1] - dy * v[tri, 0]) / normal[tri, 2]
    weight_c = (dy * u[tri, 0] - dx * u[tri, 1]) / normal[tri, 2]
    inside = (weight_b >= -1e-8) & (weight_c >= -1e-8) & (weight_b + weight_c <= 1 + 1e-8)
    z = az + weight_b * u[tri, 2] + weight_c * v[tri, 2]
    return tri[inside], x[inside], y[inside], z[inside]


def shade(normal, colors):
    lengths = numpy.linalg.norm(normal, axis=1)
    unit = normal * (numpy.sign(normal[:, 2]) / numpy.maximum(lengths, 1e-12))[:, None]
    light = numpy.maximum(unit @ [-.43, .75, .5], 0.)
    tone = .64 + .35 * light + .15 * unit[:, 2]
    return numpy.clip(255 * colors * tone[:, None], 0, 255).astype('uint8')


def raster(positions, colors, size):
    boxes = bounds(positions, size)
    counts = boxes[2]
    u = positions[:, 1] - positions[:, 0]
    v = positions[:, 2] - positions[:, 0]
    normal = numpy.cross(u, v)
    ids = numpy.flatnonzero((counts > 0) & (abs(normal[:, 2]) > 1e-10))
    depth = numpy.full(size[::-1], numpy.inf)
    pixels = numpy.full((*size[::-1], 3), 247, dtype='uint8')
    colors = shade(normal, colors)
    cumulative = counts[ids].cumsum()
    start = 0
    while start < len(ids):
        end = numpy.searchsorted(cumulative, cumulative[start] + 240000)
        cells = samples(boxes, ids[start:end])
        t, x, y, z = fragments(positions, (u, v, normal), cells)
        numpy.minimum.at(depth, (y, x), z)
        visible = z == depth[y, x]
        pixels[y[visible], x[visible]] = colors[t[visible]]
        start = end
    return pixels[::-1]


def render(data, path):
    from PIL import Image

    vertices, span = prepare(data)
    w, h = 800, 450
    scale = .95 * min(w / max(span[:2]), h / span[2])
    sheet = numpy.empty((2 * h, 2 * w, 3), dtype='uint8')
    faces = data['faces']
    for i, camera in enumerate(cameras()):
        projection = projected(vertices[:, :3], camera)
        projection = projection * scale + [(w - 1) / 2, (h - 1) / 2, 0.]
        view = raster(projection[faces], vertices[faces[:, 0], 3:], (w, h))
        y, x = divmod(i, 2)
        sheet[y * h:(y + 1) * h, x * w:(x + 1) * w] = view
    Image.fromarray(sheet).save(path)
    return span.round(3).tolist()


def components(low, high, gap):
    # Группировка по XY, чтобы не разделять этажи даже при неполном наборе стен.
    intersects = (low[:, None, :2] <= high[None, :, :2] + gap).all(axis=2)
    adjacency = intersects & intersects.T
    result, unseen = [], set(range(len(low)))
    while unseen:
        group, pending = set(), {min(unseen)}
        while pending:
            i = pending.pop()
            group.add(i)
            unseen.remove(i)
            pending.update(set(numpy.flatnonzero(adjacency[i]).tolist()) & unseen)
        result.append(sorted(group))
    return sorted(result, key=len, reverse=True)


def bearing(outlines):
    import shapely

    vectors = []
    for xy in outlines:
        rect = shapely.minimum_rotated_rectangle(shapely.MultiPoint(xy))
        if not isinstance(rect, shapely.Polygon):
            continue
        edges = numpy.diff(numpy.asarray(rect.exterior.coords), axis=0)
        edge = edges[numpy.linalg.norm(edges, axis=1).argmax()]
        # Оси вдоль и поперёк здания эквивалентны с точностью до четверти оборота.
        vectors.append(numpy.linalg.norm(edge) * numpy.exp(4j * numpy.arctan2(edge[1], edge[0])))
    return float(numpy.angle(sum(vectors)) / 4)


def cluster(data):
    points, offsets = data['points'], data['offsets']
    walls = numpy.flatnonzero(numpy.char.startswith(data['kinds'], 'IfcWall'))
    low = numpy.minimum.reduceat(points, offsets[:-1], axis=0)
    high = numpy.maximum.reduceat(points, offsets[:-1], axis=0)
    groups = components(low[walls], high[walls], .5)
    main = walls[groups[0]]
    angle = bearing([points[offsets[i]:offsets[i+1], :2] for i in main])
    return main, dict(counts=list(map(len, groups)), bearing=angle,
                      wall_ids=data['ids'][main].tolist())


def focus(data, margin):
    main, _ = cluster(data)
    points, offsets = data['points'], data['offsets']
    low = numpy.minimum.reduceat(points, offsets[:-1], axis=0)
    high = numpy.maximum.reduceat(points, offsets[:-1], axis=0)
    near = low[main].min(axis=0) - margin
    far = high[main].max(axis=0) + margin
    mask = ((high >= near) & (low <= far)).all(axis=1)
    return selected(data, mask)


def orient(data, angle):
    c, s = numpy.cos(angle), numpy.sin(angle)
    return dict(data, points=data['points'] @ [[c, -s, 0], [s, c, 0], [0, 0, 1]])


def selected(data, mask):
    kinds, points, offsets = data['kinds'], data['points'], data['offsets']
    omitted = {}
    for kind, i in zip(kinds[~mask], data['ids'][~mask], strict=True):
        omitted.setdefault(str(kind), []).append(int(i))
    keep = numpy.repeat(mask, numpy.diff(offsets))
    triangles = data['faces']
    selected = keep[triangles].all(axis=1)
    ids = numpy.cumsum(keep) - 1
    reduced = dict(points=points[keep], faces=ids[triangles[selected]],
                   offsets=numpy.r_[0, numpy.cumsum(numpy.diff(offsets)[mask])],
                   kinds=kinds[mask], ids=data['ids'][mask])
    return reduced, omitted


def process(record):
    data = load(record)
    path = DIR / record['id']
    span = render(data, path.with_suffix('.png'))
    nearby, omitted = focus(data, 3.)
    _, info = cluster(data)
    nearby = orient(nearby, info['bearing'])
    cropped = render(nearby, path.with_suffix('.focus.png'))
    core, proxies = selected(nearby, nearby['kinds'] != 'IfcBuildingElementProxy')
    span_core = render(core, path.with_suffix('.core.png'))
    meta = dict(span=span, focused=cropped, core=span_core, omitted=omitted, proxies=proxies,
                cluster=info)
    path.with_suffix('.focus.json').write_text(json.dumps(meta))
    credit = dict(credit='OpeningDesign and the complete project team',
                  changes='Orthographic IFC projections, focus and proxy exclusion, false colors',
                  source=record['source'], license='https://creativecommons.org/licenses/by-sa/4.0/')
    path.with_suffix('.credit.json').write_text(json.dumps(credit, indent=2))
    print(record['id'], span, cropped, {k: len(v) for k, v in omitted.items()}, flush=True)


if __name__ == '__main__':
    for record in projects():
        process(record)
