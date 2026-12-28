"""Двор для южного входа и северных крыльев cottage_plan."""

from collections.abc import Iterator
from dataclasses import KW_ONLY, dataclass
from typing import NamedTuple

import shapely
from pydantic import BaseModel

from lume.contracts import HouseSpec, MaterialKind, PlanIR, Rng
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.yard import (
    ParcelShapeKind,
    TerrainMode,
    VehicleAccess,
    YardFeature,
    YardLayout,
    YardPriority,
    YardZoneKind,
)
from lume.data.cottages import _draw
from lume.data.garden import Plot, position, ring, site_for
from lume.data.retreat import Retreat, measure, rank, retreats
from lume.geometry.terrain import GARAGE_RUN_M, TERRACE_RUN_M


class YardOptions(BaseModel):
    model_config = FROZEN_CONFIG
    parcel_shape: ParcelShapeKind = ParcelShapeKind.RECTANGLE
    terrain_mode: TerrainMode = TerrainMode.FLAT
    priority: YardPriority = YardPriority.BALANCED


@dataclass(frozen=True)
class _Request:
    seed: int
    rng: Rng
    plan: PlanIR
    spec: HouseSpec
    _: KW_ONLY
    vehicle_access: VehicleAccess = VehicleAccess.OPEN
    parcel_shape: ParcelShapeKind = ParcelShapeKind.RECTANGLE
    terrain_mode: TerrainMode = TerrainMode.FLAT
    priority: YardPriority = YardPriority.BALANCED


class Zone(NamedTuple):
    kind: YardZoneKind
    polygon: shapely.Polygon
    material: MaterialKind
    height: float = 0
    step_count: int = 0


