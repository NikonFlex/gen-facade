"""Локальные значения разбора. Состояния поиска здесь не меняются."""

from enum import StrEnum

from pydantic import BaseModel, Field

from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.enums import RefusalCode, RoofKind
from lume.contracts.inputs import HouseSpec, PaletteSpec, RoomGraph, TextureSpec, UserOverride
from lume.contracts.style_registry import ResolvedRecipeEntry, StyleRegistry


class Action(StrEnum):
    REQUIRE = "require"
    FORBID = "forbid"


class Side(StrEnum):
    NORTH = "north"
    EAST = "east"
    SOUTH = "south"
    WEST = "west"


class Reason(StrEnum):
    ADDRESS = "address"
    STOREYS = "storeys"
    EXCLUDES = "excludes"
    FIXED_OPENING = "fixed_opening"
    INVALID_VALUE = "invalid_value"
    CONFLICT = "conflict"


class WarningCode(StrEnum):
    GRID_PRIORITY = "grid_priority"
    E_BEFORE_V = "e_before_v"
    USER_PRIORITY = "user_priority"


class OverrideField(StrEnum):
    STOREYS = "full_storeys"
    ITEM = "item"
    LEGACY_ITEM = "catalog_item_id"
    WIDTH = "width_m"
    HEIGHT = "height_m"
    OFFSET = "offset_m"
    SILL = "sill_m"


class IntentValue(BaseModel):
    model_config = FROZEN_CONFIG


class IntentRefusal(IntentValue):
    status: RefusalCode = RefusalCode.NEEDS_INPUT
    reason: Reason
    fields: tuple[str, ...]


class Conflict(Exception):
    """Прервать сборку до публикации частичного результата."""

    def __init__(self, reason: Reason, *fields: str):
        self.refusal = IntentRefusal(reason=reason, fields=fields)
        super().__init__(reason, *fields)


class BriefOptions(IntentValue):
    photo: bytes | None = None
    turns: tuple[str, ...] = ()


class IntentContext(IntentValue):
    graph: RoomGraph
    north_azimuth_deg: float | None = Field(allow_inf_nan=False)
    room_names: tuple[tuple[str, str], ...] = ()
    opening_rooms: tuple[tuple[str, str], ...] = ()
    registry: StyleRegistry | None = None


class Size(IntentValue):
    width_m: float = Field(gt=0, allow_inf_nan=False)
    height_m: float = Field(gt=0, allow_inf_nan=False)


class Target(IntentValue):
    wall_id: str
    room_id: str | None


class Clause(IntentValue):
    action: Action
    side: Side | None
    room: str | None
    exception: str | None
    size: Size | None


class BoundClause(Clause):
    targets: tuple[Target, ...]


class SharedIntent(IntentValue):
    wing_storeys: tuple[tuple[str, int], ...]
    roof_request: RoofKind | None


class ParsedBrief(SharedIntent):
    clauses: tuple[Clause, ...]
    style_profile_id: int = Field(ge=1, le=24)
    palette: PaletteSpec
    texture: TextureSpec
    has_attic: bool
    photo_reference_sha256: str
    user_overrides: tuple[UserOverride, ...]


class ResolvedIntent(SharedIntent):
    spec: HouseSpec
    clauses: tuple[BoundClause, ...]
    recipe: tuple[ResolvedRecipeEntry, ...]
    warnings: tuple[WarningCode, ...]
    hard_catalog_ids: tuple[int, ...]

    @property
    def exact_openings(self) -> tuple[BoundClause, ...]:
        return tuple(c for c in self.clauses if c.size is not None)
