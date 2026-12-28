"""Открытый навес внутри пятна хозяйственной постройки."""

from dataclasses import dataclass

import shapely

from lume.cad import landscape, roof_dormers
from lume.cad.palette import srgb
from lume.contracts import MaterialKind, RoofKind
from lume.contracts.style_palettes import get_style_rule


@dataclass(frozen=True)
class Cover:
    kind: RoofKind
    rise: float
    color: str
    material: MaterialKind
    bounds: tuple[float, float, float, float]
    high: float

    def level(self, a, b):
        x, y, u, v = self.bounds
        across = abs(2 * (a - x) / (u - x) - 1)
        if self.kind is RoofKind.SHED:
            across = (v - b) / (v - y)
        elif self.kind is RoofKind.HIP:
            across = max(across, abs(2 * (b - y) / (v - y) - 1))
        return self.high - self.rise * across

    def panels(self):
        x, y, u, v = self.bounds
        middle = (x + u) / 2
        if self.kind is RoofKind.SHED:
            yield shapely.box(x, y, u, v)
        elif self.kind is RoofKind.HIP:
            mid = middle, (y + v) / 2
            for edge in shapely.get_segments(shapely.box(x, y, u, v).exterior):
                yield shapely.Polygon([*edge.coords, mid])
        else:
            yield shapely.box(x, y, middle, v)
            yield shapely.box(middle, y, u, v)

    def mesh(self):
        def surface(a, b, d):
            return a, b, self.level(a, b) - d

        return tuple(
            tri for panel in self.panels() for tri in roof_dormers.prism(panel, surface, 0.10)
        )


def design(f, yard, ground, style):
    x, y, u, v = f.shape.bounds
    gap = abs(landscape.entry_axis(yard) - (x + u) / 2)
    height = min(ground(a, b) for a, b in f.shape.exterior.coords) + f.depth
    # Просвет и подъём зависят от удаления навеса от входа.
    rng = landscape.seeded(f"{yard.site.site_id}/shelter/{style}")
    allowance = min(0.12, gap * 0.007) + 0.06 * rng.random()
    if style in landscape.MODERN_PROFILES:
        kind, rise = RoofKind.SHED, 0.12
    elif style in landscape.WOODLAND:
        kind, rise = RoofKind.GABLE, 0.45
    elif style in landscape.FORMAL:
        kind, rise = RoofKind.HIP, 0.39
    elif style in landscape.SOUTHERN:
        kind, rise = RoofKind.HIP, 0.24
    else:
        kind, rise = RoofKind.GABLE, 0.31
    rule = get_style_rule(style) if style else None
    color = srgb(rule.roof_color) if rule else "#596368"
    material = rule.roof_material if rule else MaterialKind.STANDING_SEAM
    return Cover(kind, rise + allowance, color, material, f.shape.bounds, height)
