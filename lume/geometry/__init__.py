"""Ярус 2: детерминированные геометрические примитивы фасадов."""

from lume.contracts import HouseSpec, PlanIR, SceneIR, SiteIR
from lume.geometry.axes import SlotFrame
from lume.geometry.envelope import RoofOptions, Surface, SurfaceKind, WingRoof
from lume.geometry.lattice import (
    ExactSize,
    LatticeBuild,
    LatticeOptions,
    Placement,
    build_candidate_lattice,
    decode_openings,
)
from lume.geometry.scene import SceneBuild, SceneOptions, build_scene, floor0_from_legacy_y
from lume.geometry.terrain import TerrainProfile


def build_scene_stub(plan: PlanIR, site: SiteIR, spec: HouseSpec) -> SceneIR:
    """Контрактная заглушка сборки сцены здания."""
    detail = f"{plan.plan_id}/{site.site_id}/{spec.house_id}"
    raise NotImplementedError(f"build_scene_stub awaiting geometry wave ({detail})")


__all__ = [
    "ExactSize",
    "LatticeBuild",
    "LatticeOptions",
    "Placement",
    "RoofOptions",
    "SceneBuild",
    "SceneOptions",
    "SlotFrame",
    "Surface",
    "SurfaceKind",
    "TerrainProfile",
    "WingRoof",
    "build_candidate_lattice",
    "build_scene",
    "build_scene_stub",
    "decode_openings",
    "floor0_from_legacy_y",
]
