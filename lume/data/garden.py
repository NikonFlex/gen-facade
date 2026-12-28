"""Улица на юге. Створы ворот и калитки смежны в одном разрыве ограды."""

from functools import lru_cache
from itertools import product
from typing import NamedTuple

import shapely

from lume.contracts import (
    FoliageKind,
    NeighborMassing,
    PlanIR,
    PlanOpening,
    Point2D,
    Point3D,
    SiteIR,
    SiteProvenance,
    TreeObstacle,
    ViewZone,
    ViewZoneKind,
)
from lume.contracts.yard import (
    ParcelShapeKind,
    TerrainMode,
    VehicleAccess,
    YardPlacementSide,
    flight_steps,
)
from lume.geometry.terrain import WallAxis

type XY = tuple[float, float]


def ring(poly: shapely.Polygon) -> tuple[Point2D, ...]:
    return tuple(Point2D(x=x, y=y) for x, y in list(poly.exterior.coords)[:-1])


def position(plan: PlanIR, opening: PlanOpening) -> XY:
    wall = next(w for w in plan.walls if w.wall_id == opening.wall_id)
    return WallAxis.along(wall).xy(opening.offset_m + opening.width_m / 2)


def outlets(plan: PlanIR) -> dict[YardPlacementSide, WallAxis]:
    axes = [WallAxis.along(w) for w in plan.walls]
    return {
        YardPlacementSide.SIDE_LEFT: axes[-1],
        YardPlacementSide.SIDE_RIGHT: axes[1],
        YardPlacementSide.REAR: max((a for a in axes if a.dx < 0), key=lambda a: a.wall.start.y),
    }


class Plot(NamedTuple):
    house: shapely.Polygon
    entry: float
    mode: TerrainMode
    drop: float
    access: VehicleAccess = VehicleAccess.OPEN

    @property
    def gate_left(self) -> float:
        return self.entry - (0.75 if self.access is VehicleAccess.PEDESTRIAN else 4.75)

    @property
    def bank(self) -> float:
        return self.house.bounds[3] + 3

    @property
    def step_count(self) -> int:
        return flight_steps(self.drop) if self.mode is TerrainMode.TERRACED_SLOPE else 0

    def z(self, y: float) -> float:
        if self.mode is TerrainMode.TERRACED_SLOPE:
            return -self.drop if y > self.bank else 0
        return -self.drop * (y + 10) / (self.bank + 19)


def parcel(plot: Plot, shape: ParcelShapeKind) -> shapely.Polygon:
    w = 22 if shape is ParcelShapeKind.WIDE else 17
    y = plot.bank + 9
    east = {
        ParcelShapeKind.TRAPEZOID: ((w - 2, y),),
        ParcelShapeKind.CORNER_CHAMFER: ((w, y - 4), (w - 4, y)),
        ParcelShapeKind.SIDE_NOTCH: ((w, 10), (w - 2, 10), (w - 2, 14), (w, 14), (w, y)),
    }
    return shapely.Polygon(
        [(-w, -10), (w, -10), *(east[shape] if shape in east else [(w, y)]), (-w, y)]
    )


def _samples(plot: Plot, border: shapely.Polygon) -> tuple[Point3D, ...]:
    xs = {-14, -7, 0, 7, 14}
    ys = {-10, 0, 5, plot.bank - 3, plot.bank + 9}
    if plot.mode is TerrainMode.GENTLE_SLOPE:
        xs.update(range(-12, 13, 3))
        ys.update(range(-8, round(plot.bank + 8), 3))
    if plot.mode is TerrainMode.TERRACED_SLOPE:
        ys.update([plot.bank - 0.1, plot.bank + 0.1])
    points = set(product(xs, ys)) | set(border.exterior.coords) | set(plot.house.exterior.coords)
    return tuple(Point3D(x=x, y=y, z=plot.z(y)) for x, y in sorted(points))


def _trees(plot: Plot) -> tuple[TreeObstacle, ...]:
    return tuple(
        TreeObstacle(
            tree_id=k.value,
            position=Point2D(x=x, y=plot.bank + 5),
            height_m=h,
            crown_radius_m=1.6,
            foliage_kind=k,
            tau_tree=t,
        )
        for k, x, h, t in [
            (FoliageKind.CONIFER, -11, 8, 0.16),
            (FoliageKind.DECIDUOUS, 11, 6, 0.42),
        ]
    )


def _neighbors() -> tuple[NeighborMassing, ...]:
    return tuple(
        NeighborMassing(
            neighbor_id=f"neighbor-{x}",
            footprint=ring(shapely.box(x, 1, x + 8, 11)),
            h_min_m=5,
            h_max_m=7,
        )
        for x in (-34, 26)
    )


@lru_cache(maxsize=2)
def site_for(seed: int, plot: Plot, shape: ParcelShapeKind) -> SiteIR:
    border = parcel(plot, shape)
    points = ring(border)
    e = plot.entry
    fence = (Point2D(x=e + 0.75, y=-10), *points[1:], points[0], Point2D(x=plot.gate_left, y=-10))
    views = tuple(
        ViewZone(zone_id=k.value, kind=k, direction_deg=d)
        for k, d in [(ViewZoneKind.GARDEN, 0), (ViewZoneKind.STREET, 180), (ViewZoneKind.WATER, 65)]
    )
    return SiteIR(
        site_id=f"plot-{seed}-{shape}-{plot.mode}",
        provenance=SiteProvenance.GEOJSON_EXPLICIT,
        parcel_polygon=points,
        street_red_line=points[:2],
        fence_segments=fence,
        street_setback_m=10,
        neighbor_setback_m=3,
        lat_deg=60,
        lon_deg=30,
        north_azimuth_deg=0,
        terrain_samples=_samples(plot, border),
        trees=_trees(plot),
        neighbors=_neighbors(),
        view_zones=views,
    )
