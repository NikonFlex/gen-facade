"""Врезки в кровлю. Локальные вершины имеют порядок (s, z, глубина внутрь дома)."""

from collections import defaultdict
from dataclasses import dataclass
from functools import lru_cache, partial
from itertools import pairwise

import shapely
from shapely import Polygon, box
from shapely.affinity import translate

from lume.cad.layers import Layer, polygon
from lume.cad.model import Lighting, Triangle
from lume.cad.palette import GLASS, LIGHT, METAL, shade, srgb
from lume.contracts import AttachedKind, MaterialKind, RoofKind
from lume.geometry import joinery
from lume.geometry.terrain import WallAxis

DORMERS = (AttachedKind.DORMER_GABLE, AttachedKind.DORMER_SHED)
OVERHANG = 0.12
SHED_RISE = 0.2


def triangles(shape):
    pieces = shapely.constrained_delaunay_triangles(shape)
    coords = shapely.get_coordinates(shapely.orient_polygons(pieces))
    return coords.reshape(-1, 4, 2)[:, :3].tolist()


@lru_cache(maxsize=1024)
def _sections(shape):
    # Торцы и откосы одинаковы для дневного и вечернего экспорта.
    edges = []
    for part in filter(lambda g: g.area, shapely.get_parts(shapely.orient_polygons(shape))):
        for edge in (part.exterior, *part.interiors):
            edges.extend(pairwise(edge.coords))
    return triangles(shape), edges


def prism(shape, point, depth):
    rings, edges = _sections(shape)
    faces = []
    for ring in rings:
        faces.append(tuple(point(x, y, 0) for x, y in ring))
        faces.append(tuple(point(x, y, depth) for x, y in reversed(ring)))
    for start, end in edges:
        a, b = point(*start, 0), point(*end, 0)
        c, d = point(*start, depth), point(*end, depth)
        faces.extend(((a, c, d), (a, d, b)))
    return tuple(faces)


def _quad(a, b, c, d):
    return ((a, b, c), (a, c, d))


@dataclass(frozen=True)
class Folded(Layer):
    faces: tuple[Triangle, ...] = ()


def projection(faces, project):
    shapes = [Polygon([project(p) for p in face]) for face in faces]
    return shapely.union_all([s for s in shapes if s.area > 1e-9], grid_size=1e-8)


def _fold(name, kind, color, faces):
    shape = projection(faces, lambda p: p[:2])
    material = MaterialKind.TIMBER_CLADDING if kind == "cheek" else MaterialKind.METAL_PANEL
    return Folded(name, kind, shape, color, material=material, faces=faces)


def _skin(faces):
    """Замкнуть торцы листа, исключив общие рёбра между скатами."""

    def bottom(p):
        return p[0], p[1] - 0.045, p[2]

    shell = list(faces)
    edges = {}
    for tri in faces:
        shell.append(tuple(map(bottom, reversed(tri))))
        for a, b in pairwise((*tri, tri[0])):
            if (b, a) in edges:
                del edges[b, a]
            else:
                edges[a, b] = True
    for a, b in edges:
        shell.extend(_quad(a, bottom(a), bottom(b), b))
    return tuple(shell)


def cover(a, key):
    """top_z_m задаёт верх балки. Подъём зарезервирован компилятором над ней."""
    left, right = a.offset_m - 0.14, a.offset_m + a.width_m + 0.14
    mid, front = (left + right) / 2, -a.depth_m - 0.14
    z = a.top_z_m
    peak = z + 0.4
    lf, r = (left, z, front), (right, z, front)
    u, v = (left, z, 0), (right, z, 0)
    ridge = (mid, peak, 0)
    if a.roof_kind is RoofKind.GABLE:
        apex = (mid, peak, front)
        faces = _quad(lf, apex, ridge, u) + _quad(apex, r, v, ridge)
        tympanum = translate(Polygon([lf[:2], r[:2], apex[:2]]), yoff=-0.025)
        yield Layer(key + ":tympanum", "gable", tympanum, srgb(a.primary_color), a.depth_m, 0.1)
    elif a.roof_kind is RoofKind.HIP:
        tip = (mid, peak, front * 0.45)
        faces = _quad(lf, tip, ridge, u) + _quad(tip, r, v, ridge) + ((lf, r, tip),)
    else:
        faces = _quad(lf, r, (right, peak, 0), (left, peak, 0))
    yield _fold(key + ":roof", "canopy", METAL, _skin(faces))


def _point(axis, s, z, depth):
    x, y = axis.xy(s)
    return x - depth * axis.dy, y + depth * axis.dx, z