def vehicle_access(seed: int, garage: bool) -> VehicleAccess:
    if garage:
        return VehicleAccess.GARAGE
    choices = (
        VehicleAccess.OPEN,
        VehicleAccess.GUEST,
        VehicleAccess.CARPORT,
        VehicleAccess.PEDESTRIAN,
    )
    return choices[(seed + seed // 4) % len(choices)]


def _access(plot: Plot, deck: MaterialKind) -> Iterator[Zone]:
    e = plot.entry
    yield Zone(
        YardZoneKind.WICKET,
        shapely.box(e - 0.75, -10, e + 0.75, -9.8),
        MaterialKind.TIMBER_CLADDING,
        1.6,
    )
    yield Zone(YardZoneKind.WALKWAY, shapely.box(e - 0.65, -9.8, e + 0.65, 0), deck)
    if plot.access is VehicleAccess.PEDESTRIAN:
        return
    gate = shapely.box(plot.gate_left, -10, e - 0.75, -9.8)
    yield Zone(YardZoneKind.GATE, gate, MaterialKind.METAL_PANEL, 1.6)
    # Гостевое место у ворот, стоянка за крыльцом, плита гаража до начала пандуса.
    standard = (-8.9, -3.2, 1.85)
    start, end, half = {
        VehicleAccess.OPEN: standard,
        VehicleAccess.CARPORT: standard,
        VehicleAccess.GUEST: (-9.3, -4.1, 1.5),
        VehicleAccess.GARAGE: (-9, -GARAGE_RUN_M, 1.85),
    }[plot.access]
    x = gate.centroid.x
    drive = shapely.box(x - half, -9.8, x + half, start)
    pad = shapely.box(x - half, start, x + half, end)
    yield Zone(YardZoneKind.DRIVEWAY, drive, MaterialKind.CONCRETE)
    yield Zone(YardZoneKind.PARKING_PAD, pad, MaterialKind.CONCRETE)


def _terrace(plot: Plot, option: Retreat) -> Iterator[Zone]:
    x = option.door[0] if option.axis.dx < 0 else 0
    y = plot.bank
    for start, end in [(-14, x - 1), (x + 1, 14)]:
        yield Zone(
            YardZoneKind.RETAINING_WALL,
            shapely.box(start, y - 0.1, end, y + 0.1),
            MaterialKind.NATURAL_STONE,
            plot.drop,
        )
    run = plot.step_count * 0.32
    start, end = y - run / 2, y + run / 2
    if option.axis.dx < 0:
        start = option.door[1] + TERRACE_RUN_M
        end = start + run
    yield Zone(
        YardZoneKind.GARDEN_STEPS,
        shapely.box(x - 1, start, x + 1, end),
        MaterialKind.CONCRETE,
        plot.drop,
        step_count=plot.step_count,
    )


def _zones(plot: Plot, option: Retreat, spec: HouseSpec) -> Iterator[Zone]:
    deck = _paving(spec.style_profile_id)
    yield from _access(plot, deck)
    if plot.mode is TerrainMode.TERRACED_SLOPE:
        yield from _terrace(plot, option)
    yield Zone(YardZoneKind.PATIO, option.patio, deck)
    path = shapely.LineString([option.door, option.center]).buffer(0.65, cap_style="flat")
    yield Zone(YardZoneKind.WALKWAY, path, deck)
    yield Zone(
        YardZoneKind.APRON, plot.house.buffer(0.8, join_style="mitre"), MaterialKind.CONCRETE
    )
    yield Zone(
        YardZoneKind.OUTBUILDING, shapely.box(9, -8, 13, -3), spec.palette.primary_material, 2.7
    )
    yield Zone(
        YardZoneKind.GARDEN_BED, shapely.box(-14, -8, -10, -6), MaterialKind.NATURAL_STONE, 0.4
    )
    yield Zone(
        YardZoneKind.GARDEN_BED, shapely.box(-15, -4, -14, -1), MaterialKind.TIMBER_CLADDING, 1.2
    )
    yield Zone(YardZoneKind.LAWN, shapely.box(-9, -9, -6, -2), MaterialKind.LIME_WASH)


def _features(plot: Plot, option: Retreat, spec: HouseSpec) -> Iterator[YardFeature]:
    used = plot.house
    for i, zone in enumerate(_zones(plot, option, spec)):
        free = zone.polygon.difference(used)
        for j, part in enumerate(shapely.get_parts(free)):
            yield YardFeature(
                feature_id=f"{zone.kind}-{i}-{j}",
                kind=zone.kind,
                polygon_m=ring(part),
                elevation_z_m=plot.z(part.centroid.y),
                height_m=zone.height,
                material=zone.material,
                step_count=zone.step_count,
            )
        used = used.union(zone.polygon)


def _layout(request: _Request, options: YardOptions) -> YardLayout:
    seed, rng, plan, spec = request.seed, request.rng, request.plan, request.spec
    house = shapely.Polygon([(w.start.x, w.start.y) for w in plan.walls])
    door = next(o for o in plan.openings if o.is_main_entrance)
    mode = options.terrain_mode
    drop = {
        TerrainMode.FLAT: 0,
        TerrainMode.GENTLE_SLOPE: 0.6 + 1.2 * _draw(rng),
        TerrainMode.TERRACED_SLOPE: 0.9,
    }
    plot = Plot(
        house, position(plan, door)[0], mode, drop[mode], VehicleAccess(request.vehicle_access)
    )
    site = site_for(seed, plot, options.parcel_shape)
    choices = retreats(plan, _draw(rng))
    rows = tuple(measure(item, plan, plot, site) for item in choices)
    best = min(range(len(rows)), key=lambda i: rank(rows[i], options.priority))
    return YardLayout(
        yard_id=f"yard-{site.site_id}-{options.priority}",
        site=site,
        vehicle_access=plot.access,
        parcel_shape=options.parcel_shape,
        terrain_mode=mode,
        slope_drop_m=plot.drop,
        house_footprint_m=ring(house),
        features=tuple(_features(plot, choices[best], spec)),
        candidates=rows,
        chosen_option_id=rows[best].option_id,
        priority=options.priority,
    )


def _paving(profile: int) -> MaterialKind:
    # Колотая брусчатка, плиты, сланцевый плитняк, дроблёный заполнитель, настил и клинкер.
    groups = {
        MaterialKind.NATURAL_STONE: (9, 11, 12, 13, 14),
        MaterialKind.CONCRETE: (1, 2, 3, 20),
        MaterialKind.SLATE: (8, 21, 23, 24),
        MaterialKind.ARTIFICIAL_STONE: (6, 18, 22),
        MaterialKind.TIMBER_CLADDING: (4, 5, 7, 10, 19),
        MaterialKind.CLINKER_TILE: (15, 16, 17),
    }
    return next(m for m, profiles in groups.items() if profile in profiles)


def synthesize_yard(seed: int, rng: Rng, *args, **kwargs) -> YardLayout:
    """Синтез по плану и спецификации. Без заданного vehicle_access стоянка открыта."""
    request = _Request(seed, rng, *args, **kwargs)
    options = YardOptions(
        parcel_shape=request.parcel_shape,
        terrain_mode=request.terrain_mode,
        priority=request.priority,
    )
    return _layout(request, options)
