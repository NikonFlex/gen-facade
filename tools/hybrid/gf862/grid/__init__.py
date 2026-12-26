"""Публичный интерфейс Блока 1 gf#862 (Гибкая Архитектурная Решётка и SVG)."""

from tools.hybrid.gf862.grid.codec import decode_house, encode_house
from tools.hybrid.gf862.grid.render import render_walls
from tools.hybrid.gf862.grid.roundtrip import (
    aggregate_roundtrip,
    evaluate_roundtrip,
    read_train_sample,
)
from tools.hybrid.gf862.grid.schema import (
    GRID_STEP_M,
    HEAD_EXCEPTION_M,
    AxisMode,
    ElevationGroup,
    GridPrimitive,
    HouseGrid,
    OpeningShape,
    OpeningType,
    TextureSpec,
    WallAxisPlan,
    WallGrid,
)

__all__ = [
    "GRID_STEP_M",
    "HEAD_EXCEPTION_M",
    "AxisMode",
    "ElevationGroup",
    "GridPrimitive",
    "HouseGrid",
    "OpeningShape",
    "OpeningType",
    "TextureSpec",
    "WallAxisPlan",
    "WallGrid",
    "aggregate_roundtrip",
    "decode_house",
    "encode_house",
    "evaluate_roundtrip",
    "read_train_sample",
    "render_walls",
]
