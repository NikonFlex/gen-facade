"""FZK Haus. Сверка IFC-границ с геометрией этажей и сборка обезличенного входа."""
import hashlib
import json
from collections import Counter

import numpy
import shapely

from tools.hybrid.fresh.extract import ROOT
from tools.hybrid.fresh.volume import VIEW

PATH = ROOT / 'sources/KIT-FZK.ifc'
SHA = '70cc8ff245fc0894201d96496c031005a5cbd7a96b22d8a1b87c5a883fb77994'
SOURCE = 'https://www.ifcwiki.org/index.php?title=KIT_IFC_Examples'
TOL = .001


def footprint(points, faces):
    p = numpy.asarray(points)
    tris = p[numpy.asarray(faces).reshape(-1, 3)]
    bottom = tris[numpy.all(abs(tris[:, :, 2] - p[:, 2].min()) < TOL, axis=1)]
    return shapely.union_all(shapely.polygons(bottom[:, :, :2]), grid_size=TOL)


def contacts(surfaces, span, axis, spaces):
    result = {}
    for normal in (surfaces[0] - .05, surfaces[1] + .05):
        probe = shapely.LineString([(x, normal) if axis == 0 else (normal, x) for x in span])
        for room, region in spaces.items():
            overlap = region.intersection(probe).length
            if overlap > TOL:
                result[room] = max(overlap, result.get(room, 0.))
    return result


def plan_input(walls, boxes, given):
    def intervals(key, kind):
        return [dict(offset=b['offset'], width=b['width']) for b in boxes
                if b['kind'] == kind and b['wall'] == key]

    return [dict(side=w['side'], level=w['level'], length=w['length'],
                 doors=intervals(w['id'], 'door'),
                 windows=intervals(w['id'], 'glass') if given else [])
            for w in walls if w['side']]


def mesh(obj, settings):
    import ifcopenshell.geom

    shape = ifcopenshell.geom.create_shape(settings, obj)
    points = numpy.reshape(shape.geometry.verts, (-1, 3)).round(6)
    return dict(points=points.tolist(), faces=list(shape.geometry.faces),
                lo=points.min(axis=0).tolist(), hi=points.max(axis=0).tolist())


def wall_data(obj, m):
    lo, hi = m['lo'], m['hi']
    axis = int(hi[0] - lo[0] < hi[1] - lo[1])
    other = 1 - axis
    # Базис FZK. Внешние грани на x=0,12 и y=0,10.
    side = None
    if abs(lo[other]) < TOL:
        side = 'SW'[axis]
    if abs(hi[other] - (10 if axis == 0 else 12)) < TOL:
        side = 'NE'[axis]
    return dict(id=obj.id(), level=m['level'], side=side, axis=axis, length=hi[axis] - lo[axis],
                surfaces=(lo[other], hi[other]), start=lo[axis], end=hi[axis])


def profile(cut, axis):
    triangles = numpy.asarray(cut['points'])[numpy.reshape(cut['faces'], (-1, 3))]
    faces = shapely.polygons(triangles[:, :, [axis, 2]])
    projection = shapely.union_all(faces[shapely.area(faces) > 1e-10], grid_size=1e-6)
    if projection.geom_type != 'Polygon' or projection.interiors:
        raise ValueError('Неодносвязный проём')
    return dict(area_m2=projection.area, rectangular=projection.equals(projection.envelope),
                outline=list(projection.exterior.coords), axis=axis)


def slice_wall(part, z):
    segments = []
    for tri in numpy.asarray(part['points'])[numpy.reshape(part['faces'], (-1, 3))]:
        hit = []
        for p, q in zip(tri, numpy.roll(tri, 1, axis=0), strict=True):
            if (p[2] < z) != (q[2] < z):
                point = p + (q - p) * (z - p[2]) / (q[2] - p[2])
                hit.append(point[:2].round(6))
        if len(hit) == 2 and not numpy.array_equal(*hit):
            segments.append(shapely.LineString(hit))
    if not segments:
        return []
    parts, cuts, dangles, bad = shapely.polygonize_full(segments)
    if any(not item.is_empty for item in (cuts, dangles, bad)):
        raise ValueError('Незамкнутое сечение стены')
    return [list(p.exterior.coords) for p in parts.geoms]


def structure(model, settings):
    walls, meshes = {}, []
    for obj in model.by_type('IfcWall') + model.by_type('IfcSlab'):
        m = mesh(obj, settings)
        m.update(id=obj.id(), level=int(m['lo'][2] >= 2.5))
        if obj.is_a('IfcWall'):
            w = wall_data(obj, m)
            m['sections'] = slice_wall(m, m['level'] * 2.7 + 1.35)
            walls[obj.id()] = w
            m['kind'] = 'outside' if w['side'] else 'inside'
        else:
            m['kind'] = 'roof' if obj.PredefinedType == 'ROOF' else 'floor'
        meshes.append(m)
    return walls, meshes


