"""Входные IR-контракты конвейера: PlanIR, SiteIR, RoomGraph и HouseSpec."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, Field, model_validator

from lume.contracts.base import FROZEN_CONFIG, SCHEMA_VERSION, Transform4x4
from lume.contracts.enums import (
    PIXEL_FORMATS,
    BuildingKind,
    ContourShape,
    FoliageKind,
    ForbiddenReason,
    InputFormat,
    MaterialKind,
    PlanMode,
    RoomRole,
    ScaleOrigin,
    SiteProvenance,
    TextureOrientation,
    ViewZoneKind,
    WingRole,
)

CatalogItemId = Annotated[int, Field(ge=1, le=183)]


class Point2D(BaseModel):
    """Точка на горизонтальной плоскости в метрах."""

    model_config = FROZEN_CONFIG

    x: float
    y: float


class Point3D(BaseModel):
    """Точка участка с абсолютной отметкой рельефа."""

    model_config = FROZEN_CONFIG

    x: float
    y: float
    z: float


class WingSpec(BaseModel):
    """Параметры крыла коттеджа (не более двух полных этажей)."""

    model_config = FROZEN_CONFIG

    wing_id: str
    role: WingRole = Field(
        default=WingRole.INDEPENDENT, exclude_if=lambda role: role is WingRole.INDEPENDENT
    )
    full_storeys: int = Field(ge=1, le=2)
    has_attic: bool
    eave_height_m: float = Field(gt=0)


class WallSegment(BaseModel):
    """Внешняя стена плана, привязанная к крылу."""

    model_config = FROZEN_CONFIG

    wall_id: str
    wing_id: str
    start: Point2D
    end: Point2D


class PlanOpening(BaseModel):
    """Проём входного плана с точными метрическими размерами."""

    model_config = FROZEN_CONFIG

    opening_id: str
    wall_id: str
    offset_m: float = Field(ge=0)
    width_m: float = Field(gt=0)
    sill_m: float = Field(ge=0)
    height_m: float = Field(gt=0)
    is_main_entrance: bool


class ForbiddenZone(BaseModel):
    """Запретная зона размещения проёмов на первом этаже."""

    model_config = FROZEN_CONFIG

    wall_id: str
    start_m: float = Field(ge=0)
    end_m: float = Field(gt=0)
    reason: ForbiddenReason

    def overlaps_span(self, opening: PlanOpening) -> bool:
        """Горизонтальное пересечение без касания. Этаж проверяет вызывающий код."""
        return (
            self.wall_id == opening.wall_id
            and self.start_m < opening.offset_m + opening.width_m
            and self.end_m > opening.offset_m
        )


class PlanIR(BaseModel):
    """Нормализованный векторный план здания."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    plan_id: str
    input_format: InputFormat
    mode: PlanMode
    contour_shape: ContourShape
    scale_origin: ScaleOrigin
    building_kind: BuildingKind
    wings: tuple[WingSpec, ...]
    walls: tuple[WallSegment, ...]
    openings: tuple[PlanOpening, ...]
    forbidden_zones_floor1: tuple[ForbiddenZone, ...]
    alignment_transform: Transform4x4 | None = None

    @property
    def main_wing(self) -> WingSpec | None:
        return next((w for w in self.wings if w.role is WingRole.MAIN), None)

    @model_validator(mode="after")
    def _check_wing_roles(self) -> PlanIR:
        count = sum(w.role is WingRole.MAIN for w in self.wings)
        if count > 1 or (not count and any(w.role is WingRole.REAR for w in self.wings)):
            raise ValueError("Для общей кровли требуется одно главное крыло")
        return self

    @model_validator(mode="after")
    def _check_door_calibration(self) -> PlanIR:
        if (
            self.scale_origin is ScaleOrigin.DOOR_090_CALIBRATED
            and self.input_format not in PIXEL_FORMATS
        ):
            raise ValueError("door_090_calibrated допустим только для пиксельных форматов")
        return self


class NeighborMassing(BaseModel):
    """Объём соседнего здания с интервалом высот."""

    model_config = FROZEN_CONFIG

    neighbor_id: str
    footprint: tuple[Point2D, ...]
    h_min_m: float = Field(ge=0)
    h_max_m: float = Field(ge=0)

    @model_validator(mode="after")
    def _check_height_order(self) -> NeighborMassing:
        if self.h_min_m > self.h_max_m:
            raise ValueError("h_min_m не может превышать h_max_m")
        return self


