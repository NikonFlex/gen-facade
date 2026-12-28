"""Модульная сетка стен, горизонты крыльев и точные кадры слотов."""

import math
from collections.abc import Iterator, Sequence
from decimal import ROUND_HALF_EVEN, Decimal
from itertools import pairwise

from pydantic import Field

from lume.contracts import PlanOpening, RhythmMode, WallRhythm, WingSpec
from lume.geometry.envelope import XYZ
from lume.geometry.terrain import GeometryModel, WallAxis

GRID = 0.05
MIN_PERIOD = 0.40
EPS = 1e-10


class SlotFrame(GeometryModel):
    """axis_m на сетке, center_m и sill_m сохраняют точность плана. Z от пола."""

    slot_id: str
    wing_id: str
    wall_id: str
    storey: int
    axis_m: float
    center_m: float
    head_m: float
    head_residual_m: float
    is_head_exception: bool
    sill_m: float
    point_m: XYZ
    normal: XYZ
    opening_id: str
    is_main_entrance: bool


class GridOptions(GeometryModel):
    fill_entry_wall: bool = False
    spacing_m: float = Field(default=2, ge=MIN_PERIOD)
    head_m: float = Field(default=2.1, gt=0)
    sill_m: float = Field(default=0.9, ge=0)


class WallGrid(GeometryModel):
    axis: WallAxis
    wing: WingSpec
    attic: bool
    orientation: int
    options: GridOptions

    @property
    def pitch(self) -> float:
        return self.wing.eave_height_m / self.wing.full_storeys


def _snap(value: float) -> float:
    """Ближайшее чётное число шагов на середине интервала."""
    units = Decimal(str(round(value, 12))) / Decimal(str(GRID))
    return float(units.to_integral_value(rounding=ROUND_HALF_EVEN) * Decimal(str(GRID)))


def _center(opening: PlanOpening) -> float:
    return opening.offset_m + opening.width_m / 2


def _mode(length: float, centers: list[float]) -> RhythmMode:
    if all(
        abs(a + b - length) <= GRID + EPS for a, b in zip(centers, reversed(centers), strict=True)
    ):
        return RhythmMode.MIRROR
    steps = [b - a for a, b in pairwise(centers)]
    if steps and min(steps) >= MIN_PERIOD - EPS and max(steps) - min(steps) <= GRID + EPS:
        return RhythmMode.PERIODIC
    return RhythmMode.FREE


def _rhythm(grid: WallGrid, fixed: Sequence[PlanOpening]) -> WallRhythm:
    length = grid.axis.length
    centers = sorted({_center(o) for o in fixed})
    if not centers or grid.options.fill_entry_wall:
        count = max(1, round(length / grid.options.spacing_m))
        regular = [(i + 0.5) * length / count for i in range(count)]
        centers = sorted(
            centers
            + [c for c in regular if all(abs(c - _center(o)) >= o.width_m / 2 + 1.1 for o in fixed)]
        )
    return WallRhythm(
        wall_id=grid.axis.wall.wall_id,
        rhythm_mode=_mode(length, centers),
        axes_m=tuple(sorted({_snap(c) for c in centers})),
    )


def _storey(grid: WallGrid, opening: PlanOpening) -> int:
    top = grid.wing.full_storeys + int(grid.attic)
    return min(top, 1 + math.floor(opening.sill_m / grid.pitch + EPS))


def _frame(grid: WallGrid, storey: int, axis_m: float, source: PlanOpening | None) -> SlotFrame:
    floor = (storey - 1) * grid.pitch
    head = _snap(floor + grid.options.head_m)
    sill = source.sill_m if source else _snap(floor + grid.options.sill_m)
    height = source.height_m if source else head - sill
    delta = round(sill + height - head, 12)
    residual = _snap(delta) if abs(delta) > GRID else 0.0
    center = _center(source) if source else axis_m
    axis = grid.axis
    wall = axis.wall
    key = f"fixed:{source.opening_id}" if source else f"grid:{wall.wall_id}:{storey}:{axis_m}"
    return SlotFrame(
        slot_id=key,
        wing_id=wall.wing_id,
        wall_id=wall.wall_id,
        storey=storey,
        axis_m=axis_m,
        center_m=center,
        head_m=head,
        head_residual_m=residual,
        is_head_exception=residual != 0,
        sill_m=sill,
        point_m=(*axis.xy(center), sill + height / 2),
        normal=(grid.orientation * axis.dy, -grid.orientation * axis.dx, 0),
        opening_id=source.opening_id if source else key,
        is_main_entrance=source.is_main_entrance if source else False,
    )


def _positions(
    grid: WallGrid, fixed: Sequence[PlanOpening], rhythm: WallRhythm
) -> Iterator[tuple[SlotFrame, PlanOpening | None]]:
    taken = set()
    for opening in fixed:
        level = _storey(grid, opening)
        axis = _snap(_center(opening))
        taken.add((level, axis))
        yield _frame(grid, level, axis, opening), opening
    for level in range(1, grid.wing.full_storeys + int(grid.attic) + 1):
        for axis in rhythm.axes_m:
            if (level, axis) not in taken:
                yield _frame(grid, level, axis, None), None


def wall_positions(
    grid: WallGrid, fixed: Sequence[PlanOpening]
) -> tuple[WallRhythm, Iterator[tuple[SlotFrame, PlanOpening | None]]]:
    rhythm = _rhythm(grid, fixed)
    return rhythm, _positions(grid, fixed, rhythm)


def sparse_positions(grid: WallGrid, fixed: Sequence[PlanOpening], rows):
    """Пустой ряд не создаёт проёмов. Заданные планом проёмы сохраняются."""
    wall = grid.axis.wall.wall_id
    positions = []
    taken = set()
    for opening in fixed:
        level = _storey(grid, opening)
        center = _snap(_center(opening))
        taken.add((level, center))
        positions.append((_frame(grid, level, center, opening), opening))
    levels = []
    for level in range(1, grid.wing.full_storeys + int(grid.attic) + 1):
        centers = tuple(sorted(_snap(x) for x in rows[wall, level]))
        levels.append(centers)
        for center in centers:
            if not 0 < center < grid.axis.length or (level, center) in taken:
                raise ValueError(f"Недопустимая ось {wall} {level} {center}")
            taken.add((level, center))
            positions.append((_frame(grid, level, center, None), None))
    axes = sorted({x for _, x in taken})
    mode = _mode(grid.axis.length, axes) if axes and len(set(levels)) == 1 else RhythmMode.FREE
    return WallRhythm(wall_id=wall, rhythm_mode=mode, axes_m=tuple(axes)), iter(positions)
