"""Типы, перечисления и физические пределы для гибридного русского парсера (gf#862)."""

from dataclasses import dataclass
from enum import StrEnum

STRUCT_FLAGS = (
    "has_forbid",
    "has_except",
    "has_round",
    "has_full_span",
    "has_spacing",
    "has_conflict",
    "has_impossible",
    "refusal",
)

MIN_WINDOW_W_M = 0.30
MAX_WINDOW_W_M = 8.0
MIN_WINDOW_H_M = 0.30
MAX_WINDOW_H_M = 4.50
MIN_SPACING_MM = 15.0
MAX_SPACING_MM = 600.0
MAX_LUX = 2000.0
MAX_RAYS = 201.0
MIN_PIER_GAP_M = 0.45


class ConstraintPolarity(StrEnum):
    REQUIRE = "require"
    FORBID = "forbid"
    EXCEPT = "except"


class OverrideKind(StrEnum):
    ROUND_WINDOW = "round_window"
    FULL_SPAN_GLAZING = "full_span_glazing"
    TEXTURE_SPACING = "texture_spacing"


class RefusalCode(StrEnum):
    NONE = "none"
    IMPOSSIBLE_SIZE = "impossible_size"
    CONFLICTING_CLAUSE = "conflicting_clause"


class NumberKind(StrEnum):
    WIDTH_M = "width_m"
    HEIGHT_M = "height_m"
    SILL_M = "sill_m"
    GAP_M = "gap_m"
    PLINTH_M = "plinth_m"
    SPACING_MM = "spacing_mm"
    LUX = "lux"
    RAYS = "rays"


class UnitKind(StrEnum):
    MM = "mm"
    CM = "cm"
    M = "m"
    LUX = "lux"
    RAYS = "rays"


class RoomType(StrEnum):
    LIVING = "living"
    BEDROOM = "bedroom"
    KITCHEN = "kitchen"
    BATH = "bath"
    ENTRY = "entry"
    STAIR = "stair"
    ANY = "any"


class WallSide(StrEnum):
    FRONT = "front"
    BACK = "back"
    LEFT = "left"
    RIGHT = "right"
    ANY = "any"


@dataclass(frozen=True)
class RoomNode:
    node_id: str
    room_type: RoomType
    wall_side: WallSide
    length_m: float


@dataclass(frozen=True)
class NumericConstraint:
    kind: NumberKind
    unit: UnitKind
    min_val: float | None
    max_val: float | None


@dataclass(frozen=True)
class Clause:
    text: str
    polarity: ConstraintPolarity
    feature: str | None = None
    override: OverrideKind | None = None


@dataclass(frozen=True)
class SceneConstraintSpec:
    text: str
    clauses: list[Clause]
    numbers: list[NumericConstraint]
    overrides: list[OverrideKind]
    has_forbid: bool
    has_except: bool
    has_conflict: bool
    has_impossible: bool
    refusal: RefusalCode

    def flag_vector(self) -> list[int]:
        return [
            int(self.has_forbid),
            int(self.has_except),
            int(OverrideKind.ROUND_WINDOW in self.overrides),
            int(OverrideKind.FULL_SPAN_GLAZING in self.overrides),
            int(OverrideKind.TEXTURE_SPACING in self.overrides),
            int(self.has_conflict),
            int(self.has_impossible),
            int(self.refusal is not RefusalCode.NONE),
        ]
