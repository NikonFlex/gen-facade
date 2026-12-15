"""Контракт шага 1 для создания, итеративных правок и честного отказа (gf#573).

Единая схема ответа `Step1Response` описывает минимальную дельту параметров дома (`Step1Patch`),
точечные операции со стенами (`WallOp`), список неподдерживаемых пожеланий (`unsupported`) и
человекочитаемый ответ (`reply`). Эта же схема служит целевым форматом для обучения LoRA шага 1.
"""

from genfacade.models._ontology_gen import (
    DoorKind,
    MaterialPatch,
    PorchPatch,
    Step1Patch,
    Step1Response,
    WallOp,
    WallOpKind,
)
from genfacade.schema import NONE_KIND, ElementClass, FacadeSheet, WorldSide

__all__ = [
    "DoorKind", "MaterialPatch", "PorchPatch", "Step1Patch", "Step1Response",
    "WallOp", "WallOpKind", "extract_step1_state",
]

SIDE_CODE: dict[WorldSide, str] = {
    WorldSide.NORTH: "N",
    WorldSide.SOUTH: "S",
    WorldSide.EAST: "E",
    WorldSide.WEST: "W",
}


def extract_step1_state(sheet: FacadeSheet) -> dict[str, object]:
    """Компактный JSON текущего состояния дома: подаётся на вход шага 1 при редактировании."""
    spec = sheet.spec
    sides = []
    for facade in sheet.facades:
        world = WorldSide.of(facade.side.orientation)
        windows = sum(1 for e in facade.elements if e.cls is ElementClass.WINDOW)
        doors = sum(1 for e in facade.elements if e.cls is ElementClass.DOOR)
        sides.append({
            "index": facade.side.index,
            "world_side": world.value,
            "code": SIDE_CODE[world],
            "length_m": round(facade.side.length_m, 2),
            "has_entrance": facade.side.has_entrance,
            "windows": windows,
            "doors": doors,
        })
    return {
        "style": spec.style,
        "floors": spec.floors,
        "wing_floors": spec.wing_floors,
        "roof_kind": spec.roof.kind.value,
        "roof_pitch_deg": spec.roof.pitch_deg,
        "gable_over_entrance": spec.gable_over_entrance,
        "materials": {m.id: {"kind": m.kind, "color": m.color} for m in spec.materials},
        "accent_trim": spec.accent_trim,
        "glazing_density": spec.glazing_density,
        "front_symmetry": spec.front_symmetry,
        "window_grid": spec.window_grid,
        "door_kind": spec.trim.door,
        "door_color": spec.door_color,
        "shutters": spec.trim.shutters != NONE_KIND,
        "casing": spec.trim.casing != NONE_KIND,
        "canopy": spec.trim.canopy,
        "porch_roof": bool(spec.porch_roofs),
        "gutters": spec.gutters,
        "chimneys": len(spec.chimneys),
        "skylights": spec.skylights,
        "dormers": len(spec.dormers),
        "sides": sides,
    }
