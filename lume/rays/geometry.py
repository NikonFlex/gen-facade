"""Пересечения в метрах. Z луча и треугольников участка в абсолютном датуме."""

from __future__ import annotations

from collections.abc import Iterable
from itertools import pairwise
from math import dist, hypot, inf, isfinite, sumprod
from typing import NamedTuple, Self

import shapely
from pydantic import Field, FiniteFloat, model_validator

from lume.contracts import NeighborMassing, Point2D, SiteIR, TreeObstacle
from lume.rays.light import (
    OUTDOOR_ULX,
    Count,
    HeightHit,
    Identifier,
    LocalShade,
    Permille,
    RayModel,
    Weight,
)

Vector = tuple[FiniteFloat, FiniteFloat, FiniteFloat]
Triangle = tuple[Vector, Vector, Vector]
EDGE_EPS = 1e-12


def _minus(a: Vector, b: Vector) -> Vector:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def _cross(a: Vector, b: Vector) -> Vector:
    x, y, z = a
    u, v, w = b
    return y * w - z * v, z * u - x * w, x * v - y * u


class SlotFrame(RayModel):
    """Точка от чистого пола и горизонтальная внешняя нормаль в XY плана."""

    slot_id: Identifier
    origin_floor_m: Vector
    outward: tuple[FiniteFloat, FiniteFloat]
    threshold_ulx: Weight
    local: LocalShade = LocalShade()

    @model_validator(mode="after")
    def check_direction(self) -> Self:
        if not hypot(*self.outward):
            raise ValueError("нулевая нормаль слота")
        return self


