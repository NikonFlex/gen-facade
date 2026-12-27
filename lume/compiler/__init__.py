"""Ярус 3: компиляция промежуточного представления в граф ограничений."""

from lume.compiler.bindings import CompileContext
from lume.compiler.detailing import compile_facade_details
from lume.compiler.drawing import SheetOptions
from lume.compiler.factors import CompileLimits
from lume.compiler.graph import Compilation, compile_constraints
from lume.compiler.solution import Solution, compile_solution
from lume.contracts import ConstraintGraph, RoomGraph, SceneIR


def compile_constraints_stub(scene: SceneIR, rooms: RoomGraph) -> ConstraintGraph:
    """Контрактная заглушка компиляции ограничений трёх тактов."""
    summary = f"{scene.scene_id}->{len(rooms.rooms)}rooms"
    raise NotImplementedError(f"compile_constraints_stub awaiting compiler ({summary})")


__all__ = [
    "compile_constraints_stub",
    "compile_facade_details",
    "CompileContext",
    "CompileLimits",
    "Compilation",
    "compile_constraints",
    "SheetOptions",
    "Solution",
    "compile_solution",
]
