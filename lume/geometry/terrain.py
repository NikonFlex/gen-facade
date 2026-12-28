"""Профиль стены в абсолютных метрах и переход к отметке чистого пола."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence
from decimal import ROUND_CEILING, Decimal

from pydantic import BaseModel

from lume.contracts import Point3D, SiteIR, SiteProvenance, WallSegment
from lume.contracts.base import FROZEN_CONFIG

MM = 1000
TREAD_M = 0.30
TERRACE_RUN_M = 2.40
GARAGE_RUN_M = 3.60


class GeometryModel(BaseModel):
    model_config = FROZEN_CONFIG


class WallAxis(GeometryModel):
    """Локальная ось s идёт от начала к концу сегмента."""

    wall: WallSegment
    length: float
    dx: float
    dy: float

    @classmethod
    def along(cls, wall: WallSegment) -> WallAxis:
        x = wall.end.x - wall.start.x
        y = wall.end.y - wall.start.y
        length = math.hypot(x, y)
        if length < 1 / MM:
            raise ValueError(f"Вырожденная стена {wall.wall_id}")
        return cls(wall=wall, length=length, dx=x / length, dy=y / length)

    def xy(self, s: float) -> tuple[float, float]:
        return self.wall.start.x + s * self.dx, self.wall.start.y + s * self.dy

    def project(self, point: Point3D) -> float:
        origin = self.wall.start
        return (point.x - origin.x) * self.dx + (point.y - origin.y) * self.dy


class TerrainProfile(GeometryModel):
    """Кусочно-линейная z(s) с узлами в проекциях проб и на концах."""

    wall_id: str
    knots: tuple[tuple[float, float], ...]

    def at(self, s: float) -> float:
        if not 0 <= s <= self.knots[-1][0]:
            raise ValueError("Координата за пределами стены")
        right = min(bisect_right(self.knots, (s, math.inf)), len(self.knots) - 1)
        a, za = self.knots[right - 1]
        b, zb = self.knots[right]
        return za + (zb - za) * ((s - a) / (b - a))


def terrain_samples(site: SiteIR) -> tuple[Point3D, ...]:
    points = sorted(set(site.terrain_samples), key=lambda p: (p.x, p.y))
    if not points and site.provenance is SiteProvenance.GEOJSON_EXPLICIT:
        raise ValueError("Нет проб рельефа явного участка")
    if len({(p.x, p.y) for p in points}) != len(points):
        raise ValueError("Противоречивые отметки рельефа")
    return tuple(points)


def _height(x: float, y: float, samples: Sequence[Point3D]) -> float:
    """IDW² между пробами. На ровном участке не вносим погрешность деления."""
    if not samples:
        return 0.0
    base = samples[0].z
    weighted = total = 0.0
    for p in samples:
        distance_sq = (p.x - x) ** 2 + (p.y - y) ** 2
        if distance_sq < 1e-20:
            return p.z
        weighted += (p.z - base) / distance_sq
        total += 1 / distance_sq
    return base + weighted / total


def profile_for(axis: WallAxis, samples: Sequence[Point3D]) -> TerrainProfile:
    positions = {0.0, axis.length}
    positions.update(s for p in samples if 0 < (s := axis.project(p)) < axis.length)
    knots = tuple((s, _height(*axis.xy(s), samples)) for s in sorted(positions))
    return TerrainProfile(wall_id=axis.wall.wall_id, knots=knots)


def floor_level(highest: float, clearance: float) -> float:
    """Округляем вверх до мм. Учитываем вычитание float в валидаторе SceneIR."""
    level = Decimal(str(highest)) + Decimal(str(clearance))
    value = float(level.quantize(Decimal("0.001"), rounding=ROUND_CEILING))
    return math.nextafter(value, math.inf) if value - highest < clearance else value
