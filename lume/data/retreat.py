"""Дискретные лучи к местам отдыха. Дом моделируется призмой до карниза."""

from functools import lru_cache
from itertools import product
from math import cos, radians, sin
from typing import NamedTuple

import shapely

from lume.contracts import PlanIR, SiteIR
from lume.contracts.yard import TerrainMode, YardOptionMetrics, YardPlacementSide, YardPriority
from lume.data.garden import XY, Plot, outlets, position
from lume.geometry.terrain import WallAxis


class Retreat(NamedTuple):
    side: YardPlacementSide
    axis: WallAxis
    distance: float

    @property
    def door(self) -> XY:
        return self.axis.xy(round(self.axis.length / 2, 2))

    @property
    def center(self) -> XY:
        x, y = self.door
        return x + self.axis.dy * self.distance, y - self.axis.dx * self.distance

    @property
    def patio(self) -> shapely.Polygon:
        x, y = self.center
        return shapely.box(x - 1.6, y - 1.6, x + 1.6, y + 1.6)


def retreats(plan: PlanIR, draw: float) -> list[Retreat]:
    distances = (5 + draw * 2, 7 - draw * 2, 7.2)
    return [Retreat(s, a, d) for (s, a), d in zip(outlets(plan).items(), distances, strict=True)]


def _sun(target: XY, height: float) -> list[XY]:
    # Часовой угол, широта 60°, склонение солнца в день летнего солнцестояния.
    lat, dec = radians(60), radians(23.44)
    rays = []
    for hour in range(-120, 121, 15):
        east = cos(dec) * sin(radians(hour))
        north = cos(lat) * sin(dec) - sin(lat) * cos(dec) * cos(radians(hour))
        up = sin(lat) * sin(dec) + cos(lat) * cos(dec) * cos(radians(hour))
        rays.append((target[0] + east * height / up, target[1] + north * height / up))
    return rays


def _percent(targets: list[XY], sources: list[XY], body: shapely.Geometry) -> float:
    lines = shapely.linestrings(list(product(targets, sources)))
    return 100 * float(shapely.disjoint(lines, body).mean()) if sources else 0


@lru_cache(maxsize=6)
def measure(option: Retreat, plan: PlanIR, plot: Plot, site: SiteIR) -> YardOptionMetrics:
    x, y = option.center
    seats = [(x + i, y + j) for i, j in product((-1, 1), repeat=2)]
    street = [(float(i), -10.0) for i in range(-16, 17, 2)]
    windows = [position(plan, o) for o in plan.openings if 0 < o.sill_m < 3]
    crowns = [
        shapely.Point(t.position.x, t.position.y).buffer(t.crown_radius_m) for t in site.trees
    ]
    body = shapely.union_all([plot.house.buffer(-0.001), *crowns])
    height = plan.wings[0].eave_height_m - plot.z(y)
    light = sum(_percent([s], _sun(s, height), body) for s in seats) / len(seats)
    stairs = plot.mode is TerrainMode.TERRACED_SLOPE and y > plot.bank
    return YardOptionMetrics(
        option_id=option.side.value,
        placement_side=option.side,
        path_length_m=option.distance - 1.6,
        direct_sun_pct=light,
        street_visibility_pct=_percent(seats, street, body),
        window_view_pct=_percent(seats, windows, body),
        garden_steps_count=plot.step_count if stairs else 0,
    )


def rank(row: YardOptionMetrics, priority: YardPriority) -> tuple[float, ...]:
    path = row.path_length_m
    values = {
        YardPriority.BALANCED: path,
        YardPriority.PATH: path,
        YardPriority.SUN: -row.direct_sun_pct,
        YardPriority.STREET_PRIVACY: row.street_visibility_pct,
        YardPriority.WINDOW_VIEW: -row.window_view_pct,
    }
    return (
        values[priority],
        path,
        row.street_visibility_pct,
        -row.direct_sun_pct,
        -row.window_view_pct,
    )
