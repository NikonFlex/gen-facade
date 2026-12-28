"""Геометрия участка и сравнимые варианты двора по gf#841."""

from enum import StrEnum
from math import ceil

from pydantic import BaseModel, Field, model_validator

from lume.contracts.base import FROZEN_CONFIG, SCHEMA_VERSION
from lume.contracts.enums import MaterialKind
from lume.contracts.inputs import Point2D, SiteIR


class ParcelShapeKind(StrEnum):
    RECTANGLE = "rectangle"
    WIDE = "wide"
    CORNER_CHAMFER = "corner_chamfer"
    SIDE_NOTCH = "side_notch"
    TRAPEZOID = "trapezoid"


class TerrainMode(StrEnum):
    FLAT = "flat"
    GENTLE_SLOPE = "gentle_slope"
    TERRACED_SLOPE = "terraced_slope"


class YardPriority(StrEnum):
    BALANCED = "balanced"
    SUN = "sun"
    PATH = "path"
    STREET_PRIVACY = "street_privacy"
    WINDOW_VIEW = "window_view"


class YardPlacementSide(StrEnum):
    SIDE_LEFT = "side_left"
    SIDE_RIGHT = "side_right"
    REAR = "rear"


class VehicleAccess(StrEnum):
    GARAGE = "garage"
    OPEN = "open"
    CARPORT = "carport"
    GUEST = "guest"
    PEDESTRIAN = "pedestrian"


class AccessKind(StrEnum):
    RAMP = "garage_ramp"
    STEP = "service_step"


class YardZoneKind(StrEnum):
    PATIO = "patio"
    WALKWAY = "walkway"
    APRON = "apron"
    DRIVEWAY = "driveway"
    PARKING_PAD = "parking_pad"
    LAWN = "lawn"
    GARDEN_BED = "garden_bed"
    OUTBUILDING = "outbuilding"
    RETAINING_WALL = "retaining_wall"
    GARDEN_STEPS = "garden_steps"
    GATE = "gate"
    WICKET = "wicket"


def flight_steps(height_m: float) -> int:
    return ceil(height_m / 0.15)


def _import_step_count(data: dict) -> int:
    """Двор без явного счётчика хранит перепад в самой лестнице."""
    return flight_steps(data["height_m"]) if data["kind"] is YardZoneKind.GARDEN_STEPS else 0


class YardFeature(BaseModel):
    model_config = FROZEN_CONFIG

    feature_id: str
    kind: YardZoneKind
    polygon_m: tuple[Point2D, ...] = Field(min_length=3)
    elevation_z_m: float
    height_m: float = Field(default=0.0, ge=0)
    material: MaterialKind
    step_count: int = Field(default_factory=_import_step_count, ge=0)


class YardOptionMetrics(BaseModel):
    model_config = FROZEN_CONFIG

    option_id: str
    placement_side: YardPlacementSide
    path_length_m: float = Field(ge=0)
    direct_sun_pct: float = Field(ge=0, le=100)
    street_visibility_pct: float = Field(ge=0, le=100)
    window_view_pct: float = Field(ge=0, le=100)
    garden_steps_count: int = Field(default=0, ge=0)


class YardLayout(BaseModel):
    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    yard_id: str
    vehicle_access: VehicleAccess = VehicleAccess.OPEN
    site: SiteIR
    parcel_shape: ParcelShapeKind
    terrain_mode: TerrainMode
    slope_drop_m: float
    house_footprint_m: tuple[Point2D, ...] = Field(min_length=4)
    features: tuple[YardFeature, ...] = Field(min_length=4)
    candidates: tuple[YardOptionMetrics, ...] = Field(min_length=1)
    chosen_option_id: str
    priority: YardPriority

    @model_validator(mode="after")
    def _validate_choice(self) -> "YardLayout":
        if self.chosen_option_id not in {option.option_id for option in self.candidates}:
            raise ValueError("Выбранный вариант отсутствует в списке кандидатов")
        if (self.terrain_mode is TerrainMode.FLAT) != (self.slope_drop_m == 0):
            raise ValueError("Нулевой перепад допустим и обязателен только на ровном участке")
        return self