class TreeObstacle(BaseModel):
    """Дерево как затеняющее препятствие на участке."""

    model_config = FROZEN_CONFIG

    tree_id: str
    position: Point2D
    height_m: float = Field(gt=0)
    crown_radius_m: float = Field(gt=0)
    foliage_kind: FoliageKind
    tau_tree: float = Field(ge=0, le=1)


class ViewZone(BaseModel):
    """Видовая зона окружения участка."""

    model_config = FROZEN_CONFIG

    zone_id: str
    kind: ViewZoneKind
    direction_deg: float


class SiteIR(BaseModel):
    """Контекст участка, рельефа и окружающих препятствий."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    site_id: str
    provenance: SiteProvenance
    parcel_polygon: tuple[Point2D, ...]
    street_red_line: tuple[Point2D, ...]
    fence_segments: tuple[Point2D, ...]
    street_setback_m: float = Field(ge=0)
    neighbor_setback_m: float = Field(ge=0)
    lat_deg: float
    lon_deg: float
    north_azimuth_deg: float
    terrain_samples: tuple[Point3D, ...]
    neighbors: tuple[NeighborMassing, ...]
    trees: tuple[TreeObstacle, ...]
    view_zones: tuple[ViewZone, ...]


class RoomNode(BaseModel):
    """Узел помещения в графе смежности комнат."""

    model_config = FROZEN_CONFIG

    room_id: str
    role: RoomRole
    storey_index: int = Field(ge=1, le=2)
    in_attic: bool
    wall_ids: tuple[str, ...]
    privacy_budget: int = Field(ge=0)


class RoomGraph(BaseModel):
    """Топология помещений здания и бюджеты приватности."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    rooms: tuple[RoomNode, ...]
    adjacencies: tuple[tuple[str, str], ...]


class OklchColor(BaseModel):
    """Цвет в перцептивном пространстве OKLCH."""

    model_config = FROZEN_CONFIG

    lightness: float = Field(ge=0, le=1)
    chroma: float = Field(ge=0)
    hue_deg: float


class PaletteSpec(BaseModel):
    """Общая палитра фасадов с инвариантом суммы 100%."""

    model_config = FROZEN_CONFIG

    primary_pct: int = Field(ge=0, le=100)
    secondary_pct: int = Field(ge=0, le=100)
    accent_pct: int = Field(ge=0, le=100)
    primary_color: OklchColor
    secondary_color: OklchColor
    accent_color: OklchColor
    primary_material: MaterialKind
    secondary_material: MaterialKind
    accent_material: MaterialKind

    @model_validator(mode="after")
    def _check_pct_sum(self) -> PaletteSpec:
        if self.primary_pct + self.secondary_pct + self.accent_pct != 100:
            raise ValueError("сумма долей палитры должна равняться 100")
        return self


class TextureSpec(BaseModel):
    """Шаг, ориентация и расстекловка фасадной отделки."""

    model_config = FROZEN_CONFIG

    pitch_m: float = Field(gt=0)
    orientation: TextureOrientation
    corner_phase_m: float
    muntin_cols: int | None = None
    muntin_rows: int | None = None
    muntin_overrides_pitch: bool = False

    @model_validator(mode="after")
    def _sync_muntin_override(self) -> TextureSpec:
        overrides = self.muntin_cols is not None and self.muntin_rows is not None
        return self.model_copy(update={"muntin_overrides_pitch": overrides})


class UserOverride(BaseModel):
    """Явное пользовательское переопределение атрибута."""

    model_config = FROZEN_CONFIG

    target_id: str
    field_name: str
    value_text: str


class HouseSpec(BaseModel):
    """Единая спецификация дома для всех сторон здания."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    house_id: str
    full_storeys: int = Field(ge=1, le=2)
    has_attic: bool
    style_profile_id: int = Field(ge=1, le=24)
    palette: PaletteSpec
    texture: TextureSpec
    photo_reference_sha256: str
    selected_catalog_item_ids: tuple[CatalogItemId, ...]
    user_overrides: tuple[UserOverride, ...]