def spaces(model, settings):
    rooms, regions = [], [{}, {}]
    for obj in model.by_type('IfcSpace'):
        m = mesh(obj, settings)
        level = int(m['lo'][2] >= 2.5)
        region = footprint(m['points'], m['faces'])
        if region.is_empty or not region.is_valid:
            raise ValueError(f'Некорректный пол IfcSpace {obj.id()}')
        regions[level][obj.id()] = region
        rooms.append(dict(id=obj.id(), name=obj.LongName, level=level,
                          footprint=region.__geo_interface__))
    return rooms, regions


def assess(obj, info, extent, coverage):
    refs = {b.RelatingSpace.id() for b in obj.ProvidesBoundaries}
    flags = []
    if not refs or refs != set(coverage):
        flags.append('rooms')
    if any(abs(info['width'] - v) > TOL for v in coverage.values()):
        flags.append('partial')
    if abs(info['width'] - obj.OverallWidth) > TOL or abs(info['height'] - obj.OverallHeight) > TOL:
        flags.append('size')
    if max(abs(extent[0] - info['width']), abs(extent[1] - info['height'])) > TOL:
        flags.append('cut')
    outside = {b.InternalOrExternalBoundary for b in obj.ProvidesBoundaries}
    if outside != ({'EXTERNAL'} if info['side'] else {'INTERNAL'}):
        flags.append('external')
    info.update(rooms=sorted(refs), contact_m=coverage, flags=flags)


def opening(obj, settings, walls, regions):
    (relation,) = obj.FillsVoids
    cut = relation.RelatingOpeningElement
    (void,) = cut.VoidsElements
    w = walls[void.RelatingBuildingElement.id()]
    m = mesh(cut, settings)
    level, axis = w['level'], w['axis']
    lo, hi = numpy.array(m['lo']), numpy.array(m['hi'])
    span = lo[axis], hi[axis]
    coverage = contacts(w['surfaces'], span, axis, regions[level])
    lo[1 - axis], hi[1 - axis] = w['surfaces']
    center, size = (lo + hi) / 2, hi - lo
    offset = center[axis] - w['start']
    if w['side'] in ('N', 'W'):
        offset = w['length'] - offset
    result = dict(id=obj.id(), cut=cut.id(), wall=w['id'], level=level, side=w['side'],
                  profile=profile(m, axis),
                  offset=offset, pos=center.tolist(), size=size.tolist(), width=size[axis],
                  sill=lo[2] - 2.7 * level, height=size[2],
                  kind='glass' if obj.is_a('IfcWindow') else 'door')
    frame = mesh(obj, settings)
    dims = numpy.subtract(frame["hi"], frame["lo"])
    assess(obj, result, (dims[axis], dims[2]), coverage)
    return result


def collect():
    import ifcopenshell.geom
    import ifcopenshell.util.unit

    if hashlib.sha256(PATH.read_bytes()).hexdigest() != SHA:
        raise ValueError('Неверная версия KIT FZK')
    model = ifcopenshell.open(str(PATH))
    if ifcopenshell.util.unit.calculate_unit_scale(model) != 1.:
        raise ValueError('Требуются метры')
    settings = ifcopenshell.geom.settings()
    settings.set(settings.USE_WORLD_COORDS, True)
    walls, meshes = structure(model, settings)
    rooms, regions = spaces(model, settings)
    objects = model.by_type('IfcWindow') + model.by_type('IfcDoor')
    boxes = [opening(obj, settings, walls, regions) for obj in objects]
    return dict(id='KIT-FZK', title='FZK Haus · Германия', source=SOURCE, pitch=2.7, levels=2,
                stratum='bim_demo', family_id='KIT-FZK', sha256=SHA, origin='ifc_3d',
                walls=list(walls.values()), meshes=meshes, rooms=rooms, boxes=boxes)


def main():
    house = collect()
    VIEW.mkdir(parents=True, exist_ok=True)
    (VIEW / 'kit.json').write_text(json.dumps(house, allow_nan=False, ensure_ascii=False))
    print(len(house['rooms']), 'rooms', Counter(m['kind'] for m in house['meshes']))
    print(Counter((b['kind'], tuple(b['flags'])) for b in house['boxes']))
    for b in house['boxes']:
        print(b['id'], b['rooms'], b['contact_m'], b['flags'],
              b['profile']['rectangular'], round(b['profile']['area_m2'], 4))
    for given, name in [(True, 'given'), (False, 'blind')]:
        rows = plan_input(house['walls'], house['boxes'], given)
        (ROOT / f'kit-{name}.json').write_text(json.dumps(rows, allow_nan=False, indent=2))
        print(name, len(rows), 'rows')


if __name__ == '__main__':
    main()
