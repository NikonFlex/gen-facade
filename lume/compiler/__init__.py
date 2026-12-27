"""Ярус 3: компиляция промежуточного представления в граф ограничений."""

from lume.contracts import ConstraintGraph, RoomGraph, SceneIR


def compile_constraints_stub(scene: SceneIR, rooms: RoomGraph) -> ConstraintGraph:
    """Контрактная заглушка компиляции ограничений трёх тактов."""
    summary = f"{scene.scene_id}->{len(rooms.rooms)}rooms"
    raise NotImplementedError(f"compile_constraints_stub awaiting compiler ({summary})")


__all__ = ["compile_constraints_stub"]
