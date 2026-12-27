"""Ортогональные виды в метрах. U направлена вправо, глубина растёт к наблюдателю."""

from dataclasses import dataclass
from itertools import pairwise
from math import sumprod
from statistics import fmean

import shapely

from lume.cad import architecture, roof
from lume.cad.layers import Layer, texture
from lume.cad.model import Elevation, Point, eave_z
from lume.cad.palette import METAL, WALL, srgb
from lume.contracts.detailing import WallZoneRole
from lume.contracts.enums import MaterialKind
from lume.contracts.results import Wall2DRecord

type Vector = tuple[float, float]
RIGHT = ((1, 0), (0, 1), (-1, 0), (0, -1))
AXES = ("1-4", "А-Г", "4-1", "Г-А")
EPS = 1e-6


@dataclass(frozen=True)
class Wall:
    view: Elevation
    start: float
    cosine: float
    depth: float

    def u(self, s: float) -> float:
        return self.start + s * self.cosine

    @property
    def end(self) -> float:
        return self.u(self.view.record.width_m)


@dataclass(frozen=True)
class Projection:
    """Та же система координат, что у Elevation для roof.slopes, на весь силуэт."""

    right: Vector
    origin: float
    record: Wall2DRecord
    walls: tuple[Wall, ...]
    whole: bool

    def direction(self) -> Vector:
        return self.right

    def project(self, p: Point) -> Vector:
        return sumprod(p[:2], self.right) - self.origin, p[2]

    def depth(self, x, y):
        dx, dy = self.right
        return x * dy - y * dx

    def roof_edge(self, triangles, level):
        # На торцевом виде выноска кровли должна достигать наклонного ребра фронтона.
        intersections = []
        for tri in triangles:
            for a, b in pairwise((*tri, tri[0])):
                x, z = self.project(a)
                u, v = self.project(b)
                if z != v and min(z, v) <= level <= max(z, v):
                    intersections.append(x + (u - x) * (level - z) / (v - z))
        return min(intersections, default=0.0)

    def openings(self):
        # Подписи выводятся поверх всех заливок. Проверяем заслонение их центров отдельно.
        for i, wall in enumerate(self.walls):
            for h in wall.view.holes:
                left, right = wall.u(h.offset_m), wall.u(h.offset_m + h.width_m)
                x, z = (left + right) / 2, h.sill_m + h.height_m / 2
                if not any(
                    w.start < x < w.end and z <= w.view.record.height_m for w in self.walls[i + 1 :]
                ):
                    yield h, left, right


def _projection(views, right, whole):
    dx, dy = right
    values = [sumprod(v.point(s, 0)[:2], right) for v in views for s in (0, v.record.width_m)]
    origin = min(values)
    walls = []
    for view in views:
        # dot((dir_y, -dir_x), (dy, -dx)) == dot(dir, right).
        cosine = sumprod(view.direction(), right)
        if cosine > EPS:
            start = sumprod(view.point(0, 0)[:2], right) - origin
            x, y, _ = view.point(view.record.width_m / 2, 0)
            walls.append(Wall(view, start, cosine, x * dy - y * dx))
    walls.sort(key=lambda w: (w.depth, w.end - w.start))
    record = walls[-1].view.record.model_copy(update=dict(width_m=max(values) - origin))
    return Projection(right, origin, record, tuple(walls), whole)


def projections(views: list[Elevation]) -> list[Projection]:
    if len(views) <= 4:
        return [_projection([v], v.direction(), False) for v in views]
    return [_projection(views, right, True) for right in RIGHT]


def _roof_layers(frame, data):
    # Сохраняем единый контур копланарных треугольников без диагоналей триангуляции.
    groups = roof.groups(data.roof_triangles)
    for face in roof.slopes(frame, data):
        _, tris = groups[int(face.attrs["data-roof-face"])]
        yield fmean(frame.depth(x, y) for t in tris for x, y, _ in t), face
    for i, (a, b, kind) in enumerate(roof.seams(data.roof_triangles)):
        line = shapely.LineString([frame.project(a), frame.project(b)])
        if line.length > EPS:
            depth = (frame.depth(*a[:2]) + frame.depth(*b[:2])) / 2
            edge = Layer(
                f"roof:{kind}:{i}", kind, line.buffer(0.045), METAL, attrs={f"data-{kind}": "1"}
            )
            yield depth, edge


def _upper_walls(frame, data):
    # Контур первого этажа огибает низкую пристройку. Над ней остаётся часть
    # стены основного объёма в пределах того же крыла, что и скат.
    spans = {}
    for wall in data.plan.walls:
        xs = spans.setdefault(wall.wing_id, [])
        xs.extend(frame.project((p.x, p.y, 0))[0] for p in (wall.start, wall.end))
    zones = data.details.finish_zones if data.details else ()
    upper = {z.wall_id: z for z in zones if z.role is WallZoneRole.UPPER_STOREY}
    floor = min(w.eave_height_m for w in data.plan.wings)
    visible = {w.view.segment.wing_id: w.view.record for w in frame.walls}
    for wing, r in visible.items():
        xs = spans[wing]
        top = eave_z(r.wall_id, r.height_m, data.plan)
        shape = shapely.box(min(xs), floor, max(xs), max(top, floor))
        zone = upper[r.wall_id] if r.wall_id in upper else None
        material = zone.material if zone else MaterialKind.PLASTER
        color = srgb(zone.color) if zone else WALL
        grid = (zone.pitch_m, zone.orientation, zone.corner_phase_m) if zone else texture(material)
        yield Layer(
            "upper:" + r.wall_id,
            WallZoneRole.UPPER_STOREY,
            shape,
            color,
            material=material,
            grid=grid,
        )


def layers(frame, stacks, data):
    """Каждая стена рисуется целиком, вместе с непрозрачным фронтоном и деталями."""
    if frame.whole:
        yield from _upper_walls(frame, data)
    items = [(w.depth, w) for w in frame.walls]
    items.extend(_roof_layers(frame, data))
    dx, dy = frame.right
    for stack in stacks:
        p = stack.center_xy_m
        u, _ = frame.project((p.x, p.y, 0))
        width = abs(dx) * stack.width_m + abs(dy) * stack.depth_m
        for layer in architecture.chimney(stack, u, width):
            items.append((frame.depth(p.x, p.y), layer))
    for _, item in sorted(items, key=lambda pair: pair[0]):
        yield item


def joints(frame, plan):
    for left in frame.walls:
        for right in frame.walls:
            if abs(left.end - right.start) < EPS and abs(left.depth - right.depth) > EPS:
                r = right.view.record
                yield right.start, eave_z(r.wall_id, r.height_m, plan)
