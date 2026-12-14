"""Единый чертёж АР по ГОСТ 21.501 (gf#535): фасады, марки проёмов, выноски отделки,
две ведомости и основная надпись на листе A3.

Лист собирается из готового листа фасадов (`render.svg.sheet_svg`): он уже знает прямоугольные
дома (карточка на сторону) и сложные Г-/П-контуры (четыре цельных ортографических вида), а также
оси, отметки, размерные цепочки и подписи видов. Здесь он встраивается в поле чертежа A3 и
дополняется тем, чего на листе фасадов нет: марками проёмов, кружками-выносками отделки,
ведомостями и штампом. Позиции выносок — те же строки, что в `schedule.FacadeSchedule`.

Размеры листа, рамки и штампа — ГОСТ 21.101, это протокол чертежа, а не настройка: лист A3
альбомный, поля 20 мм слева и 5 мм по остальным сторонам.
"""

import math
import re
from datetime import date
from typing import NamedTuple
from xml.etree import ElementTree

import shapely

from genfacade.config import Config, SheetLayout
from genfacade.render import svg
from genfacade.render.sheet_format import SVG_NS
from genfacade.schedule import (
    FINISH_ROLE,
    FacadeSchedule,
    FinishRow,
    _variant_key,
    build_schedule,
)
from genfacade.schema import (
    OPENINGS,
    Element,
    ElementClass,
    FacadeSheet,
    FinishRole,
    Point,
    SideFacade,
)

# Лист A3 альбомный, мм; сетка чертежа — ГОСТ 21.101 (рамка 20/5/5/5).
PAPER_W = 420.0
PAPER_H = 297.0
FRAME_LEFT = 20.0
FRAME_TOP = 5.0
FRAME_RIGHT = 415.0
FRAME_BOTTOM = 292.0
# Масштабы ГОСТ 2.302: из них выбирается наименьший, при котором фасады влезают в поле.
SCALES = (100, 150, 200, 250, 300, 400, 500, 750, 1000)
# Ряд в таблицах и шрифт — в мм листа.
ROW_H = 4.6
PAD = 1.2
CHAR_W = 0.58  # средняя ширина знака в долях кегля: по ней усекаются длинные строки
BUBBLE_R = 2.5
MARK_H = 3.0
# Куда ставить кружок выноски от точки на фасаде, мм: сверху-справа, сверху-слева, ниже.
SPOTS = ((9.0, -10.0), (-9.0, -10.0), (10.0, 5.0), (-10.0, 5.0), (9.0, -18.0), (-9.0, -18.0))

AR_CSS = """
svg { font-family: "Golos Text", "DejaVu Sans", sans-serif; }
.ar-paper { fill: #ffffff; }
.ar-frame { fill: none; stroke: #101010; }
.ar-frame.outer { stroke-width: 0.35; }
.ar-frame.inner { stroke-width: 0.7; }
.ar-heading { font-size: 3.2px; font-weight: 700; fill: #101010; }
.ar-text { font-size: 2.6px; fill: #101010; }
.ar-small { font-size: 2.3px; fill: #101010; }
.ar-table-title { font-size: 2.6px; font-weight: 700; fill: #101010; }
.ar-cell { fill: none; stroke: #101010; stroke-width: 0.2; }
.ar-cell-head { fill: #f0f0f0; stroke: #101010; stroke-width: 0.2; }
.ar-cell-text { font-size: 2.3px; fill: #101010; }
.ar-cell-text.middle { text-anchor: middle; }
.ar-cell-text.end { text-anchor: end; }
.ar-swatch { stroke: #101010; stroke-width: 0.25; }
.ar-mark { font-size: 2.2px; text-anchor: middle; fill: #101010; }
.ar-mark-bg { fill: #ffffff; fill-opacity: 0.94; stroke: #2b2b2b; stroke-width: 0.2; }
.ar-callout { fill: none; stroke: #101010; stroke-width: 0.25; }
.ar-callout-dot { fill: #101010; stroke: none; }
.ar-callout-bg { fill: #ffffff; stroke: #101010; stroke-width: 0.35; }
.ar-callout-text { font-size: 2.6px; text-anchor: middle; fill: #101010; }
.ar-stamp { fill: none; stroke: #101010; stroke-width: 0.5; }
"""

TRANSLATE = re.compile(r"translate\(([-\d.eE+]+),\s*([-\d.eE+]+)\)")


class Box(NamedTuple):
    """Прямоугольник на листе, мм: левый верхний угол и размеры."""

    x: float
    y: float
    w: float
    h: float


