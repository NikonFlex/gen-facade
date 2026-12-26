"""Блок 1 gf#863: безвесовая циклическая FGW-метрика структурного сходства домов."""

from .fgw import (
    FGW_ALPHA,
    FLOOR_HEIGHT_M,
    SINKHORN_EPS,
    WALL_MASS_SHARE,
    WINDOW_MASS_SHARE,
    HouseGraph,
    build_graph,
    distance,
    fgw_details,
    project_transport_plan,
)

__all__ = [
    "FGW_ALPHA",
    "FLOOR_HEIGHT_M",
    "SINKHORN_EPS",
    "WALL_MASS_SHARE",
    "WINDOW_MASS_SHARE",
    "HouseGraph",
    "build_graph",
    "distance",
    "fgw_details",
    "project_transport_plan",
]
