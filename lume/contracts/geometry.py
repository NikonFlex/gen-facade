"""Геометрические и ограничивающие IR-контракты: SceneIR, Lattice, Graph и RayTable."""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, Field, model_validator

from lume.contracts.base import FROZEN_CONFIG, SCHEMA_VERSION, Transform4x4
from lume.contracts.enums import OpeningShape, RhythmMode, RoofKind, ShadingClass


class WallTerrain(BaseModel):
    """Абсолютная отметка грунта у конкретной стены."""

    model_config = FROZEN_CONFIG

    wall_id: str
    z_terrain_m: float


class ShadingElement(BaseModel):
    """Затеняющий элемент сцены с ослаблением в промилле."""

    model_config = FROZEN_CONFIG

    element_id: str
    shading_class: ShadingClass
    attenuation_permille: int = Field(ge=0, le=1000)


class SceneIR(BaseModel):
    """Собранная сцена дома в системе координат от чистого пола первого этажа."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    scene_id: str
    z_floor0_abs_m: float
    h_plinth_min_m: float = Field(ge=0)
    plinth_ref_m: float = Field(ge=0)
    wall_terrains: tuple[WallTerrain, ...]
    roof_kind: RoofKind
    shading_elements: tuple[ShadingElement, ...]
    ifc_transform: Transform4x4
    genplan3d_transform: Transform4x4

    @model_validator(mode="after")
    def _check_plinth_clearance(self) -> SceneIR:
        low = [
            terrain.wall_id
            for terrain in self.wall_terrains
            if self.z_floor0_abs_m - terrain.z_terrain_m < self.h_plinth_min_m
        ]
        if low:
            raise ValueError(f"высота цоколя стен {low} ниже минимума")
        return self


def legacy_y_from_floor0(y_from_floor0_m: float, plinth_ref_m: float) -> float:
    """Перевести вертикальную координату от отметки ±0.000 к старой базе цоколя."""
    return y_from_floor0_m + plinth_ref_m


class OpeningCandidate(BaseModel):
    """Кандидат проёма в дискретной решётке выбора."""

    model_config = FROZEN_CONFIG

    candidate_id: str
    shape: OpeningShape
    width_m: float = Field(gt=0)
    height_m: float = Field(gt=0)
    is_mandatory: bool


class CandidateSlot(BaseModel):
    """Слот фасада с перечнем допустимых кандидатов."""

    model_config = FROZEN_CONFIG

    slot_id: str
    candidates: tuple[OpeningCandidate, ...]


class CandidateLattice(BaseModel):
    """Дискретная решётка кандидатов с криптографическим хешем."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    slots: tuple[CandidateSlot, ...]
    lattice_hash: str


def cap_candidate_pool(
    items: Sequence[OpeningCandidate], cap: int
) -> tuple[OpeningCandidate, ...]:
    """Ограничить размер пула кандидатов, никогда не вытесняя обязательные."""
    mandatory = [item for item in items if item.is_mandatory]
    optional = [item for item in items if not item.is_mandatory]
    room = max(0, cap - len(mandatory))
    return tuple([*mandatory, *optional[:room]])


class WallRhythm(BaseModel):
    """Ритм вертикальных осей одной стены для второго такта компилятора."""

    model_config = FROZEN_CONFIG

    wall_id: str
    rhythm_mode: RhythmMode
    axes_m: tuple[float, ...]


class SlotFactor(BaseModel):
    """Размер домена фактора слота для третьего такта компилятора."""

    model_config = FROZEN_CONFIG

    slot_id: str
    domain_size: int = Field(ge=1)


class ConstraintGraph(BaseModel):
    """Скомпилированный граф ограничений трёх тактов."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    graph_id: str
    wing_horizons_tact1: tuple[str, ...]
    wall_rhythms_tact2: tuple[WallRhythm, ...]
    slot_factors_tact3: tuple[SlotFactor, ...]
    active_room_count: int = Field(ge=0)
    max_separator_width: int = Field(ge=0)


class RayEntry(BaseModel):
    """Запись освещённости слота в целочисленных микролюксах."""

    model_config = FROZEN_CONFIG

    slot_id: str
    flux_ulx: int = Field(ge=0)
    local_attenuation_permille: int = Field(ge=0, le=1000)
    class3_shade_ulx: int = Field(ge=0)
    critical_neighbor_height_m: float | None = None


class RayTable(BaseModel):
    """Квантованная таблица лучей с шагом delta_ulx."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    delta_ulx: int = Field(gt=0)
    entries: tuple[RayEntry, ...]


def _check_bin_inputs(value_ulx: int, delta_ulx: int) -> None:
    if value_ulx < 0 or delta_ulx <= 0:
        raise ValueError("требуется value_ulx >= 0 и delta_ulx > 0")


def inner_bin(value_ulx: int, delta_ulx: int) -> int:
    """Нижняя целочисленная граница бина (floor)."""
    _check_bin_inputs(value_ulx, delta_ulx)
    return value_ulx // delta_ulx


def outer_bin(value_ulx: int, delta_ulx: int) -> int:
    """Верхняя целочисленная граница бина (ceil)."""
    _check_bin_inputs(value_ulx, delta_ulx)
    return (value_ulx + delta_ulx - 1) // delta_ulx