# Поля чертежа: фасады сверху, ведомости слева внизу, штамп 185 × 40 справа внизу.
ELEVATIONS = Box(22.0, 11.0, 393.0, 181.0)
TABLES = Box(22.0, 198.0, 203.0, 92.0)
STAMP = Box(230.0, 252.0, 185.0, 40.0)
# Колонки ведомостей: (ширина, выравнивание); сумма — ширина поля таблиц.
FINISH_COLS = ((12.0, "middle"), (56.0, "start"), (58.0, "start"), (48.0, "start"),
               (29.0, "end"))
OPENING_COLS = ((18.0, "middle"), (70.0, "start"), (44.0, "middle"), (26.0, "middle"),
                (45.0, "end"))
FINISH_HEADERS = ("Поз.", "Элемент фасада", "Материал", "Цвет", "Площадь, м²")
OPENING_HEADERS = ("Марка", "Наименование", "Размер проёма, мм", "Кол-во, шт.", "Площадь, м²")
# Раскладка листа фасадов под поле A3: поля и промежутки уже, чем у отдельного листа, но запас
# справа оставлен отметкам уровней, снизу — осям и подписи вида.
AR_LAYOUT = SheetLayout(scale=100, columns=2, margin_left_m=0.6, margin_top_m=0.4,
                        gap_x_m=4.5, gap_y_m=3.2)


class Placement(NamedTuple):
    """Куда лёг встроенный лист фасадов: мм на метр листа (k), левый верхний угол и масштаб."""

    k: float
    x: float
    y: float
    scale: int

    def point(self, origin: Point, x: float, y: float) -> Point:
        """Точка фасада (x вдоль стены, y вверх) — в мм листа A3."""
        return self.x + (origin[0] + x) * self.k, self.y + (origin[1] - y) * self.k


class Layout(NamedTuple):
    """Встроенный лист: размещение и места групп фасадов в его координатах, метры."""

    placement: Placement
    origins: dict[int, Point]


class ArContext(NamedTuple):
    """Всё, по чему строится лист: дом, настройки и его ведомости."""

    sheet: FacadeSheet
    cfg: Config
    schedule: FacadeSchedule


def sheet_ar_svg(sheet: FacadeSheet, cfg: Config, name: str = "") -> str:
    """Полный чертёж АР листом A3: фасады, марки, выноски, ведомости и штамп.

    name — имя дома или прогона для штампа; пусто — «Проект без названия».
    """
    ctx = ArContext(sheet, cfg, build_schedule(sheet, cfg))
    root = _canvas()
    layout = _elevations(root, ctx)
    _opening_marks(root, ctx, layout)
    _finish_callouts(root, ctx, layout)
    y = _finish_table(root, ctx, TABLES)
    y = _opening_table(root, ctx, TABLES._replace(y=y + 4.0))
    _wwr_line(root, ctx, TABLES, y)
    _stamp(root, ctx, name, layout.placement.scale)
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="unicode")


def mark_label(mark: str) -> str:
    """Марка ведомости на фасаде: ОК1 → Ок-1, Д1 → Д-1, В1 → В-1 — с дефисом, как в ГОСТ."""
    prefix = mark.rstrip("0123456789")
    return f"{prefix.capitalize()}-{mark[len(prefix):]}"


# ——— лист и встроенные фасады ———

def _canvas() -> ElementTree.Element:
    """Корень A3 в мм: стиль, бумага и рамка ГОСТ 21.101."""
    root = ElementTree.Element("svg", {
        "xmlns": SVG_NS, "width": f"{PAPER_W:g}mm", "height": f"{PAPER_H:g}mm",
        "viewBox": f"0 0 {PAPER_W:g} {PAPER_H:g}"})
    ElementTree.SubElement(root, "style").text = AR_CSS
    _rect(root, "ar-paper", Box(0.0, 0.0, PAPER_W, PAPER_H))
    _rect(root, "ar-frame outer", Box(0.6, 0.6, PAPER_W - 1.2, PAPER_H - 1.2))
    _rect(root, "ar-frame inner", Box(FRAME_LEFT, FRAME_TOP, FRAME_RIGHT - FRAME_LEFT,
                                      FRAME_BOTTOM - FRAME_TOP))
    return root


