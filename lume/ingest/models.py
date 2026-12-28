"""Явная схема метрического JSON и дополнительные данные на границе IR."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO

import numpy
from pydantic import BaseModel, Field

from lume import contracts
from lume.contracts.base import FROZEN_CONFIG


def decode_pixels(payload: bytes) -> numpy.ndarray:
    """Pillow нужен только стандартному адаптеру. True означает тёмную стену."""
    from PIL import Image

    with Image.open(BytesIO(payload), formats=("PNG", "JPEG")) as image:
        return numpy.asarray(image.convert("L")) < 128


@dataclass(frozen=True)
class PlanOptions:
    full_storeys: int = 1
    has_attic: bool = False
    storey_height_m: float = 3.25
    seam_px: float = 2
    raster_decoder: Callable[[bytes], numpy.ndarray] = decode_pixels


class InputRefusal(BaseModel):
    model_config = FROZEN_CONFIG
    status: contracts.SearchStatus = Field(default=contracts.SearchStatus.NEEDS_INPUT, frozen=True)
    code: contracts.RefusalCode
    reason: str


class PlanInput(BaseModel):
    """warnings перечисляет окна, пересечённые перегородками."""

    model_config = FROZEN_CONFIG
    plan: contracts.PlanIR
    room_graph: contracts.RoomGraph
    door_opening_ids: frozenset[str]
    warnings: tuple[str, ...]


class RoomTopology(BaseModel):
    model_config = FROZEN_CONFIG
    rooms: tuple[contracts.RoomNode, ...] = ()
    adjacencies: tuple[tuple[str, str], ...] = ()


class Partition(contracts.ForbiddenZone):
    storey_index: int = Field(default=1, ge=1, le=2)
    reason: contracts.ForbiddenReason = contracts.ForbiddenReason.INTERIOR_PARTITION


class Aperture(contracts.PlanOpening):
    is_main_entrance: bool = False


class MetricPlan(BaseModel):
    model_config = FROZEN_CONFIG
    plan_id: str = "house"
    building_kind: contracts.BuildingKind = contracts.BuildingKind.COTTAGE
    full_storeys: int | None = None
    wings: tuple[contracts.WingSpec, ...] | None = None
    walls: tuple[contracts.WallSegment, ...]
    openings: tuple[Aperture, ...] = ()
    door_opening_ids: frozenset[str] = frozenset()
    partitions: tuple[Partition, ...] = ()
    rooms: RoomTopology = RoomTopology()


type XY = tuple[float, float]


def segments(points: list[XY]) -> tuple[contracts.WallSegment, ...]:
    vertices = [contracts.Point2D(x=x, y=y) for x, y in points]
    return tuple(
        contracts.WallSegment(
            wall_id=f"w{i}", wing_id="main", start=start, end=vertices[(i + 1) % len(vertices)]
        )
        for i, start in enumerate(vertices)
    )


def main_wing(options: PlanOptions, height: float) -> contracts.WingSpec:
    return contracts.WingSpec(
        wing_id="main",
        role=contracts.WingRole.MAIN,
        full_storeys=options.full_storeys,
        has_attic=options.has_attic,
        eave_height_m=height,
    )


def finite(text: str) -> float:
    number = float(text)
    if not math.isfinite(number):
        raise ValueError(f"Expected finite number, received {text}")
    return number
