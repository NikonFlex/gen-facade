"""Поля А3, основная надпись, ведомости и условные обозначения в миллиметрах."""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import accumulate, pairwise
from math import ceil

import numpy
import shapely

from lume.cad import architecture, joinery, palette
from lume.cad.layers import polygon
from lume.cad.model import Path2, eave_z
from lume.contracts.detailing import TrimKind, WallZoneRole
from lume.contracts.enums import MaterialKind
from lume.contracts.results import A3_HEIGHT_MM, A3_WIDTH_MM

LEFT, BORDER = 20, 5
STAMP_W, STAMP_H = 185, 40
INK = "#223342"
WHITE = "#ffffff"
COMPACT_LIMIT = 18
ROWS = 40
MATERIALS = {
    MaterialKind.PLASTER: "Штукатурка",
    MaterialKind.BRICK: "Кирпич",
    MaterialKind.TIMBER_CLADDING: "Деревянная обшивка",
    MaterialKind.NATURAL_STONE: "Природный камень",
    MaterialKind.ARTIFICIAL_STONE: "Искусственный камень",
    MaterialKind.CONCRETE: "Бетон",
    MaterialKind.STUCCO: "Лепнина",
    MaterialKind.CLINKER_TILE: "Клинкер",
    MaterialKind.METAL_PANEL: "Металлопанель",
    MaterialKind.STANDING_SEAM: "Фальцевая сталь",
    MaterialKind.FIBER_CEMENT: "Фиброцемент",
    MaterialKind.GLASS: "Стекло",
    MaterialKind.COMPOSITE_PANEL: "Композит",
    MaterialKind.SLATE: "Сланец",
    MaterialKind.CERAMIC_TILE: "Черепица",
    MaterialKind.LOG: "Бревно",
    MaterialKind.LIME_WASH: "Побелка",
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
    ortho: bool = False
    strokes: list[Stroke] = field(default_factory=list)
    labels: list[Label] = field(default_factory=list)

    def box(self, box: Box, fill: str = "", *, width: float = 0.25, **attrs: str) -> None:
        x, y, w, h = box
        corners = ((x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y))
        self.strokes.append(Stroke(corners, fill, attrs, box, width=width))

    def line(self, points: Path2, kind="grid", width=0.16):
        self.strokes.append(Stroke(points, attrs={"data-kind": kind}, width=width))

    def cell(self, box: Box, text: str, size=2.5):
        x, y, w, h = box
        length = sum(0.35 if c in " .,:·-il" else 0.92 if c in "ШЩЖМЮW" else 0.65 for c in text)
        size = min(size, (w - 1.2) / length)
        self.labels.append(Label(x + (w - length * size) / 2, y + h / 2 + size * 0.35, text, size))

    def row(self, box: Box, widths, values):
        x, y, _, h = box
        for width, text in zip(widths, values, strict=True):
            if text:
                self.cell((x, y, width, h), text)
            x += width

    def grid(self, box: Box, widths, rows):
        x, y, w, h = box
        self.box(box, width=0.2)
        for u in list(accumulate(widths, initial=x))[1:-1]:
            self.line(((u, y), (u, y + h)))
        for i in range(1, rows):
            v = y + i * h / rows
            self.line(((x, v), (x + w, v)))

    def circle(self, center, radius, kind):
        ring = shapely.Point(center).buffer(radius)
        attrs = {"data-kind": kind}
        self.strokes.append(Stroke(tuple(ring.exterior.coords), WHITE, attrs, width=0.2))


type Page = list[Panel]


def _revisions(panel):
    # В графах изменений 23 мм делятся между номером листа и номером документа.
    widths = (7, 10, 8, 15, 15, 10)
    panel.grid((230, 252, 65, 20), widths, 4)
    titles = ("Изм.", "Кол.уч.", "Лист", "№ док.", "Подп.", "Дата")
    panel.row((230, 267, 65, 5), widths, titles)
    roles = (("Разраб.", "LUME-2"), ("Пров.", "Контур"), ("Н.контр.", "ГОСТ"), ("Утв.", "ИТМО"))
    panel.grid((230, 272, 65, 20), (17, 23, 15, 10), 4)
    for i, role in enumerate(roles):
        panel.row((230, 272 + i * 5, 40, 5), (17, 23), role)


def _stamp(sheet, data, numbering, denominator):
    n, total = numbering
    panel = Panel()
    right, bottom = A3_WIDTH_MM - BORDER, A3_HEIGHT_MM - BORDER
    panel.box((LEFT, BORDER, right - LEFT, bottom - BORDER), id="frame")
    panel.box((right - STAMP_W, bottom - STAMP_H, STAMP_W, STAMP_H), id="stamp")
    _revisions(panel)
    panel.cell((295, 252, 120, 10), f"LUME-2 · {sheet.sheet_id} · АР", 3.8)
    panel.grid((295, 262, 120, 30), (70, 50), 2)
    title = data.details.style_label if data.details else "Индивидуальный жилой дом"
    panel.cell((295, 262, 70, 15), title, 3.5)
    name = "Фасады" if n == 1 else "Ведомости отделки и проёмов"
    panel.cell((295, 277, 70, 15), name, 4)
    widths = (15, 17, 18)
    panel.grid((365, 262, 50, 15), widths, 1)
    panel.line(((365, 267), (415, 267)))
    panel.row((365, 262, 50, 5), widths, ("Стадия", "Лист", "Листов"))
    panel.row((365, 267, 50, 10), widths, ("АР", str(n), str(total)))
    panel.cell((365, 277, 50, 8), "ИТМО · ФПМИ · А3", 3.4)
    panel.cell((365, 285, 50, 7), f"М 1:{denominator}", 3)
    return panel


@dataclass(frozen=True)
class Finish:
    name: str
    material: MaterialKind
    color: str
    area: float


def _roof_area(triangles):
    a, b, c = numpy.array(triangles).transpose(1, 0, 2)
    return float(numpy.linalg.norm(numpy.cross(b - a, c - a), axis=1).sum() / 2)


def _decor(data, views):
    detail = data.details
    for part in detail.decor_placements:
        yield Finish(
            "Декор / пояса", part.material, palette.srgb(part.color), polygon(part.polygon_m).area
        )
    for view in views:
        for h, cut, d in architecture.cuts(view, data):
            if d and d.trim_kind is not TrimKind.NONE:
                trim = next(joinery.surround(h.opening_id, cut, d))
                yield Finish("Декор / пояса", trim.material, trim.color, trim.shape.area)


def _finishes(data, views, net):
    detail = data.details
    zones = detail.finish_zones if detail else ()
    walls = [z for z in zones if z.role is WallZoneRole.GROUND_STOREY]
    material = walls[0].material if walls else MaterialKind.PLASTER
    paint = palette.srgb(walls[0].color) if walls else palette.WALL
    yield Finish("Стены", material, paint, net)
    strips = [architecture.plinth_layer(v, detail) for v in views]
    area = sum(s.shape.area for s in strips)
    yield Finish("Цоколь", strips[0].material, strips[0].color, area)
    material = detail.roof_material if detail else MaterialKind.STANDING_SEAM
    color = palette.srgb(detail.roof_color) if detail else palette.ROOF
    yield Finish("Кровля", material, color, _roof_area(data.roof_triangles))
    decor = list(_decor(data, views)) if detail else []
    extra = [
        Finish("Второй ярус", z.material, palette.srgb(z.color), polygon(z.polygon_m).area)
        for z in zones
        if z.role in (WallZoneRole.UPPER_STOREY, WallZoneRole.ACCENT_BAND)
    ]
    parts = decor if decor else extra
    if parts:
        areas = defaultdict(float)
        for part in parts:
            areas[part.material, part.color] += part.area
        material, color = max(areas, key=areas.__getitem__)
        yield Finish(parts[0].name, material, color, sum(areas.values()))


def _finish_table(panel, y, finishes):
    widths = (8, 24, 34, 20, 18)
    panel.cell((22, y, 104, 6), "Ведомость наружной отделки", 3.2)
    h = 33 / (len(finishes) + 1)
    panel.grid((22, y + 6, 104, 33), widths, len(finishes) + 1)
    panel.row((22, y + 6, 104, h), widths, ("Поз.", "Элемент", "Материал", "Цвет", "М²"))
    for i, f in enumerate(finishes, 1):
        top = y + 6 + i * h
        row = (str(i), f.name, MATERIALS[f.material], "", f"{f.area:.2f}")
        panel.row((22, top, 104, h), widths, row)
        panel.box((89, top + h / 2 - 1.6, 5, 3.2), f.color, **{"data-kind": "swatch"})
        panel.cell((94, top, 14, h), f.color, 2.2)


def _grouped(data):
    groups = defaultdict(list)
    for hole in data.plan.openings:
        door = hole.opening_id in data.door_opening_ids
        groups[door, round(hole.width_m * 1000), round(hole.height_m * 1000)].append(hole)
    counts = Counter()
    for (door, w, h), holes in sorted(groups.items()):
        counts[door] += 1
        mark = ("Д-" if door else "Ок-") + str(counts[door])
        yield mark, "Дверь" if door else "Окно", f"{w}×{h}", holes


def _area(holes):
    return sum(h.width_m * h.height_m for h in holes)


def _opening_rows(groups, compact):
    if compact and len(groups) > 5:
        # Сначала по одной марке каждого типа, затем остальные в исходном порядке.
        first = {kind: i for i, (_, kind, _, _) in reversed(list(enumerate(groups)))}
        keep = sorted(range(len(groups)), key=lambda i: i not in first.values())[:4]
        rest = [h for i, row in enumerate(groups) if i not in keep for h in row[-1]]
        groups = [groups[i] for i in sorted(keep)] + [("Прочие", "", "", rest)]
    return [(m, k, size, str(len(hs)), f"{_area(hs):.2f}") for m, k, size, hs in groups]


def _opening_table(panel, y, rows, summary):
    widths = (14, 24, 28, 14, 18)
    panel.cell((129, y, 98, 6), "Ведомость проёмов", 3.2)
    rows = [("Марка", "Тип", "Ш×В, мм", "Шт.", "М²"), *rows]
    h = min(7, 28 / len(rows)) if y == 252 else 5
    panel.grid((129, y + 6, 98, h * len(rows)), widths, len(rows))
    for i, row in enumerate(rows):
        panel.row((129, y + 6 + i * h, 98, h), widths, row)
    footer = (129, y + 6 + h * len(rows), 98, 5)
    panel.box(footer)
    panel.cell(footer, summary)


def _register(panel, holes, marks):
    widths = (43, 36, 24, 35, 38)
    panel.cell((233, 12, 176, 6), "Реестр проёмов", 3.2)
    panel.grid((233, 18, 176, 5 * (1 + len(holes))), widths, 1 + len(holes))
    panel.row((233, 18, 176, 5), widths, ("Проём", "Стена", "Марка", "Ш×В, мм", "Низ, м"))
    for i, h in enumerate(holes):
        size = f"{round(h.width_m * 1000)}×{round(h.height_m * 1000)}"
        row = (h.opening_id, h.wall_id, marks[h.opening_id], size, f"{h.sill_m:.3f}")
        panel.row((233, 23 + i * 5, 176, 5), widths, row)


def sheets(sheet, data, views, denominator):
    holes = data.plan.openings
    compact = len(holes) <= COMPACT_LIMIT
    total = 1 if compact else 1 + ceil(len(holes) / ROWS)
    pages = [[_stamp(sheet, data, (n + 1, total), denominator)] for n in range(total)]
    groups = list(_grouped(data))
    marks = {h.opening_id: m for m, _, _, members in groups for h in members}
    gross = sum(
        v.record.width_m * eave_z(v.record.wall_id, v.record.height_m, data.plan) for v in views
    )
    windows = _area(h for h in holes if h.opening_id not in data.door_opening_ids)
    summary = f"Итого проёмов: {len(holes)} шт. · WWR {100 * windows / gross:.1f}%"
    finishes = list(_finishes(data, views, gross - _area(holes)))
    rows = _opening_rows(groups, compact)
    for i, (panel,) in enumerate(pages if compact else pages[1:]):
        y = 252 if compact else 12
        _finish_table(panel, y, finishes)
        start = i * ROWS
        _opening_table(panel, y, rows[start : start + ROWS], summary)
        if not compact:
            _register(panel, holes[start : start + ROWS], marks)
    return pages, marks


def badges(panel, plot, openings, marks):
    for h, left, right in openings:
        if (right - left) * plot.scale >= 4.5:
            mark = marks[h.opening_id]
            x = plot.x + (left + right) * plot.scale / 2
            y = plot.y - (h.sill_m + h.height_m / 2) * plot.scale
            width = 1.3 * len(mark) + 1.1
            rect = (x - width / 2, y - 1.6, width, 3.2)
            tags = {"data-kind": "opening_mark", "data-opening-mark": mark}
            panel.box(rect, WHITE, width=0.15, **tags)
            panel.cell(rect, mark, 2.1)


def callouts(panel, x, targets):
    last = -100.0
    for i, (end, y) in zip((3, 1, 2), targets, strict=True):
        row = max(last + 6, y)
        panel.line(((x, row), (x + 5, row), (end, y)), "leader")
        panel.circle((x, row), 2.1, "callout")
        panel.cell((x - 2, row - 2, 4, 4), str(i), 2.6)
        last = row


def _chain(panel, points, base, offset):
    y = base + offset
    panel.line(((points[0][0] - 1, y), (points[-1][0] + 1, y)), "dimension")
    for x, _ in points:
        panel.line(((x - 0.8, y + 0.8), (x + 0.8, y - 0.8)), "dimension", 0.32)
    for (x, a), (u, b) in pairwise(points):
        if u - x >= 6 or offset > 5:
            text = str(round(1000 * (b - a)))
            panel.cell((x, y - 3.2, u - x, 3), text, 2.3)


def dimensions(panel, plot, offsets, caption):
    base = plot.y
    points = [(plot.x + s * plot.scale, s) for s in sorted(offsets)]
    ends = [points[0], points[-1]]
    for x, _ in points[1:-1]:
        panel.line(((x, base + 0.6), (x, base + 5.5)), "dimension", 0.12)
    _chain(panel, points, base, 4.5)
    _chain(panel, ends, base, 8.5)
    for (x, _), axis in zip(ends, caption.split("-"), strict=True):
        panel.line(((x, base), (x, base + 11.5)), "axis")
        panel.circle((x, base + 14.5), 3, "axis")
        panel.cell((x - 3, base + 11.5, 6, 6), axis, 3.2)
    mid = (ends[0][0] + ends[1][0]) / 2
    panel.cell((mid - 25, base + 16.1, 50, 6), f"Фасад {caption}", 4)