def _elevations(root: ElementTree.Element, ctx: ArContext) -> Layout:
    """Встроить лист фасадов в верхнее поле A3 единым масштабом; вернуть места групп фасадов."""
    _text(root, "ar-heading", (ELEVATIONS.x, ELEVATIONS.y - 2.4), "ФАСАДЫ 1–4")
    text = svg.sheet_svg(ctx.sheet, _compact(ctx.cfg))
    inner = ElementTree.fromstring(text)  # noqa: S314 — SVG собран этим же модулем
    _strip_ns(inner)
    width, height = _view_box(inner)
    scale = _pick_scale(width, height)
    k = 1000.0 / scale
    placement = Placement(k, ELEVATIONS.x + (ELEVATIONS.w - width * k) / 2,
                          ELEVATIONS.y + (ELEVATIONS.h - height * k) / 2, scale)
    _place(inner, placement, width, height)
    root.append(inner)
    return Layout(placement, _side_origins(inner))


def _compact(cfg: Config) -> Config:
    """Настройки с раскладкой листа под поле A3: подпись вида и отметки остаются на месте."""
    return cfg.model_copy(update={"sheet": cfg.sheet.model_copy(update={"sheet": AR_LAYOUT})})


def _view_box(inner: ElementTree.Element) -> tuple[float, float]:
    """Ширина и высота листа фасадов в метрах из его viewBox."""
    _, _, width, height = (float(v) for v in inner.get("viewBox", "0 0 0 0").split())
    return width, height


def _strip_ns(root: ElementTree.Element) -> None:
    """Снять пространство имён с вложенного листа: внешний корень уже объявляет xmlns."""
    for node in root.iter():
        if "}" in node.tag:
            node.tag = node.tag.split("}", 1)[1]


def _pick_scale(width: float, height: float) -> int:
    """Наименьший масштаб ГОСТ, при котором лист влезает в поле: 1:100, 1:150, …"""
    fit = 1000.0 * max(width / ELEVATIONS.w, height / ELEVATIONS.h)
    return next((s for s in SCALES if s >= fit - 0.5), math.ceil(fit / 50.0) * 50)


def _place(inner: ElementTree.Element, placement: Placement, width: float, height: float) -> None:
    """Поставить вложенный SVG на поле A3: размеры в мм родителя, без искажения пропорций."""
    inner.set("x", f"{placement.x:.3f}")
    inner.set("y", f"{placement.y:.3f}")
    inner.set("width", f"{width * placement.k:.3f}")
    inner.set("height", f"{height * placement.k:.3f}")
    inner.set("preserveAspectRatio", "xMidYMid meet")


def _side_origins(inner: ElementTree.Element) -> dict[int, Point]:
    """Место каждой группы фасада в координатах листа: translate её transform."""
    found = {}
    for node in inner.iter():
        side = node.get("data-side")
        classes = (node.get("class") or "").split()
        match = TRANSLATE.match(node.get("transform", ""))
        if side is not None and ElementClass.FACADE in classes and match is not None:
            found[int(side)] = (float(match[1]), float(match[2]))
    return found


# ——— марки проёмов ———

def _opening_marks(root: ElementTree.Element, ctx: ArContext, layout: Layout) -> None:
    """Белые бейджи с маркой у каждого окна и двери — теми же марками, что в ведомости."""
    marks = {(row.cls, row.width_mm, row.height_mm, row.variant): mark_label(row.mark)
             for row in ctx.schedule.openings}
    placed: list[Point] = []
    for k, facade in enumerate(ctx.sheet.facades):
        for e in facade.elements:
            if e.cls in OPENINGS:
                _opening_mark(root, e, marks, layout, k, placed)


def _opening_mark(root: ElementTree.Element, e: Element, marks: dict, layout: Layout, k: int,
                  placed: list[Point]) -> None:
    """Один бейдж в центре проёма: подпись не наезжает на соседние и на край листа."""
    label = marks.get(_opening_key(e))
    if label is None:
        return
    at = layout.placement.point(layout.origins[k], e.x_m + e.w_m / 2, e.y_m + e.h_m / 2)
    _badge(root, at, label, placed)


def _opening_key(e: Element) -> tuple:
    return e.cls, round(e.w_m * 1000), round(e.h_m * 1000), _variant_key(e)


def _badge(root: ElementTree.Element, at: Point, label: str, placed: list[Point]) -> None:
    """Белый бейдж марки; при наложении сдвигается вверх, но остаётся на поле фасадов."""
    width = CHAR_W * 2.2 * len(label) + 1.8
    x, y = at[0] - width / 2, at[1] - MARK_H / 2
    while any(_boxes_touch((x, y, width, MARK_H), (px, py, width, MARK_H))
              for px, py in placed):
        y -= MARK_H + 0.6
    x, y = _clamp_box(x, y, width, MARK_H)
    placed.append((x, y))
    _rect(root, "ar-mark-bg", Box(x, y, width, MARK_H))
    _text(root, "ar-mark", (x + width / 2, y + MARK_H * 0.72), label)


