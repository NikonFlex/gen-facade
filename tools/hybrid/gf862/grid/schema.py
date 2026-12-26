"""Схема и константы Гибкой Архитектурной Решётки (gf#862, Блок 1)."""

from dataclasses import dataclass, field
from enum import StrEnum

GRID_STEP_M = 0.05
HEAD_EXCEPTION_M = 0.05
FLOOR_HEIGHT_M = 3.0
AXIS_TOL_M = 0.05
AXIS_CLUSTER_TOL_M = 0.25
MIN_REGULAR_STEP_M = 0.4
SPAN_INCLUDE_MARGIN_M = 0.1
DEFAULT_SPACING_MM = 120.0
PLAN_MATCH_TOL_M = 0.35
SINGLE_BAY_MAX_W_M = 2.4
CLERESTORY_MIN_SILL_M = 1.8
FLOOR_WINDOW_MAX_SILL_M = 0.4
EPS = 1e-6


class AxisMode(StrEnum):
    """Режим вертикальных композиционных осей стены."""

    SYMMETRIC_MIRROR = "symmetric_mirror"
    REGULAR_RHYTHM = "regular_rhythm"
    FREE_ASYMMETRIC = "free_asymmetric"


class OpeningShape(StrEnum):
    """Форма проёма решётки и векторного рендерера."""

    RECT = "rect"
    ROUND = "round"
    ARCH = "arch"
    SLOPE = "slope"


class OpeningType(StrEnum):
    """Класс проёма на стене (учитываем окна и двери)."""

    WINDOW = "window"
    DOOR = "door"
    GARAGE_DOOR = "garage_door"


@dataclass(frozen=True)
class TextureSpec:
    """Параметрический вектор фактуры фасада."""

    material_id: str
    angle_deg: float = 90.0
    spacing_mm: float = DEFAULT_SPACING_MM
    thickness_mm: float = 12.0


@dataclass(frozen=True)
class ElevationGroup:
    """Высотная группа крыла или части здания."""

    group_id: int
    floors: int
    eaves_m: float
    head_by_floor: dict[int, float]
    sill_std_by_floor: dict[int, float]
    sill_floor_by_floor: dict[int, float]
    clerestory_by_floor: dict[int, float]


@dataclass(frozen=True)
class WallAxisPlan:
    """Параметризация вертикальных осей одной стены."""

    mode: AxisMode
    length_m: float
    axes_m: tuple[float, ...]
    origin_m: float = 0.0
    step_m: float = 0.0
    half_axes_m: tuple[float, ...] = ()
    has_center_axis: bool = False


@dataclass(frozen=True)
class GridPrimitive:
    """Примитив окна или двери на узле/пролёте решётки."""

    elem_id: str
    kind: OpeningType
    shape: OpeningShape
    floor: int
    group_id: int
    span_start: int
    span_end: int
    center_offset_m: float
    width_m: float
    sill_m: float
    head_m: float
    sill_residual_m: float
    head_residual_m: float
    supports: tuple[float, ...] = ()
    cols: int = 1
    rows: int = 1
    fixed_from_plan: bool = False
    added_from_plan: bool = False
    plan_x_m: float | None = None
    plan_width_m: float | None = None


@dataclass(frozen=True)
class PlanOpeningRef:
    """Точная привязка наружного проёма плана (Режим 2)."""

    side_index: int
    x_m: float
    width_m: float
    kind: str


@dataclass(frozen=True)
class WallGrid:
    """Решётка одной стены дома."""

    side_index: int
    length_m: float
    floors: int
    eaves_m: float
    axis_plan: WallAxisPlan
    texture: TextureSpec
    primitives: tuple[GridPrimitive, ...] = ()

    @property
    def axis_mode(self) -> AxisMode:
        return self.axis_plan.mode


@dataclass(frozen=True)
class HouseGrid:
    """Многостенная Гибкая Архитектурная Решётка всего дома."""

    house_id: str
    floors: int
    floor_height_m: float
    elevation_groups: tuple[ElevationGroup, ...]
    walls: tuple[WallGrid, ...]
    plan_openings: tuple[PlanOpeningRef, ...] = field(default_factory=tuple)
    mode2: bool = False
