"""Ярус 2: трассировка лучей и геометрические запросы видимости."""

from lume.contracts import CandidateLattice, RayTable, SceneIR


def build_ray_table_stub(scene: SceneIR, lattice: CandidateLattice) -> RayTable:
    """Контрактная заглушка расчёта таблицы лучей."""
    info = f"{scene.scene_id}:{lattice.lattice_hash[:8]}"
    raise NotImplementedError(f"build_ray_table_stub awaiting rays wave ({info})")


__all__ = ["build_ray_table_stub"]