def _boxes_touch(a: tuple, b: tuple) -> bool:
    return not (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]
                or a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1])


def _clamp_box(x: float, y: float, width: float, height: float) -> Point:
    """Держать бейдж внутри поля фасадов с отступом 2 мм."""
    pad = 2.0
    x = min(max(x, ELEVATIONS.x + pad), ELEVATIONS.x + ELEVATIONS.w - width - pad)
    y = min(max(y, ELEVATIONS.y + pad), ELEVATIONS.y + ELEVATIONS.h - height - pad)
    return x, y


# ——— кружки-выноски отделки ———

class Anchors(NamedTuple):
    """Чем искать точку на фасаде: цвета материалов палитры и то, что над карнизом."""

    colors: dict[str, str]
    tops: list[svg.Top]


def _finish_callouts(root: ElementTree.Element, ctx: ArContext, layout: Layout) -> None:
    """Кружки 1…N на линиях-выносках к стене, цоколю, акценту и кровле — строкам ведомости."""
    anchors = Anchors(svg.palette_colors(ctx.sheet.spec, ctx.cfg), svg.tops(ctx.sheet, ctx.cfg))
    placed: list[Point] = []
    for number, row in enumerate(ctx.schedule.finishes, 1):
        k, (x, y) = _finish_anchor(anchors, ctx.sheet, row)
        at = layout.placement.point(layout.origins[k], x, y)
        _callout(root, number, at, placed)


def _finish_anchor(anchors: Anchors, sheet: FacadeSheet, row: FinishRow) -> tuple[int, Point]:
    """Где на фасадах стоит эта строка отделки; не нашлось зоны — середина стены на её высоте."""
    for k, facade in enumerate(sheet.facades):
        point = (_roof_point(anchors.tops[k]) if row.role is FinishRole.ROOF
                 else _zone_point(facade, row, anchors.colors))
        if point is not None:
            return k, point
    return 0, _fallback_point(sheet, row)


def _zone_point(facade: SideFacade, row: FinishRow, colors: dict[str, str]) -> Point | None:
    """Центр зоны того же материала и роли, что строка ведомости."""
    for zone in facade.zones:
        if FINISH_ROLE[zone.role] is row.role and colors.get(zone.material) == row.color:
            point = shapely.Polygon(zone.shape).centroid
            return point.x, point.y
    return None


def _roof_point(top: svg.Top) -> Point | None:
    """Центр самой большой грани кровли вида: там и ставится выноска «Кровля»."""
    shapes = [shapely.Polygon(shape) for shape in top.roof]
    if not shapes:
        return None
    point = max(shapes, key=lambda shape: shape.area).centroid
    return point.x, point.y


def _fallback_point(sheet: FacadeSheet, row: FinishRow) -> Point:
    """Зоны с таким материалом нет: середина первой стены, цоколь — у земли, остальное —
    по центру стены."""
    length = sheet.facades[0].side.length_m
    y = sheet.spec.plinth_m / 2 if row.role is FinishRole.PLINTH else sheet.spec.eaves_m / 2
    return length / 2, y


def _callout(root: ElementTree.Element, number: int, at: Point, placed: list[Point]) -> None:
    """Кружок с номером позиции и тонкая линия-выноска с точкой на фасаде."""
    center = _bubble_spot(at, placed)
    placed.append(center)
    start = _edge(center, at)
    _line(root, "ar-callout", start, at)
    _circle(root, "ar-callout-dot", at, 0.55)
    _circle(root, "ar-callout-bg", center, BUBBLE_R)
    _text(root, "ar-callout-text", (center[0], center[1] + 0.9), str(number))


def _bubble_spot(at: Point, placed: list[Point]) -> Point:
    """Место кружка: первое из типовых смещений, свободное и не выходящее за поле фасадов."""
    for dx, dy in SPOTS:
        spot = _clamp_point(at[0] + dx, at[1] + dy)
        if all(math.dist(spot, other) > 2 * BUBBLE_R + 1.5 for other in placed):
            return spot
    return _clamp_point(at[0] + SPOTS[-1][0], at[1] + SPOTS[-1][1])


