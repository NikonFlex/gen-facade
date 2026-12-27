"""Общий чертёж для SVG и PDF. Координаты в миллиметрах от левого верхнего угла."""

from dataclasses import dataclass, field
from math import ceil
from xml.etree import ElementTree

import shapely

from lume.cad.model import Elevation, ExportInputs, Part, Path2, filling
from lume.contracts.enums import PresentationBiome
from lume.contracts.results import A3_HEIGHT_MM, A3_WIDTH_MM, FacadeSheet

LEFT, BORDER = 20, 5
STAMP_W, STAMP_H = 185, 40
INK = "#223342"
WALL = "#eee5d7"
ROOF = "#738697"
GLASS = "#bcdce6"
WOOD = "#ac7152"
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


def _windows(panel: Panel, plot: Plot, view: Elevation, data: ExportInputs) -> None:
    for hole in view.holes:
        x = plot.x + hole.offset_m * plot.scale
        y = plot.y - (hole.sill_m + hole.height_m) * plot.scale
        w, h = hole.width_m * plot.scale, hole.height_m * plot.scale
        door = filling(data, hole) is Part.DOOR
        panel.box((x, y, w, h), WOOD if door else GLASS, **{"data-opening": hole.opening_id})
        if door:
            panel.strokes.append(Stroke(((x + w * 0.7, y + h * 0.55), (x + w * 0.9, y + h * 0.55))))
        else:
            panel.strokes.append(Stroke(((x + w / 2, y), (x + w / 2, y + h))))
            panel.strokes.append(Stroke(((x, y + h / 3), (x + w, y + h / 3))))


def _envelope(panel: Panel, plot: Plot, view: Elevation, data: ExportInputs) -> None:
    # Скат в профиль даёт отрезок. Объединение сохраняет его и убирает швы триангуляции.
    faces = [
        shapely.MultiPoint([view.project(p) for p in tri]).convex_hull
        for tri in data.roof_triangles
    ]
    for part in shapely.get_parts(shapely.union_all(faces, grid_size=1e-8)):
        edge = part.exterior if isinstance(part, shapely.Polygon) else part
        panel.strokes.append(Stroke(plot.path(tuple(edge.coords)), ROOF, {"data-roof": "1"}))
    w, h = view.record.width_m, view.record.height_m
    panel.box((plot.x, plot.y - h * plot.scale, w * plot.scale, h * plot.scale), WALL)
    panel.strokes.append(Stroke(plot.path(((0, 0), *view.traces.plinth, (w, 0))), ROOF))
    _windows(panel, plot, view, data)
    panel.strokes.append(Stroke(plot.path(view.traces.drain)))
    if view.traces.snow_guard:
        panel.strokes.append(Stroke(plot.path(view.traces.snow_guard)))


def _view(view: Elevation, plot: Plot, sheet: FacadeSheet, data: ExportInputs) -> Panel:
    panel = Panel(view.record.wall_id)
    w = view.record.width_m
    ground = min(z for _, z in view.traces.plinth)
    top = max(p[2] for tri in data.roof_triangles for p in tri)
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
    _envelope(panel, plot, view, data)
    _stacks(panel, plot, view, (sheet, data))
    for level in sorted({0.0, view.record.height_m, top, ground}):
        x, y = plot.x + w * plot.scale, plot.y - level * plot.scale
        panel.strokes.append(Stroke(((x, y), (x + 3, y), (x + 4, y - 1), (x + 18, y - 1))))
        panel.labels.append(Label(x + 5, y - 1.6, f"{level:+.3f}" if level else "0.000", 2.7))
    panel.labels.append(Label(plot.x, base + 10, f"Фасад {panel.wall_id}", 4.5))
    return panel


def _stacks(panel: Panel, plot: Plot, view: Elevation, source: tuple[FacadeSheet, ExportInputs]):
    sheet, data = source
    for stack in sheet.roof_stacks:
        s, z = view.project(data.stack_bases[stack.stack_id])
        width = data.stack_width_m
        high = z + stack.height_above_roof_m
        panel.box(
            (
                plot.x + (s - width / 2) * plot.scale,
                plot.y - high * plot.scale,
                width * plot.scale,
                (high - z) * plot.scale,
            ),
            ROOF,
        )


def pages(sheet: FacadeSheet, data: ExportInputs, views: list[Elevation]) -> list[Page]:
    holes = data.plan.openings
    # В узкой полосе слева от штампа помещаются шесть строк.
    count = 1 if len(holes) <= 6 else 1 + ceil(len(holes) / 168)
    result = [[_frame(sheet, n + 1, count)] for n in range(count)]
    rows = ceil(len(views) / 2)
    cell = 230 / rows
    for i, v in enumerate(views):
        projected = [v.project(p) for tri in data.roof_triangles for p in tri]
        left = min(0.0, min(s for s, _ in projected))
        right = max(v.record.width_m, max(s for s, _ in projected))
        high = max(
            [z for _, z in projected]
            + [v.record.height_m]
            + [data.stack_bases[t.stack_id][2] + t.height_above_roof_m for t in sheet.roof_stacks]
        )
        low = min(z for _, z in v.traces.plinth)
        scale = min(155 / (right - left), (cell - 32) / (high - low))
        x = 35 + 195 * (i % 2) + (155 - (right + left) * scale) / 2
        y = 10 + (i // 2) * cell + (cell - 12 + (high + low) * scale) / 2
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
    for panel in page:
        group = ElementTree.SubElement(root, "g")
        if panel.wall_id:
            group.set("data-wall", panel.wall_id)
        for stroke in panel.strokes:
            _svg_stroke(group, stroke)
        for label in panel.labels:
            ElementTree.SubElement(
                group,
                "text",
                x=str(label.x),
                y=str(label.y),
                fill=INK,
                **{"font-size": str(label.size), "font-family": "sans-serif"},
            ).text = label.text
    return ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)


def _svg_stroke(group, stroke: Stroke) -> None:
    attrs = {"stroke": INK, "stroke-width": "0.25", "fill": stroke.fill if stroke.fill else "none"}
    attrs.update(stroke.attrs)
    if stroke.rect:
        x, y, w, h = map(str, stroke.rect)
        ElementTree.SubElement(group, "rect", attrs, x=x, y=y, width=w, height=h)
    else:
        points = " ".join(f"{x},{y}" for x, y in stroke.points)
        ElementTree.SubElement(group, "polyline", attrs, points=points)
