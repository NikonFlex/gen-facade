"""Общий чертёж для SVG и PDF. Координаты в миллиметрах от левого верхнего угла."""

from dataclasses import dataclass, field
from math import ceil
from xml.etree import ElementTree

import shapely

from lume.cad import architecture, hatches, roof
from lume.cad.model import Elevation, ExportInputs, Path2, eave_z
from lume.cad.palette import lit, shade
from lume.contracts.enums import PresentationBiome
from lume.contracts.results import A3_HEIGHT_MM, A3_WIDTH_MM, FacadeSheet

LEFT, BORDER = 20, 5
STAMP_W, STAMP_H = 185, 40
INK = "#223342"
BIOMES = {
    PresentationBiome.TEMPERATE_MEADOW: "#9ebc84",
    PresentationBiome.PINE_FOREST: "#537f73",
    PresentationBiome.BIRCH_GROVE: "#b0c890",
    PresentationBiome.COASTAL_DUNE: "#dbc493",
    PresentationBiome.ALPINE_SLOPE: "#97a8a2",
    PresentationBiome.STEPPE: "#c9ad66",
    PresentationBiome.URBAN_COURTYARD: "#adb5bf",
    PresentationBiome.SUBURBAN_LAWN: "#7cab65",
    PresentationBiome.RIVERBANK: "#75b4bd",
    PresentationBiome.HILLSIDE_TERRACE: "#a6aa73",
    PresentationBiome.AUTUMN_PARK: "#c58956",
    PresentationBiome.WINTER_SNOW: "#d9e8f4",
}
type Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Label:
    x: float
    y: float
    text: str
    size: float = 3.2


@dataclass(frozen=True)
class Stroke:
    points: Path2
    fill: str = ""
    attrs: dict[str, str] = field(default_factory=dict)
    rect: Box | None = None
    ink: str = INK
    width: float = 0.25
    holes: tuple[Path2, ...] = ()


@dataclass
class Panel:
    wall_id: str = ""
    strokes: list[Stroke] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)

    def box(self, box: Box, fill: str = "", **attrs: str) -> None:
        x, y, w, h = box
        corners = ((x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y))
        self.strokes.append(Stroke(corners, fill, attrs, box))


type Page = list[Panel]


def _frame(sheet: FacadeSheet, n: int, total: int) -> Panel:
    panel = Panel()
    right, bottom = A3_WIDTH_MM - BORDER, A3_HEIGHT_MM - BORDER
    x, y = right - STAMP_W, bottom - STAMP_H
    panel.box((LEFT, BORDER, right - LEFT, bottom - BORDER), id="frame")
    panel.box((x, y, STAMP_W, STAMP_H), id="stamp")
    panel.strokes.extend(
        [Stroke(((x, y + 13), (right, y + 13))), Stroke(((x + 140, y), (x + 140, bottom)))]
    )
    panel.labels.extend(
        [
            Label(x + 5, y + 9, "LUME   /   АР     " + sheet.sheet_id, 4),
            Label(x + 145, y + 9, f"Лист {n} из {total}", 4),
            Label(x + 5, y + 30, "Фасады" if n == 1 else "Ведомость проёмов", 6),
            Label(x + 145, y + 28, "А3   /   м", 4),
        ]
    )
    return panel