def _clamp_point(x: float, y: float) -> Point:
    pad = BUBBLE_R + 1.5
    return (min(max(x, ELEVATIONS.x + pad), ELEVATIONS.x + ELEVATIONS.w - pad),
            min(max(y, ELEVATIONS.y + pad), ELEVATIONS.y + ELEVATIONS.h - pad))


def _edge(center: Point, at: Point) -> Point:
    """Начало линии-выноски: на окружности кружка в сторону точки на фасаде."""
    dx, dy = at[0] - center[0], at[1] - center[1]
    length = math.hypot(dx, dy)
    return (center[0] + dx / length * BUBBLE_R, center[1] + dy / length * BUBBLE_R)


# ——— ведомости ———

def _finish_table(root: ElementTree.Element, ctx: ArContext, box: Box) -> float:
    """Ведомость отделки фасадов (форма 9 ГОСТ 21.501): поз., элемент, материал, цвет, площадь."""
    top = _table(root, FINISH_COLS, FINISH_HEADERS,
                 "Ведомость отделки фасадов (форма 9, ГОСТ 21.501)", (box.x, box.y))
    for number, row in enumerate(ctx.schedule.finishes, 1):
        cells = (str(number), row.label, _kind_label(row.kind, ctx.cfg), "",
                 _area(row.area_m2))
        _table_row(root, (box.x, top), FINISH_COLS, cells)
        _swatch(root, _column_x(box.x, FINISH_COLS, 3), top, row.color)
        top += ROW_H
    return top


def _kind_label(kind: str, cfg: Config) -> str:
    """Материал в ведомости — по-русски из `viewer.toml`; вида нет в подписях — id как есть."""
    return cfg.drawing.labels.kind.get(kind, kind)


def _opening_table(root: ElementTree.Element, ctx: ArContext, box: Box) -> float:
    """Спецификация заполнения проёмов: марка, наименование, размер, количество, площадь."""
    top = _table(root, OPENING_COLS, OPENING_HEADERS, "Спецификация заполнения проёмов",
                 (box.x, box.y))
    for row in ctx.schedule.openings:
        cells = (mark_label(row.mark), ctx.cfg.drawing.labels.cls[row.cls],
                 f"{row.width_mm}×{row.height_mm}", str(row.count), _area(row.total_area_m2))
        _table_row(root, (box.x, top), OPENING_COLS, cells)
        top += ROW_H
    return top


def _table(root: ElementTree.Element, columns, headers, title: str, origin: Point) -> float:
    """Заголовок и шапка таблицы; возвращает верх первой строки данных."""
    _text(root, "ar-table-title", (origin[0], origin[1] + 3.2), _fit(title, TABLES.w, 2.6))
    top = origin[1] + 5.0
    _table_row(root, (origin[0], top), columns, headers, head=True)
    return top + ROW_H


def _table_row(root: ElementTree.Element, origin: Point, columns, values, head: bool = False
               ) -> None:
    """Строка таблицы: ячейки сеткой, текст усечён по ширине колонки."""
    x = origin[0]
    for (width, align), value in zip(columns, values, strict=True):
        _rect(root, "ar-cell-head" if head else "ar-cell", Box(x, origin[1], width, ROW_H))
        if value:
            _cell_text(root, Box(x, origin[1], width, ROW_H), value, align)
        x += width


def _cell_text(root: ElementTree.Element, cell: Box, value: str, align: str) -> None:
    """Текст ячейки с выравниванием по колонке; длинное — усекается многоточием."""
    x = {"start": cell.x + PAD, "middle": cell.x + cell.w / 2,
         "end": cell.x + cell.w - PAD}[align]
    css = "ar-cell-text" if align == "start" else f"ar-cell-text {align}"
    _text(root, css, (x, cell.y + ROW_H * 0.7), _fit(value, cell.w, 2.3))


def _column_x(origin_x: float, columns, index: int) -> float:
    return origin_x + sum(width for width, _ in columns[:index])


def _swatch(root: ElementTree.Element, x: float, y: float, color: str) -> None:
    """Свотч цвета отделки и его hex — одна строка с материалом."""
    node = _rect(root, "ar-swatch", Box(x + PAD, y + (ROW_H - 3.0) / 2, 3.0, 3.0))
    node.set("fill", color)
    _text(root, "ar-cell-text", (x + 5.4, y + ROW_H * 0.7), color)


