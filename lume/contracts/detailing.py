"""Детали фасада в метрах. На стене x соответствует s вдоль стены, y — z от чистого пола."""

from enum import StrEnum
from itertools import pairwise
from typing import Self

from pydantic import BaseModel, Field, model_validator

from lume.contracts.base import FROZEN_CONFIG, SCHEMA_VERSION
from lume.contracts.enums import (
    MaterialKind,
    OpeningShape,
    RoofKind,
    RoofStackKind,
    StyleEvidence,
    TextureOrientation,
)
from lume.contracts.inputs import CatalogItemId, OklchColor, Point2D

# Проектные пороги LUME для генерации и оценки. Шаг сетки дан по осям.
CORNER_MARGIN_M = 0.35
PANE_MIN_M = 0.20
FRAME_WIDTH_M = 0.065
# Тип верха задаётся числом точек ломаной слева направо, включая обе стойки.
HEAD_SHAPES = {2: OpeningShape.TRAPEZOID, 3: OpeningShape.TRIANGULAR}


def head_shape(profile: tuple[Point2D, ...]) -> OpeningShape | None:
    size = len(profile)
    return HEAD_SHAPES[size] if size in HEAD_SHAPES else None


class WallZoneRole(StrEnum):
    PLINTH = "plinth"
    GROUND_STOREY = "ground_storey"
    UPPER_STOREY = "upper_storey"
    GABLE_FIELD = "gable_field"
    ACCENT_BAND = "accent_band"


class DoorKind(StrEnum):
    MAIN_ENTRANCE = "main_entrance"
    DOUBLE_PORTAL = "double_portal"
    TERRACE_GLASS = "terrace_glass"
    SERVICE_SIDE = "service_side"
    GARAGE_GATE = "garage_gate"


class TrimKind(StrEnum):
    NONE = "none"
    FLAT_CASING = "flat_casing"
    WIDE_MOLDED = "wide_molded"
    CARVED_WOOD = "carved_wood"
    BRICK_SURROUND = "brick_surround"
    STONE_ARCHITRAVE = "stone_architrave"


class ShutterKind(StrEnum):
    NONE = "none"
    LOUVERED = "louvered"
    PANELED = "paneled"
    BOARD_BATTEN = "board_batten"


class PedimentKind(StrEnum):
    NONE = "none"
    STRAIGHT_HOOD = "straight_hood"
    TRIANGULAR = "triangular"
    SEGMENTAL_ARCH = "segmental_arch"
    KEYSTONE_LINTEL = "keystone_lintel"


class DecorElementKind(StrEnum):
    QUOIN_RUST = "quoin_rust"
    CORNER_BOARD = "corner_board"
    TIMBER_BEAM_V = "timber_beam_v"
    TIMBER_BEAM_H = "timber_beam_h"
    TIMBER_BRACE = "timber_brace"
    BELT_COURSE = "belt_course"
    EAVE_CORNICE = "eave_cornice"
    GABLE_BARGEBOARD = "gable_bargeboard"
    PILASTER = "pilaster"
    FRIEZE_PANEL = "frieze_panel"
    CORBEL_BRACKET = "corbel_bracket"
    FLOWER_BOX = "flower_box"
    LIGHT_FIXTURE = "light_fixture"
    EQUIPMENT = "equipment"
    ROOF_WINDOW = "roof_window"


class AttachedKind(StrEnum):
    PORCH = "porch"
    CANOPY = "canopy"
    TERRACE_DECK = "terrace_deck"
    VERANDA = "veranda"
    BALCONY = "balcony"
    DORMER_GABLE = "dormer_gable"
    DORMER_SHED = "dormer_shed"


class RailingKind(StrEnum):
    NONE = "none"
    WOOD_BALUSTERS = "wood_balusters"
    CARVED_FLAT = "carved_flat"
    WROUGHT_IRON = "wrought_iron"
    GLASS_PARAPET = "glass_parapet"
    SOLID_PARAPET = "solid_parapet"


class ColumnKind(StrEnum):
    NONE = "none"
    SQUARE_TIMBER = "square_timber"
    ROUND_LOG = "round_log"
    CLASSICAL_ORDER = "classical_order"
    TAPERED_PIER = "tapered_pier"
    STEEL_POST = "steel_post"


class WallFinishZone(BaseModel):
    model_config = FROZEN_CONFIG

    zone_id: str
    wall_id: str
    role: WallZoneRole
    polygon_m: tuple[Point2D, ...] = Field(min_length=3)
    material: MaterialKind
    color: OklchColor
    pitch_m: float = Field(gt=0)
    orientation: TextureOrientation
    corner_phase_m: float


