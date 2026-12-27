"""Метры от чистого пола. Обход стены от start к end, толщина слева."""

from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from math import hypot, isclose

from pydantic import BaseModel, Field

from lume.contracts.base import FROZEN_CONFIG, Transform4x4
from lume.contracts.detailing import FacadeDetailPlan
from lume.contracts.enums import RoofKind
from lume.contracts.geometry import SceneIR
from lume.contracts.inputs import PlanIR, PlanOpening, WallSegment
from lume.contracts.results import FacadeSheet, Wall2DRecord
from lume.contracts.yard import YardLayout

type Point = tuple[float, float, float]
type Path2 = tuple[tuple[float, float], ...]
type Triangle = tuple[Point, Point, Point]


class Lighting(StrEnum):
    DAY = "day"
    EVENING = "evening"
    NIGHT = "night"


class ExportInputs(BaseModel):
    """План с итоговыми проёмами. В профиле пары (s, абсолютный Z), прочие Z от пола."""

    model_config = FROZEN_CONFIG
    plan: PlanIR
    door_opening_ids: frozenset[str]
    terrain_profiles: dict[str, Path2]
    wall_thickness_m: float = Field(gt=0)
    roof_triangles: tuple[Triangle, ...] = Field(min_length=1)
    stack_bases: dict[str, Point]
    font_bytes: bytes
    stack_width_m: float = Field(default=0.4, gt=0)
    snow_rise_m: float = Field(default=0.15, gt=0)
    details: FacadeDetailPlan | None = None
    yard: YardLayout | None = None
    lighting_mode: Lighting = Lighting.DAY


@dataclass(frozen=True)
class Traces:
    plinth: Path2
    drain: Path2
    snow_guard: Path2


def eave_z(wall_id: str, height_m: float, plan: PlanIR) -> float:
    wings = {a.wing_id: a for a in plan.wings}
    seg = next((s for s in plan.walls if s.wall_id == wall_id), None)
    wing = wings[seg.wing_id] if seg and seg.wing_id in wings else None
    return min(height_m, wing.eave_height_m) if wing and wing.has_attic else height_m


def trace_wall(wall: Wall2DRecord, scene: SceneIR, inputs: ExportInputs) -> Traces:
    w, h = wall.width_m, eave_z(wall.wall_id, wall.height_m, inputs.plan)
    if wall.wall_id in inputs.terrain_profiles:
        samples = inputs.terrain_profiles[wall.wall_id]
    else:
        z = next(t.z_terrain_m for t in scene.wall_terrains if t.wall_id == wall.wall_id)
        samples = ((0.0, z), (w, z))
    if (
        not samples
        or samples[0][0] != 0
        or samples[-1][0] != w
        or any(a >= b for (a, _), (b, _) in pairwise(samples))
        or any(scene.z_floor0_abs_m - z < scene.h_plinth_min_m for _, z in samples)
    ):
        raise ValueError(f"Некорректный профиль {wall.wall_id}")
    steps = [(0.0, samples[0][1] - scene.z_floor0_abs_m)]
    for s, z in samples[1:]:
        level = z - scene.z_floor0_abs_m
        if steps[-1][1] != level:
            steps.append((s, steps[-1][1]))
        steps.append((s, level))
    x = w - min(w / 4, inputs.wall_thickness_m)
    ground = next(z for s, z in reversed(steps) if s <= x)
    rail = h + inputs.snow_rise_m
    guard = () if scene.roof_kind is RoofKind.FLAT else ((w - x, rail), (x, rail))
    return Traces(tuple(steps), ((0.0, h), (x, h), (x, ground)), guard)


class Part(StrEnum):
    WALL = "wall"
    WINDOW = "window"
    DOOR = "door"
    ROOF = "roof"
    STACK = "stack"
    DETAIL = "detail"


@dataclass(frozen=True)
class Elevation:
    record: Wall2DRecord
    segment: WallSegment
    holes: tuple[PlanOpening, ...]
    traces: Traces

    def point(self, s: float, z: float, depth: float = 0) -> Point:
        a = self.segment.start
        dx, dy = self.direction()
        return a.x + s * dx - depth * dy, a.y + s * dy + depth * dx, z

    def direction(self) -> tuple[float, float]:
        a, b = self.segment.start, self.segment.end
        return (b.x - a.x) / self.record.width_m, (b.y - a.y) / self.record.width_m

    def project(self, p: Point) -> tuple[float, float]:
        dx, dy = self.direction()
        a = self.segment.start
        return (p[0] - a.x) * dx + (p[1] - a.y) * dy, p[2]


def _validate_wall(view: Elevation) -> None:
    a, b = view.segment.start, view.segment.end
    w = view.record.width_m
    if not isclose(hypot(a.x - b.x, a.y - b.y), w) or any(
        o.offset_m + o.width_m > w or o.sill_m + o.height_m > view.record.height_m
        for o in view.holes
    ):
        raise ValueError(f"Размеры стены или проёма {view.record.wall_id}")


def elevations(sheet: FacadeSheet, scene: SceneIR, data: ExportInputs) -> list[Elevation]:
    plan = data.plan
    segments = {s.wall_id: s for s in plan.walls}
    ids = {o.opening_id for o in plan.openings}
    doors = {o.opening_id for o in plan.openings if o.is_main_entrance}
    names = [w.wall_id for w in sheet.walls_2d]
    explicit = {s.stack_id for s in data.details.roof_stacks_3d} if data.details else set()
    if (
        sheet.roof_kind is not scene.roof_kind
        or set(names) != segments.keys()
        or len(names) != len(segments)
        or len(segments) != len(plan.walls)
        or not names
        or len(ids) != len(plan.openings)
        or not doors <= data.door_opening_ids <= ids
        or any(o.wall_id not in segments for o in plan.openings)
        or ({s.stack_id for s in sheet.roof_stacks} ^ data.stack_bases.keys()) - explicit
    ):
        raise ValueError("Несогласованные данные листа, сцены и плана")
    views = []
    for wall in sheet.walls_2d:
        holes = tuple(o for o in plan.openings if o.wall_id == wall.wall_id)
        view = Elevation(wall, segments[wall.wall_id], holes, trace_wall(wall, scene, data))
        _validate_wall(view)
        views.append(view)
    return views


def transform(matrix: Transform4x4, p: Point) -> Point:
    """Каждая матрица ведёт из локальной системы пола в свой формат, вектор-столбец."""
    x, y, z = (sum(a * b for a, b in zip(row, (*p, 1), strict=True)) for row in matrix.matrix[:3])
    return x, y, z


def filling(data: ExportInputs, hole: PlanOpening) -> Part:
    return Part.DOOR if hole.opening_id in data.door_opening_ids else Part.WINDOW