def _wwr_line(root: ElementTree.Element, ctx: ArContext, box: Box, top: float) -> None:
    """Строка остекления по сторонам света: Юг 24 % · Восток 16 % · Север 8 % · Запад 15 %."""
    parts = " · ".join(f"{side.direction.value} {side.wwr * 100:.0f} %"
                       for side in ctx.schedule.wwr_by_side)
    _text(root, "ar-text", (box.x, top + 4.5), f"Остекление (WWR): {parts}")


# ——— основная надпись ———

def _stamp(root: ElementTree.Element, ctx: ArContext, name: str, scale: int) -> None:
    """Штамп АР 185 × 40: проект, лист, организация, стиль, этажность, масштаб и дата."""
    _rect(root, "ar-stamp", STAMP)
    split = STAMP.x + STAMP.w * 0.65
    for y in (STAMP.y + 11.0, STAMP.y + 21.0, STAMP.y + 31.0):
        _line(root, "ar-stamp", (STAMP.x, y), (STAMP.x + STAMP.w, y))
    _line(root, "ar-stamp", (split, STAMP.y), (split, STAMP.y + STAMP.h))
    _stamp_left(root, ctx, name, split)
    _stamp_right(root, split, scale)


def _stamp_left(root: ElementTree.Element, ctx: ArContext, name: str, split: float) -> None:
    """Левая колонка штампа: проект, наименование листа, организация и вид дома."""
    x, width = STAMP.x + 2.0, split - STAMP.x - 3.0
    spec = ctx.sheet.spec
    style = ctx.cfg.drawing.labels.style.get(spec.style, spec.style) or "—"
    _text(root, "ar-heading", (x, STAMP.y + 7.5), _fit(f"Проект: {name or 'без названия'}",
                                                       width, 3.2))
    _text(root, "ar-text", (x, STAMP.y + 18.0),
          _fit("Фасады 1–4. Ведомости отделки и проёмов", width, 2.6))
    _text(root, "ar-small", (x, STAMP.y + 27.5), "GenFacade · ИТМО")
    roof_label = ctx.cfg.drawing.labels.roof[spec.roof.kind]
    _text(root, "ar-small", (x, STAMP.y + 37.5),
          _fit(f"{style} · {spec.floors} эт. · кровля {roof_label}",
               width, 2.3))


def _stamp_right(root: ElementTree.Element, split: float, scale: int) -> None:
    """Правая колонка: номер листа, масштаб, дата и формат."""
    x = split + 2.0
    _text(root, "ar-heading", (x, STAMP.y + 7.5), "Лист АР-1")
    _text(root, "ar-text", (x, STAMP.y + 18.0), f"Масштаб 1:{scale}")
    _text(root, "ar-small", (x, STAMP.y + 27.5), date.today().strftime("%d.%m.%Y"))
    _text(root, "ar-small", (x, STAMP.y + 37.5), "А3 · ГОСТ 21.101")


# ——— мелкая графика листа ———

def _rect(root: ElementTree.Element, css_class: str, box: Box) -> ElementTree.Element:
    return ElementTree.SubElement(root, "rect", {
        "class": css_class, "x": f"{box.x:.3f}", "y": f"{box.y:.3f}",
        "width": f"{box.w:.3f}", "height": f"{box.h:.3f}"})


def _line(root: ElementTree.Element, css_class: str, start: Point, end: Point
          ) -> ElementTree.Element:
    return ElementTree.SubElement(root, "line", {
        "class": css_class, "x1": f"{start[0]:.3f}", "y1": f"{start[1]:.3f}",
        "x2": f"{end[0]:.3f}", "y2": f"{end[1]:.3f}"})


def _circle(root: ElementTree.Element, css_class: str, center: Point, radius: float) -> None:
    ElementTree.SubElement(root, "circle", {
        "class": css_class, "cx": f"{center[0]:.3f}", "cy": f"{center[1]:.3f}",
        "r": f"{radius:.3f}"})


def _text(root: ElementTree.Element, css_class: str, at: Point, text: str
          ) -> ElementTree.Element:
    node = ElementTree.SubElement(root, "text", {
        "class": css_class, "x": f"{at[0]:.3f}", "y": f"{at[1]:.3f}"})
    node.text = text
    return node


def _fit(text: str, width: float, size: float) -> str:
    """Усечь строку по ширине колонки: длинная подпись не выезжает на соседнюю."""
    limit = max(1, int((width - 2 * PAD) / (size * CHAR_W)))
    return text if len(text) <= limit else f"{text[:limit - 1]}…"


def _area(value: float) -> str:
    """Площадь в м² с десятичной запятой — как в ведомости."""
    return f"{value:.1f}".replace(".", ",")