def _schedule(panel: Panel, holes, y: float) -> None:
    panel.labels.append(Label(26, y, "Ведомость проёмов     /     Ш × В, м", 4))
    for i, hole in enumerate(holes):
        row = y + 6 + 5 * (i % 42)
        col = 26 + 95 * (i // 42)
        panel.strokes.append(Stroke(((col, row + 1), (col + 90, row + 1))))
        panel.labels.extend(
            [
                Label(col, row, hole.opening_id),
                Label(col + 30, row, hole.wall_id),
                Label(col + 52, row, f"{hole.width_m:g} × {hole.height_m:g}"),
            ]
        )


@dataclass(frozen=True)
class Plot:
    x: float
    y: float
    scale: float

    def path(self, points: Path2) -> Path2:
        return tuple((self.x + s * self.scale, self.y - z * self.scale) for s, z in points)


def metadata(name, kind, material):
    return {"data-element-id": name, "data-kind": kind, "data-material": material}


def paint(panel, plot, layer, mode):
    fill = lit(layer.color, mode)
    attrs = metadata(layer.name, layer.kind, layer.material) | layer.attrs
    for shape in shapely.get_parts(layer.shape):
        if shape.area > 1e-9:
            holes = tuple(plot.path(ring.coords) for ring in shape.interiors)
            path = plot.path(shape.exterior.coords)
            panel.strokes.append(Stroke(path, fill, attrs, width=0.13, holes=holes))
    if layer.grid and layer.shape.area > 1e-9:
        pen = shade(fill, 0.73)
        tags = metadata(layer.name, "hatch", layer.material)
        for line in hatches.lines(layer.shape, layer.material, layer.grid):
            panel.strokes.append(Stroke(plot.path(line.coords), attrs=tags, ink=pen, width=0.095))


def _visible_stacks(view, sheet, data):
    limit = roof.OVERHANG_M
    for stack in architecture.stacks(sheet, data):
        s, _ = view.project((stack.center_xy_m.x, stack.center_xy_m.y, 0))
        if -limit <= s <= view.record.width_m + limit:
            yield stack, s


def _envelope(panel, plot, view, source):
    sheet, data = source
    for layer in architecture.finishes(view, data):
        paint(panel, plot, layer, data.lighting_mode)
    for face in roof.slopes(view, data):
        paint(panel, plot, face, data.lighting_mode)
    for line in roof.outlines(view, data):
        paint(panel, plot, line, data.lighting_mode)
    dx, dy = view.direction()
    for stack, s in _visible_stacks(view, sheet, data):
        width = abs(dx) * stack.width_m + abs(dy) * stack.depth_m
        for layer in architecture.chimney(stack, s, width):
            paint(panel, plot, layer, data.lighting_mode)
    for layer in architecture.facade(view, data):
        paint(panel, plot, layer, data.lighting_mode)


def _marks(panel, plot, view, source):
    sheet, data = source
    w = view.record.width_m
    h = eave_z(view.record.wall_id, view.record.height_m, data.plan)
    ground = min(z for _, z in view.traces.plinth)
    top = max(p[2] for tri in data.roof_triangles for p in tri)
    floors = next((a.full_storeys for a in data.plan.wings if a.wing_id == view.segment.wing_id), 1)
    levels = {0.0, ground, h, h / floors, top}
    levels.update(s.base_z_m + s.height_above_roof_m for s, _ in _visible_stacks(view, sheet, data))
    proj_r = max((view.project(p)[0] for tri in data.roof_triangles for p in tri), default=w)
    right = min(w + roof.OVERHANG_M, max(w, proj_r))
    x = plot.x + right * plot.scale + 7
    last = -100.0
    for level in sorted(levels, reverse=True):
        y = plot.y - level * plot.scale
        row = max(last + 4, y - 1)
        panel.strokes.append(Stroke(((x - 3, y), (x, y), (x + 2, row), (x + 15, row))))
        panel.strokes.append(Stroke(((x - 1, y - 1), (x, y), (x + 1, y - 1))))
        panel.labels.append(Label(x + 3, row - 0.5, f"{level:+.3f}" if level else "0.000", 2.7))
        last = row
    for i, s in enumerate((0, w), 1):
        cx, cy = plot.path(((s, ground),))[0]
        attrs = metadata(f"axis:{panel.wall_id}:{i}", "axis", "ink")
        ring = shapely.Point(cx, cy + 7).buffer(3)
        panel.strokes.append(Stroke(((cx, cy), (cx, cy + 4)), attrs=attrs))
        panel.strokes.append(Stroke(tuple(ring.exterior.coords), attrs=attrs))
        panel.labels.append(Label(cx - 1, cy + 8, str(i)))


def _view(view: Elevation, plot: Plot, sheet: FacadeSheet, data: ExportInputs) -> Panel:
    panel = Panel(view.record.wall_id)
    w = view.record.width_m
    ground = min(z for _, z in view.traces.plinth)
    base = plot.y - ground * plot.scale
    profile = plot.path(view.traces.plinth)
    end = plot.x + w * plot.scale + 3
    edge = (
        (plot.x - 3, profile[0][1]),
        *profile,
        (end, profile[-1][1]),
        (end, base + 2),
        (plot.x - 3, base + 2),
    )
    panel.strokes.append(Stroke(edge, BIOMES[sheet.biome], {"data-biome": sheet.biome.value}))
    _envelope(panel, plot, view, (sheet, data))
    _marks(panel, plot, view, (sheet, data))
    panel.labels.append(Label(plot.x, base + 15.5, f"Фасад {panel.wall_id}", 3.6))
    return panel


def pages(sheet: FacadeSheet, data: ExportInputs, views: list[Elevation]) -> list[Page]:
    holes = data.plan.openings
    # В узкой полосе слева от штампа помещаются шесть строк.
    count = 1 if len(holes) <= 6 else 1 + ceil(len(holes) / 168)
    result = [[_frame(sheet, n + 1, count)] for n in range(count)]
    rows = ceil(len(views) / 2)
    cell = 230 / rows
    limit = roof.OVERHANG_M
    for i, v in enumerate(views):
        projected = [v.project(p) for tri in data.roof_triangles for p in tri]
        left = max(-limit, min(0.0, min(s for s, _ in projected)))
        right = min(v.record.width_m + limit, max(v.record.width_m, max(s for s, _ in projected)))
        high = max(
            [z for _, z in projected]
            + [v.record.height_m]
            + [t.base_z_m + t.height_above_roof_m + 0.24 for t in architecture.stacks(sheet, data)]
        )
        low = min(z for _, z in v.traces.plinth)
        scale = min(150 / (right - left), (cell - 36) / (high - low))
        x = 35 + 195 * (i % 2) + (150 - (right + left) * scale) / 2
        y = 10 + (i // 2) * cell + (cell - 16 + (high + low) * scale) / 2
        result[0].append(_view(v, Plot(x, y, scale), sheet, data))
    if count == 1:
        _schedule(result[0][0], holes, 255)
    else:
        for i, page in enumerate(result[1:]):
            _schedule(page[0], holes[168 * i : 168 * (i + 1)], 18)
    return result


def svg(page: Page) -> bytes:
    root = ElementTree.Element(
        "svg",
        xmlns="http://www.w3.org/2000/svg",
        width=f"{A3_WIDTH_MM:g}mm",
        height=f"{A3_HEIGHT_MM:g}mm",
        viewBox=f"0 0 {A3_WIDTH_MM:g} {A3_HEIGHT_MM:g}",
    )
    root.attrib.update(metadata("sheet", "sheet", "paper"))
    for panel in page:
        group = ElementTree.SubElement(root, "g")
        if panel.wall_id:
            group.set("data-wall", panel.wall_id)
        key = panel.wall_id or "sheet"
        group.attrib.update(metadata("panel:" + key, "panel", "paper"))
        for i, stroke in enumerate(panel.strokes):
            _svg_stroke(group, stroke, f"{key}:line:{i}")
        for i, label in enumerate(panel.labels):
            ElementTree.SubElement(
                group,
                "text",
                metadata(f"{key}:label:{i}", "label", "ink"),
                x=str(label.x),
                y=str(label.y),
                fill=INK,
                **{"font-size": str(label.size), "font-family": "sans-serif"},
            ).text = label.text
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _svg_stroke(group, stroke: Stroke, key) -> None:
    attrs = {
        "fill-rule": "evenodd",
        "stroke": stroke.ink,
        "stroke-width": str(stroke.width),
        "fill": stroke.fill if stroke.fill else "none",
    }
    attrs.update(metadata(key, "line", "ink"))
    attrs.update(stroke.attrs)
    if stroke.holes:
        paths = [
            "M" + " L".join(f"{x:.4f},{y:.4f}" for x, y in ring) + " Z"
            for ring in (stroke.points, *stroke.holes)
        ]
        ElementTree.SubElement(group, "path", attrs, d=" ".join(paths))
    elif stroke.rect:
        x, y, w, h = map(str, stroke.rect)
        ElementTree.SubElement(group, "rect", attrs, x=x, y=y, width=w, height=h)
    else:
        points = " ".join(f"{x},{y}" for x, y in stroke.points)
        ElementTree.SubElement(group, "polyline", attrs, points=points)
