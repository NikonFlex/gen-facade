"""Общий чертёж для SVG и PDF. Координаты в миллиметрах от левого верхнего угла."""

from dataclasses import dataclass, replace
from math import ceil
from xml.etree import ElementTree

import shapely

from lume.cad import architecture, gost_sheet, hatches, ortho, roof
from lume.cad.gost_sheet import BORDER, INK, LEFT, STAMP_H, STAMP_W, Label, Page, Panel, Stroke
from lume.cad.model import Elevation, ExportInputs, Path2, eave_z
from lume.cad.palette import lit, shade
from lume.contracts.enums import PresentationBiome
from lume.contracts.results import A3_HEIGHT_MM, A3_WIDTH_MM, FacadeSheet

__all__ = [
    "BORDER",
    "LEFT",
    "STAMP_W",
    "STAMP_H",
    "INK",
    "Page",
    "Panel",
    "Label",
    "Stroke",
    "Plot",
    "metadata",
    "paint",
    "pages",
    "svg",
]
CELL = 121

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


@dataclass(frozen=True)
class Plot:
    x: float
    y: float
    scale: float
    cosine: float = 1.0

    def path(self, points: Path2) -> Path2:
        return tuple(
            (self.x + s * self.scale * self.cosine, self.y - z * self.scale) for s, z in points
        )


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
        cuts = [
            plot.path(line.coords)
            for line in hatches.lines(layer.shape, layer.material, layer.grid)
        ]
        if cuts:
            pen = shade(fill, 0.73)
            tags = metadata(layer.name, "hatch", layer.material)
            panel.strokes.append(
                Stroke(cuts[0], attrs=tags, ink=pen, width=0.095, holes=tuple(cuts[1:]))
            )


@dataclass(frozen=True)
class Layout:
    low: float
    high: float
    ridge: float
    stacks: tuple

    def plot(self, frame, scale, i):
        width = frame.record.width_m * scale
        x = 113 + 195 * (i % 2) - width / 2
        y = 8 + (i // 2) * CELL + (CELL - 20 + (self.high + self.low) * scale) / 2
        return Plot(x, y, scale)


def _wall(panel, plot, wall, source):
    sheet, data, base = source
    local = replace(plot, x=plot.x + wall.start * plot.scale, cosine=wall.cosine)
    profile = local.path(wall.view.traces.plinth)
    edge = (*profile, (profile[-1][0], base + 0.6), (profile[0][0], base + 0.6))
    panel.strokes.append(Stroke(edge, BIOMES[sheet.biome], {"data-biome": sheet.biome.value}))
    for layer in architecture.finishes(wall.view, data):
        paint(panel, local, layer, data.lighting_mode)
    for layer in architecture.facade(wall.view, data):
        paint(panel, local, layer, data.lighting_mode)


def _levels(panel, plot, levels, width):
    x = plot.x + (width + roof.OVERHANG_M) * plot.scale + 5
    last = -100.0
    for level in sorted(levels, reverse=True):
        y = plot.y - level * plot.scale
        row = max(last + 4, y - 1)
        panel.line(((x - 3, y), (x, y), (x + 2, row), (x + 15, row)), "level")
        panel.line(((x - 1, y - 1), (x, y), (x + 1, y - 1)), "level", 0.3)
        panel.labels.append(Label(x + 3, row - 0.5, f"{level:+.3f}" if level else "0.000", 2.7))
        last = row


def _references(panel, plot, frame, source):
    layout, data = source
    plan = data.plan
    floors = {a.wing_id: a.full_storeys for a in plan.wings}
    levels = {0.0, layout.ridge}
    levels.update(s.base_z_m + s.height_above_roof_m for s in layout.stacks)
    for wall in frame.walls:
        view = wall.view
        h = eave_z(view.record.wall_id, view.record.height_m, plan)
        levels.update((h, h / floors[view.segment.wing_id], min(z for _, z in view.traces.plinth)))
    _levels(panel, plot, levels, frame.record.width_m)
    first = min(reversed(frame.walls), key=lambda w: w.start).view
    eave = eave_z(first.record.wall_id, first.record.height_m, plan)
    ground = first.traces.plinth[0][1]
    level = (eave + layout.ridge) / 2
    edge = frame.roof_edge(data.roof_triangles, level)
    targets = plot.path(((edge + 0.08, level), (0.16, eave * 0.55), (0.16, ground / 2)))
    gost_sheet.callouts(panel, plot.x - roof.OVERHANG_M * plot.scale - 7, targets)


def _view(frame, plot, source, annotations):
    sheet, data, layout = source
    marks, caption = annotations
    panel = Panel(frame.record.wall_id, frame.whole)
    base = plot.y - layout.low * plot.scale
    for item in ortho.layers(frame, layout.stacks, data):
        if isinstance(item, ortho.Wall):
            _wall(panel, plot, item, (sheet, data, base))
        else:
            paint(panel, plot, item, data.lighting_mode)
    offsets = {0.0, frame.record.width_m}
    for u, h in ortho.joints(frame, data.plan):
        panel.line(plot.path(((u, 0), (u, h))), "joint", 0.28)
        offsets.add(u)
    openings = list(frame.openings())
    offsets.update(s for _, left, right in openings for s in (left, right))
    gost_sheet.badges(panel, plot, openings, marks)
    _references(panel, plot, frame, (layout, data))
    gost_sheet.dimensions(panel, replace(plot, y=base), offsets, caption)
    return panel


def pages(sheet: FacadeSheet, data: ExportInputs, views: list[Elevation]) -> list[Page]:
    ordered = {v.record.wall_id: v for v in views}
    frames = ortho.projections([ordered[w.wall_id] for w in data.plan.walls])
    stacks = tuple(architecture.stacks(sheet, data))
    ridge = max(p[2] for tri in data.roof_triangles for p in tri)
    high = max(
        [
            ridge,
            *(v.record.height_m for v in views),
            *(s.base_z_m + s.height_above_roof_m + 0.24 for s in stacks),
        ]
    )
    low = min(z for v in views for _, z in v.traces.plinth)
    layout = Layout(low, high, ridge, stacks)
    width = max(f.record.width_m for f in frames) + 2 * roof.OVERHANG_M
    # Одинаковый масштаб всех видов. Запас снизу включает размерные цепи и заголовки.
    denominator = 25 * ceil(40 * max(width / 156, (high - low) / (CELL - 31)))
    result, marks = gost_sheet.sheets(sheet, data, views, denominator)
    for i, frame in enumerate(frames):
        plot = layout.plot(frame, 1000 / denominator, i)
        panel = _view(frame, plot, (sheet, data, layout), (marks, ortho.AXES[i]))
        result[0].append(panel)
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
        if panel.ortho:
            group.set("data-ortho-view", "1")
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
        end = " Z" if stroke.fill else ""
        paths = [
            "M" + " L".join(f"{x:.4f},{y:.4f}" for x, y in ring) + end
            for ring in (stroke.points, *stroke.holes)
        ]
        ElementTree.SubElement(group, "path", attrs, d=" ".join(paths))
    elif stroke.rect:
        x, y, w, h = map(str, stroke.rect)
        ElementTree.SubElement(group, "rect", attrs, x=x, y=y, width=w, height=h)
    else:
        points = " ".join(f"{x},{y}" for x, y in stroke.points)
        ElementTree.SubElement(group, "polyline", attrs, points=points)