class ShadeMesh(RayModel):
    """Один элемент может иметь сколько угодно граней, включая общие рёбра."""

    element_id: Identifier
    triangles_floor_m: tuple[Triangle, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_faces(self) -> Self:
        for a, b, c in self.triangles_floor_m:
            if not hypot(*_cross(_minus(b, a), _minus(c, a))):
                raise ValueError("вырожденная грань")
        return self


class RayOptions(RayModel):
    """ground_abs_m задаёт фон вне триангуляции проб участка."""

    frames: tuple[SlotFrame, ...]
    meshes: tuple[ShadeMesh, ...]
    z_floor0_abs_m: FiniteFloat
    ground_abs_m: FiniteFloat
    fence_height_m: FiniteFloat = Field(ge=0)
    azimuths: Count = 24
    elevations: Count = 12
    weight_budget: Count = 100_000_000
    glass_permille: Permille = 700
    delta_ulx: Count = 1
    outdoor_ulx: Count = OUTDOOR_ULX

    @model_validator(mode="after")
    def check_resolution(self) -> Self:
        if self.azimuths * self.elevations > self.weight_budget:
            raise ValueError("больше направлений, чем единиц веса")
        return self


class Beam(NamedTuple):
    origin: Vector
    direction: Vector

    def crosses(self, triangle: Triangle) -> bool:
        """Двусторонний тест Мёллера — Трумбора, без самозатенения при t=0."""
        a, b, c = triangle
        ab, ac = _minus(b, a), _minus(c, a)
        p = _cross(self.direction, ac)
        det = sumprod(ab, p)
        if det == 0:
            return False
        offset = _minus(self.origin, a)
        q = _cross(offset, ab)
        u = sumprod(offset, p) / det
        v = sumprod(self.direction, q) / det
        return min(u, v) >= -EDGE_EPS and u + v <= 1 + EDGE_EPS and sumprod(ac, q) / det > 0

    def sees_crown(self, center: Vector, radius: float) -> bool:
        offset = _minus(center, self.origin)
        t = max(0.0, sumprod(offset, self.direction) / sumprod(self.direction, self.direction))
        return dist(offset, tuple(t * d for d in self.direction)) <= radius


def lift(point: Vector, dz: float) -> Vector:
    return point[0], point[1], point[2] + dz


class Terrain(NamedTuple):
    faces: tuple[Triangle, ...]
    ground: float

    def elevation(self, x: float, y: float) -> float:
        for a, b, c in self.faces:
            nx, ny, nz = _cross(_minus(b, a), _minus(c, a))
            if shapely.intersects_xy(shapely.Polygon((a, b, c)), x, y):
                return a[2] - ((x - a[0]) * nx + (y - a[1]) * ny) / nz
        return self.ground


def terrain_surface(site: SiteIR, ground: float) -> Terrain:
    points = sorted((p.x, p.y, p.z) for p in site.terrain_samples)
    if len({(x, y) for x, y, _ in points}) != len(points):
        raise ValueError("повторные координаты рельефа")
    parts = shapely.delaunay_triangles(shapely.MultiPoint(points))
    if len(points) >= 3 and parts.is_empty:
        raise ValueError("пробы грунта лежат на прямой")
    faces = []
    for face in parts.geoms:
        a, b, c, _ = face.exterior.coords
        faces.append((a, b, c))
    return Terrain(tuple(faces), ground)


def fence_faces(site: SiteIR, terrain: Terrain, height: float) -> Iterable[Triangle]:
    """Последовательные точки задают цепочку отрезков с линейным основанием."""
    points = [(p.x, p.y, terrain.elevation(p.x, p.y)) for p in site.fence_segments]
    if len(points) == 1 or any(a == b for a, b in pairwise(points)):
        raise ValueError("нужны непустые отрезки забора")
    for start, end in pairwise(points):
        top = lift(end, height)
        yield start, end, top
        yield start, top, lift(start, height)


def crown(tree: TreeObstacle, terrain: Terrain) -> Vector:
    x, y = tree.position.x, tree.position.y
    return x, y, terrain.elevation(x, y) + tree.height_m - tree.crown_radius_m


class Building(NamedTuple):
    source: NeighborMassing
    ring: tuple[Point2D, ...]
    base: float

    def _entrance(self, beam: Beam, start: float) -> float:
        # Проекции вдоль луча и поперёк него. Для невыпуклого контура важна первая
        # встреча после основания. Нечётность пересечений означает старт внутри.
        x, y, _ = beam.origin
        dx, dy, _ = beam.direction
        along = [(p.x - x) * dx + (p.y - y) * dy for p in self.ring]
        side = [(p.y - y) * dx - (p.x - x) * dy for p in self.ring]
        nearest = inf
        inside = False
        for (u, v), (a, b) in zip(pairwise(along), pairwise(side), strict=True):
            if min(a, b) > 0 or max(a, b) < 0:
                continue
            # Коллинеарное ребро перекрывает весь отрезок, включая концы.
            t = (u * b - v * a) / (b - a) if a != b else min(max(u, v), max(start, min(u, v)))
            if t >= start - EDGE_EPS:
                nearest = min(max(t, start), nearest)
                inside ^= (a > 0) != (b > 0)
        return start if inside else nearest

    def hit(self, beam: Beam) -> HeightHit | None:
        z, dz = beam.origin[2], beam.direction[2]
        distance = self._entrance(beam, max(0.0, (self.base - z) / dz))
        if distance == inf:
            return None
        height = max(0.0, z + distance * dz - self.base)
        return HeightHit(
            neighbor_id=self.source.neighbor_id,
            critical_height_m=height,
            h_min_m=self.source.h_min_m,
            h_max_m=self.source.h_max_m,
        )


def building(neighbor: NeighborMassing, terrain: Terrain) -> Building:
    ring = neighbor.footprint
    outline = shapely.Polygon([(v.x, v.y) for v in ring])
    if outline.is_empty or not outline.is_valid:
        raise ValueError("некорректный объём соседа")
    center = outline.centroid
    return Building(neighbor, ring + ring[:1], terrain.elevation(center.x, center.y))


def check_finite(site: SiteIR) -> None:
    points = [*site.fence_segments, *site.terrain_samples, *(t.position for t in site.trees)]
    points.extend(v for n in site.neighbors for v in n.footprint)
    values = [p.z for p in site.terrain_samples]
    values.extend(coord for p in points for coord in (p.x, p.y))
    values.extend(h for n in site.neighbors for h in (n.h_min_m, n.h_max_m))
    values.extend(d for t in site.trees for d in (t.height_m, t.crown_radius_m))
    if not all(map(isfinite, values)):
        raise ValueError("неконечная координата или размер на участке")