class OpeningDetail(BaseModel):
    model_config = FROZEN_CONFIG

    opening_id: str
    wall_id: str
    shape: OpeningShape
    head_profile_m: tuple[Point2D, ...] = ()
    is_door: bool
    door_kind: DoorKind | None = None
    sash_count: int = Field(ge=1, le=6)
    muntin_cols: int = Field(ge=1, le=8)
    muntin_rows: int = Field(ge=1, le=8)
    has_transom: bool = False
    has_sidelights: bool = False
    frame_width_m: float = Field(gt=0, le=0.25)
    frame_color: OklchColor
    trim_kind: TrimKind
    casing_width_m: float = Field(ge=0, le=0.4)
    sill_projection_m: float = Field(ge=0, le=0.3)
    sill_thickness_m: float = Field(ge=0, le=0.25)
    shutter_kind: ShutterKind
    shutter_leaf_width_m: float = Field(ge=0, le=1.2)
    pediment_kind: PedimentKind
    pediment_rise_m: float = Field(ge=0, le=0.8)
    trim_color: OklchColor
    shutter_color: OklchColor

    @model_validator(mode="after")
    def _validate_parts(self) -> Self:
        profile = self.head_profile_m
        if profile:
            if self.is_door or head_shape(profile) != self.shape:
                raise ValueError("Профиль верха не соответствует форме окна")
            if any(a.x >= b.x for a, b in pairwise(profile)):
                raise ValueError("Профиль верха задаётся по возрастанию координаты вдоль стены")
        if self.is_door != (self.door_kind is not None):
            raise ValueError("door_kind обязателен только для двери")
        if self.trim_kind is not TrimKind.NONE and self.casing_width_m <= 0:
            raise ValueError("Наличник требует положительной ширины")
        if self.shutter_kind is not ShutterKind.NONE and self.shutter_leaf_width_m <= 0:
            raise ValueError("Ставни требуют положительной ширины створки")
        if self.pediment_kind is not PedimentKind.NONE and self.pediment_rise_m <= 0:
            raise ValueError("Сандрик требует положительной высоты")
        return self


class DecorPlacement(BaseModel):
    model_config = FROZEN_CONFIG

    decor_id: str
    house_number: int | None = Field(default=None, ge=1)
    catalog_item_id: CatalogItemId
    wall_id: str
    kind: DecorElementKind
    polygon_m: tuple[Point2D, ...] = Field(min_length=3)
    projection_m: float = Field(gt=0, le=1.5)
    material: MaterialKind
    color: OklchColor
    style_evidence: StyleEvidence


class AttachedVolume(BaseModel):
    model_config = FROZEN_CONFIG

    volume_id: str
    catalog_item_id: CatalogItemId | None = None
    wall_id: str
    anchor_opening_id: str | None = None
    kind: AttachedKind
    offset_m: float = Field(ge=0)
    width_m: float = Field(gt=0)
    depth_m: float = Field(gt=0)
    floor_z_m: float
    top_z_m: float
    roof_kind: RoofKind
    step_count: int = Field(ge=0, le=20)
    column_kind: ColumnKind
    column_count: int = Field(ge=0, le=12)
    railing_kind: RailingKind
    railing_height_m: float = Field(ge=0, le=1.5)
    primary_color: OklchColor
    trim_color: OklchColor

    @model_validator(mode="after")
    def _validate_height(self) -> Self:
        if not self.top_z_m > self.floor_z_m:
            raise ValueError("Верх пристройки должен быть выше пола")
        return self


class StackPlacement3D(BaseModel):
    model_config = FROZEN_CONFIG

    stack_id: str
    kind: RoofStackKind
    center_xy_m: Point2D
    base_z_m: float
    width_m: float = Field(gt=0)
    depth_m: float = Field(gt=0)
    height_above_roof_m: float = Field(gt=0)
    has_cap: bool = True
    has_flashing: bool = True
    material: MaterialKind
    color: OklchColor


class RemovedDecorRecord(BaseModel):
    model_config = FROZEN_CONFIG

    catalog_item_id: CatalogItemId
    wall_id: str
    target_id: str
    predicate_id: str
    reason: str = Field(min_length=5)


class FacadeDetailPlan(BaseModel):
    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    house_id: str
    style_profile_id: int = Field(ge=1, le=24)
    style_label: str
    roof_material: MaterialKind
    roof_color: OklchColor
    drain_color: OklchColor | None = None
    plinth_material: MaterialKind
    plinth_color: OklchColor
    finish_zones: tuple[WallFinishZone, ...]
    opening_details: tuple[OpeningDetail, ...]
    decor_placements: tuple[DecorPlacement, ...]
    attached_volumes: tuple[AttachedVolume, ...]
    roof_stacks_3d: tuple[StackPlacement3D, ...]
    removed_decor: tuple[RemovedDecorRecord, ...]
