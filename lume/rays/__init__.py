"""Ярус 2: трассировка лучей и геометрические запросы видимости."""

from lume.contracts import CandidateLattice, RayTable, SceneIR
from lume.rays.geometry import RayOptions, ShadeMesh, SlotFrame
from lume.rays.light import (
    HeightAssessment,
    HeightHit,
    HeightRequest,
    LightStatus,
    Limitation,
    LocalShade,
    Metric,
    RayClass,
    RayEvent,
    evaluate_neighbor_uncertainty,
)
from lume.rays.trace import SlotTrace, build_ray_table, trace_slots


def build_ray_table_stub(scene: SceneIR, lattice: CandidateLattice) -> RayTable:
    """Контрактная заглушка расчёта таблицы лучей."""
    info = f"{scene.scene_id}:{lattice.lattice_hash[:8]}"
    raise NotImplementedError(f"build_ray_table_stub awaiting rays wave ({info})")


__all__ = [
    "HeightAssessment",
    "HeightHit",
    "HeightRequest",
    "LightStatus",
    "Limitation",
    "LocalShade",
    "Metric",
    "RayClass",
    "RayEvent",
    "RayOptions",
    "ShadeMesh",
    "SlotFrame",
    "SlotTrace",
    "build_ray_table",
    "build_ray_table_stub",
    "evaluate_neighbor_uncertainty",
    "trace_slots",
]
