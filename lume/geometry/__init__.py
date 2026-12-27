"""Ярус 2: детерминированные геометрические примитивы фасадов."""

from lume.contracts import HouseSpec, PlanIR, SceneIR, SiteIR


def build_scene_stub(plan: PlanIR, site: SiteIR, spec: HouseSpec) -> SceneIR:
    """Контрактная заглушка сборки сцены здания."""
    detail = f"{plan.plan_id}/{site.site_id}/{spec.house_id}"
    raise NotImplementedError(f"build_scene_stub awaiting geometry wave ({detail})")


__all__ = ["build_scene_stub"]
