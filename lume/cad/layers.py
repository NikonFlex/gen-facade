"""Сечение детали в локальных координатах. front — вынос наружу от стены."""

from dataclasses import dataclass, field

import shapely
from shapely import Polygon

from lume.contracts.enums import MaterialKind, TextureOrientation

PAVING_DEPTH = 0.045

type Grid = tuple[float, TextureOrientation, float]


@dataclass(frozen=True)
class Layer:
    name: str
    kind: str
    shape: shapely.Geometry
    color: str
    front: float = 0.04
    depth: float = 0.04
    material: MaterialKind = MaterialKind.TIMBER_CLADDING
    grid: Grid | None = None
    attrs: dict[str, str] = field(default_factory=dict)


def polygon(points):
    return Polygon([(p.x, p.y) for p in points])


def texture(material):
    pitch = {
        MaterialKind.BRICK: 0.085,
        MaterialKind.STANDING_SEAM: 0.48,
        MaterialKind.METAL_PANEL: 0.55,
        MaterialKind.CERAMIC_TILE: 0.22,
        MaterialKind.SLATE: 0.18,
        MaterialKind.CONCRETE: 1.2,
    }
    return (pitch[material] if material in pitch else 0.27, TextureOrientation.HORIZONTAL, 0.0)