@dataclass(frozen=True)
class Slope:
    axis: WallAxis
    normal: tuple[float, float, float, float]

    def depth(self, s, z):
        x, y = self.axis.xy(s)
        nx, ny, nz, k = self.normal
        return (nx * x + ny * y + nz * z - k) / (nx * self.axis.dy - ny * self.axis.dx)

    def height(self, s, d):
        x, y, _ = _point(self.axis, s, 0, d)
        nx, ny, nz, k = self.normal
        return (k - nx * x - ny * y) / nz

    def surface(self, s, z, inset):
        p = _point(self.axis, s, z, self.depth(s, z))
        return tuple(v - inset * n for v, n in zip(p, self.normal[:3], strict=True))


def _host(axis, groups, bounds):
    left, bottom, right, top = bounds
    for normal, faces in groups:
        nx, ny, nz, _ = normal
        if (
            nz <= 0.1
            or nx * axis.dy - ny * axis.dx <= 1e-7
            or abs(nx * axis.dx + ny * axis.dy) > 1e-6
        ):
            continue
        slope = Slope(axis, normal)
        front = max(0, slope.depth((left + right) / 2, bottom))
        rear = slope.depth((left + right) / 2, top)
        slot = Polygon(
            [
                _point(slope.axis, s, 0, d)[:2]
                for s, d in box(left, front, right, rear).exterior.coords
            ]
        )
        field = shapely.union_all([Polygon([p[:2] for p in f]) for f in faces])
        if rear > front and field.buffer(1e-6).covers(slot):
            return slope
    return None


def cut_roof_faces(normal, faces, holes):
    if not holes:
        return faces
    nx, ny, nz, k = normal
    field = shapely.union_all([Polygon([p[:2] for p in f]) for f in faces])
    remainder = field.difference(shapely.union_all(holes))
    return [
        tuple((x, y, (k - nx * x - ny * y) / nz) for x, y in ring) for ring in triangles(remainder)
    ]


def _front(a, key, light, front):
    x, y, w, top = a.offset_m, a.floor_z_m, a.width_m, a.top_z_m
    mid = x + w / 2
    body = box(x, y, x + w, top)
    opening = body.buffer(-min(0.13, w / 6, (top - y) / 6), join_style="mitre")
    if a.kind is AttachedKind.DORMER_GABLE:
        body |= Polygon([(x, top), (x + w, top), (mid, top + 0.28 * w)])
    glass = opening.buffer(-min(0.06, w / 8, (top - y) / 8), join_style="mitre")
    # Убираем совпадение верхней грани щипца с наружной поверхностью кровли.
    body = body.intersection(translate(body, yoff=-0.025))
    trim = srgb(a.trim_color)
    yield Layer(key, a.kind, body - opening, srgb(a.primary_color), -front, 0.09)
    yield Layer(key + ":frame", "frame", opening - glass, trim, 0.02 - front, 0.08)
    yield Layer(key + ":glass", "glass", glass, light, -front - 0.045, 0.012, MaterialKind.GLASS)
    bar = box(mid - 0.02, y, mid + 0.02, top) & glass
    yield Layer(key + ":mullion", "mullion", bar, trim, -front, 0.05)


def _profile(a):
    x, t, w = a.offset_m, a.top_z_m, a.width_m
    left, right = x - OVERHANG, x + w + OVERHANG
    if a.kind is AttachedKind.DORMER_GABLE:
        edge = t - 0.56 * OVERHANG
        return [(left, edge), (x + w / 2, t + 0.28 * w), (right, edge)]
    return [(left, t), (right, t)]


def _dormer(a, slope, holes, light):
    key = "attached:" + a.volume_id
    left, right = a.offset_m, a.offset_m + a.width_m
    center = (left + right) / 2
    front = max(0, slope.depth(center, a.floor_z_m)) if slope else 0
    yield from _front(a, key, light, front)
    if slope is None:
        return
    top = a.top_z_m
    low = slope.height(center, front)
    back = slope.depth(center, top)
    peak = top + SHED_RISE
    shed = a.kind is AttachedKind.DORMER_SHED
    rear = slope.depth(center, peak) if shed else back
    for i, s in enumerate((left, right)):
        foot, end, head = (s, low, front), (s, top, back), (s, top, front)
        side = [(foot, end, head)]
        if shed:
            side.append((head, end, (s, peak, rear)))
        faces = tuple(tri if i else tri[::-1] for tri in side)
        yield _fold(f"{key}:cheek:{i}", "cheek", shade(srgb(a.primary_color), 0.84), faces)
    yield from _cap(a, slope, (front, rear), holes)


def _cap(a, slope, depths, holes):
    front, back = depths
    left, right = a.offset_m, a.offset_m + a.width_m
    profile = _profile(a)
    rise = SHED_RISE if a.kind is AttachedKind.DORMER_SHED else 0
    rear = [(s, z + rise, slope.depth(s, z + rise)) for s, z in profile]
    rim = [(s, z - rise * OVERHANG / (back - front), front - OVERHANG) for s, z in profile]
    faces = tuple(
        f for i in range(len(rim) - 1) for f in _quad(rim[i], rim[i + 1], rear[i + 1], rear[i])
    )
    yield _fold(f"attached:{a.volume_id}:roof", "roof", METAL, _skin(faces))
    ring = [
        (left, front),
        (right, front),
        (right, back),
        *[(s, d) for s, _, d in rear[1:-1]],
        (left, back),
    ]
    holes[slope.normal].append(Polygon([_point(slope.axis, s, 0, d)[:2] for s, d in ring]))


def _skylight(item, slope, light, holes):
    key = "decor:" + item.decor_id
    frame = polygon(item.polygon_m)
    left, b, r, t = frame.bounds
    m = (left + r) / 2
    # Вдоль ската ширина переплёта проецируется на Z с коэффициентом sin угла.
    dz = 0.06 * (1 - slope.normal[2] ** 2) ** 0.5
    pane = box(left + 0.06, b + dz, r - 0.06, t - dz)
    flashing = box(left - 0.05, b - dz, r + 0.05, t + dz) - frame
    metal = MaterialKind.METAL_PANEL
    dark = shade(METAL, 0.55)
    yield Layer(key, item.kind, flashing, METAL, 0.025, 0.025, metal)
    yield Layer(key + ":frame", "frame", frame - pane, dark, 0.06, 0.06, metal)
    # Вынос стекла по нормали смещает проекцию на плане. Вырез захватывает
    # обе кромки, от основания рамы до стекла, и остаётся под переплётом.
    inset = -0.045
    aperture = shapely.MultiPoint(
        [slope.surface(s, z, d)[:2] for s, z in pane.exterior.coords for d in (0, inset)]
    ).convex_hull
    holes[slope.normal].append(aperture)
    faces = tuple(((*a, inset), (*b, inset), (*c, inset)) for a, b, c in triangles(pane))
    yield Folded(key + ":glass", "glass", pane, light, material=MaterialKind.GLASS, faces=faces)
    yield Layer(
        key + ":mullion",
        "mullion",
        box(m - 0.02, b + dz, m + 0.02, t - dz),
        dark,
        0.06,
        0.015,
        metal,
    )


def place(layer, point):
    if isinstance(layer, Folded):
        return tuple(tuple(point(*p) for p in f) for f in layer.faces)
    return prism(layer.shape, lambda x, y, d: point(x, y, d - layer.front), layer.depth)


def _lantern(item, axis, planes, light):
    key = "decor:" + item.decor_id
    left, _, right, top = polygon(item.polygon_m).bounds
    base = top - joinery.LANTERN_RISE_M
    front = joinery.LANTERN_INSET_M
    footprint = box(left, front, right, front + joinery.LANTERN_DEPTH_M)
    outer = Polygon([_point(axis, s, 0, d)[:2] for s, d in footprint.exterior.coords])
    inner = outer.buffer(-0.065, join_style="mitre")
    groups, holes = planes
    for normal, faces in groups:
        if normal[2] != 1 or abs(normal[3] - base) > 0.001:
            continue
        if not shapely.union_all([Polygon([p[:2] for p in f]) for f in faces]).covers(outer):
            continue
        holes[normal].append(inner)
        curb = Layer(
            key, item.kind, polygon(item.polygon_m), METAL, material=MaterialKind.METAL_PANEL
        )
        pane = Layer(
            key + ":glass",
            "glass",
            box(left + 0.065, top - 0.045, right - 0.065, top - 0.025),
            light,
            material=MaterialKind.GLASS,
        )
        yield axis, curb, prism(outer - inner, lambda x, y, d: (x, y, top - d), top - base)
        yield axis, pane, prism(inner, lambda x, y, d: (x, y, top - 0.025 - d), 0.02)
        return


def _features(source, groups, holes):
    walls, details, mode = source
    axes = {w.wall_id: WallAxis.along(w) for w in walls}
    light = GLASS if mode is Lighting.DAY else LIGHT
    dormers = (a for a in details.attached_volumes if a.kind in DORMERS)
    for a in dormers:
        axis = axes[a.wall_id]
        bounds = (
            a.offset_m,
            a.floor_z_m,
            a.offset_m + a.width_m,
            max(z for _, z in _profile(a))
            + (SHED_RISE if a.kind is AttachedKind.DORMER_SHED else 0),
        )
        slope = _host(axis, groups, bounds)
        point = partial(_point, axis)
        for layer in _dormer(a, slope, holes, light):
            yield axis, layer, place(layer, point)
    for item in details.decor_placements:
        if item.catalog_item_id == 132:
            yield from _lantern(item, axes[item.wall_id], (groups, holes), light)
        if item.catalog_item_id == 124:
            axis = axes[item.wall_id]
            slope = _host(axis, groups, polygon(item.polygon_m).bounds)
            if slope:
                for layer in _skylight(item, slope, light, holes):
                    yield axis, layer, place(layer, slope.surface)


def assembly(source, groups):
    holes = defaultdict(list)
    parts = list(_features(source, groups, holes)) if source[1] else []
    return [(n, cut_roof_faces(n, f, holes[n])) for n, f in groups], parts
