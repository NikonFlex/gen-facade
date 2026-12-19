"""Шаг 6: лист фасадов в SVG (`facade: Элементы в SVG`, `facade: JSON и SVG — одно содержимое`).

Координаты — метры натуры; оформление — config/sheet.toml (размеры) и
config/sheet.css (линии, шрифты), заливки по умолчанию — config/library.toml.
Каждый элемент и зона несут в `data-*` всё, что есть в JSON (sheet_format.py), поэтому
SVG разбирается обратно без потерь. Геометрия фасада — в группе с осью y вверх,
подписи — в обычной.
"""

import math
from collections.abc import Sequence
from typing import NamedTuple
from xml.etree import ElementTree

import shapely

from genfacade import dormers, parts, porch_roofs, roof, roof_items, skylights, window_shape
from genfacade.config import (
    Axes,
    Config,
    DoorLeaf,
    Hatch,
    Levels,
    Sheet,
    SheetLayout,
)
from genfacade.render import hatch, sheet_format, trim
from genfacade.render.decor import wall_decor
from genfacade.render.shapes import add_line, box, points
from genfacade.render.sheet_format import num
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    HouseSpec,
    HouseTrim,
    MaterialZone,
    OpeningVariant,
    PaletteRole,
    Point,
    Polygon,
    SideFacade,
    VariantKind,
    Violation,
    WindowGrid,
)
from genfacade.unfold import plan_corners


class Pen(NamedTuple):
    """Чем красить: настройки, цвета материалов и виды выводимых элементов этого дома."""

    cfg: Config
    colors: dict[str, str]  # id материала палитры → цвет
    kinds: dict[str, str]  # id материала палитры → вид из библиотеки
    spec: HouseSpec  # параметры дома: декор стены по стилю и его отметки (gf#542)
    trim: HouseTrim = HouseTrim()
    roof: str | None = None  # id материала кровли в палитре
    accent_trim: str | None = None  # цвет ставен и двери (gf#510); нет — заливка по материалу

    def accent(self, e: Element) -> str | None:
        """Цвет акцента обрамления для элемента: только ставни и входная дверь (gf#510)."""
        if e.material and e.material.startswith("detail_"):
            return self.colors.get(e.material)
        if e.cls is ElementClass.DOOR and self.spec.door_color:
            return self.spec.door_color
        return self.accent_trim if e.cls in ACCENT_CLS else None


# Ставни и входная дверь: 10 % схемы 60-30-10 — акцент обрамления (gf#510).
ACCENT_CLS = frozenset({ElementClass.BLIND, ElementClass.DOOR})

# Цвет рамы мансардного окна на кровле: как линия контура листа (sheet.css), не стекло (gf#518).
INK = "#2b2b2b"  # цвет линий листа — как у `.facade` и контура в sheet.css
COLUMN_LIGHT = "#f4f1ea"  # белая классическая колонна, если в палитре нет отделки (gf#539)
METAL_FILL = INK  # металлическая стойка и рама стекла, если в палитре нет отделки (gf#539)
SKYLIGHT_FRAME_FILL = INK
# Обводка общего слоя сводного вида: он лежит вне `.facade`, а CSS листа один на все листы —
# прямоугольный лист сверяется с эталоном байт в байт (gf#518). Тем же цветом и толщиной.
LINE_ATTRS = {"stroke": INK, "stroke-width": "0.02px", "stroke-linejoin": "round"}
SASH_INSET_M = 0.05  # внутренняя обводка створки окна: отступ от края проёма (gf#518)
GLASS_GRAD_ID = "window-glass-grad"  # диагональный градиент остекления 2D (gf#567)
GLASS_GRAD_FILL = f"url(#{GLASS_GRAD_ID})"


def _glass_gradient() -> ElementTree.Element:
    """Диагональный градиент остекления на 2D-листе (gf#567): перекликается с 3D-стеклом."""
    grad = ElementTree.Element("linearGradient", {
        "id": GLASS_GRAD_ID, "x1": "0%", "y1": "100%", "x2": "100%", "y2": "0%",
    })
    for offset, color in (("0%", "#1e3248"), ("55%", "#4a6b8a"), ("100%", "#7fa4c4")):
        ElementTree.SubElement(grad, "stop", {"offset": offset, "stop-color": color})
    return grad


def pen_for(sheet: FacadeSheet, cfg: Config) -> Pen:
    kinds = {m.id: m.kind for m in sheet.spec.materials}
    return Pen(cfg, palette_colors(sheet.spec, cfg), kinds, sheet.spec,
               sheet.spec.trim, sheet.spec.roof.material, sheet.spec.accent_trim)


class Top(NamedTuple):
    """Что над карнизом стены (roof.py, gf#320): стена выше карниза и кровля на виде."""

    above: list[Polygon] = []
    roof: list[Polygon] = []
    seams: list[list[Point]] = []  # линии примыкания кровли нижней части к стене верхней (gf#322)
    gable: Polygon | None = None  # фронтон — место окон над карнизом (`roof.gables`, gf#321)
    items: list[tuple[roof_items.ItemKind, Polygon]] = []  # труба, желоб, трубы (gf#454)
    skylights: list[tuple[Polygon, Polygon]] = []  # мансардные окна на кровле: рамка и стекло
    dormer: list[tuple[dormers.Part, Polygon]] = []  # слуховые окна над кровлей (gf#457)
    awnings: list[tuple[porch_roofs.Part, Polygon]] = []  # навесы на столбах: поверх стены (gf#472)
    merged: bool = False  # фронтон уже в силуэте стены (3D): без линии по карнизу, контур — сверху
    overhang: float = 0.0  # свес карнизной кровли над стеной: им ширится падающая тень (gf#518)
    step_walls: list[Polygon] = []  # закрывающие стены перепада ступенчатых домов в 2D (gf#567)

    def height(self, facade: SideFacade) -> float:
        """Верх рисунка стороны: силуэт стены, стена над карнизом, кровля и труба."""
        shapes = [facade.silhouette or [], *self.above, *self.roof, *(p for _, p in self.items)]
        shapes += [p for _, p in self.awnings] + self.step_walls
        return max(y for shape in shapes for _, y in shape)


RECT_POINTS = 4  # у прямоугольного силуэта четыре вершины
NOTHING_ABOVE = Top()  # плоская крыша: над карнизом ничего
COMMON_CLASS = "facade-top"  # общий слой вида: кровля, трубы и навесы поверх всех его стен
VIEW_CLASS = "view"  # карточка сводного вида: стены направления и их общий слой

# Четыре главных направления взгляда на дом: наружные нормали стен в осях плана (y вверх).
MAIN_DIRECTIONS = ((1.0, 0.0), (0.0, -1.0), (-1.0, 0.0), (0.0, 1.0))


def tops(sheet: FacadeSheet, cfg: Config) -> list[Top]:
    """Что над карнизом у каждой стороны листа (скаты не строятся — пусто) и навесы на столбах."""
    found = porch_roofs.find(sheet, cfg)
    corners = plan_corners([f.side for f in sheet.facades])
    posts, post_m = porch_roofs.corner_posts(sheet, cfg), cfg.sheet.porch_roof.wing_wall_m
    return [top._replace(awnings=porch_roofs.view(found, corners, k, posts, post_m, top.roof))
            for k, top in enumerate(_roof_tops(sheet, cfg))]


class View(NamedTuple):
    """Сводный ортографический вид дома (gf#518, Этап C): стороны одного направления взгляда.

    x вида `u` — слева направо для зрителя снаружи; `left` — точка плана, от которой он считается;
    `width` — полная ширина дома в этом направлении; `offset` — место стены вида, поэтому у каждой
    стороны остаются свои координаты в её `<g class="facade">` (разбор листа не меняется).
    """

    sides: list[int]  # стороны, от дальних к ближним: передние выступы перекрывают задние
    u: Point
    left: Point
    width: float
    offset: dict[int, float]
    axes: tuple[str, str]  # подписи крайних осей вида


def _dot(p: Point, q: Point) -> float:
    return p[0] * q[0] + p[1] * q[1]


def _main_rank(v: Point) -> int:
    """Порядок вида: ближайшее из четырёх главных направлений (Ю/С/З/В), за ним — исходное."""
    return max(range(len(MAIN_DIRECTIONS)), key=lambda i: _dot(v, MAIN_DIRECTIONS[i]))


def views_of(sheet: FacadeSheet, letters: str) -> list[View]:
    """Стороны дома по направлениям взгляда — по одному виду на направление.

    Пусто, если направлений больше четырёх (косой контур): такой дом рисуется по сторонам, как
    прежде. У прямоугольного дома видов четыре, но лист его и так рисует по сторонам.
    """
    sides = [f.side for f in sheet.facades]
    corners = plan_corners(sides)
    n = len(corners)
    groups: dict[Point, list[int]] = {}
    for k, s in enumerate(sides):
        groups.setdefault((round(s.orientation[0], 6), round(s.orientation[1], 6)), []).append(k)
    if len(groups) > len(MAIN_DIRECTIONS):
        return []
    labels = _axis_labels(sheet, letters)
    out = []
    for v, ks in sorted(groups.items(), key=lambda kv: _main_rank(kv[0])):
        u = (-v[1], v[0])
        ends = [m for k in ks for m in (k, (k + 1) % n)]
        u0 = min(_dot(corners[m], u) for m in ends)
        offset = {k: _dot(corners[(k + 1) % n], u) - u0 for k in ks}
        left_k = min(ks, key=lambda k: offset[k])
        right_k = max(ks, key=lambda k: offset[k] + sides[k].length_m)
        out.append(View(
            sorted(ks, key=lambda k: _dot(corners[k], v)), u, (u[0] * u0, u[1] * u0),
            max(_dot(corners[m], u) for m in ends) - u0, offset,
            (labels[sides[left_k].index][0], labels[sides[right_k].index][1])))
    return out


def _roof_tops(sheet: FacadeSheet, cfg: Config) -> list[Top]:
    house = roof.roofs(sheet)
    if house is None:
        return _flat_tops(sheet, cfg)
    gables = roof.sheet_gables(sheet)
    found = roof_items.roof_items(sheet, cfg.sheet.roof_items)
    built, out = dormers.build(sheet, cfg), []
    for k in range(len(sheet.facades)):
        walls, seams = roof.joint_view(house, k)
        left, u, _ = roof.axis(house.corners, k)
        above = roof.house_above(house, k) + walls
        cover = roof.house_view(house, k, cfg.sheet.roof.thickness_m)
        over = max((house.parts[s.part].overhang for s in house.spans[k]), default=0.0)
        out.append(Top(above, cover, seams, gables[k], roof_items.view(found, house.corners, k),
                       dormer=dormers.view(built, (left, u), cfg.sheet.roof.thickness_m,
                                           above + cover), overhang=over))
    return _with_skylights(out, sheet, cfg, house)


def _flat_tops(sheet: FacadeSheet, cfg: Config) -> list[Top]:
    """Плоская крыша: плита толщиной `roof.thickness_m` на карнизе с выносом — как в 3D; у
    ступенчатых стен — отдельная плита на высоте каждого участка `run.eaves_m`; над ней трубы."""
    found = roof_items.roof_items(sheet, cfg.sheet.roof_items)
    corners = plan_corners([f.side for f in sheet.facades])
    over = sheet.spec.roof.overhang_m
    thick = cfg.sheet.roof.thickness_m
    return [Top(roof=_flat_plates(f, over, sheet.spec.eaves_m, thick),
                items=roof_items.view(found, corners, k) if found.chimneys else [],
                overhang=over)
            for k, f in enumerate(sheet.facades)]


def _flat_plates(f: SideFacade, overhang: float, eaves: float, thickness: float) -> list[Polygon]:
    """Плиты плоской кровли стороны: по участкам `f.runs` на их высотах или одна на всю стену."""
    if not f.runs:
        return [_flat_plate(0.0, f.side.length_m, overhang, overhang, eaves, thickness)]
    out: list[Polygon] = []
    for r in f.runs:
        lo_over = overhang if r.x0_m <= EPS else 0.0
        hi_over = overhang if r.x1_m >= f.side.length_m - EPS else 0.0
        out.append(_flat_plate(r.x0_m, r.x1_m, lo_over, hi_over, r.eaves_m, thickness))
    return out


def _flat_plate(x0: float, x1: float, left_over: float, right_over: float,
                eaves: float, thickness: float) -> Polygon:
    """Плита плоской кровли на виде: полоса от x0 до x1 на высоте `eaves` толщиной `thickness`."""
    lo = -left_over if x0 == 0.0 else x0 - left_over
    hi = x1 + right_over
    return [(lo, eaves), (hi, eaves), (hi, eaves + thickness), (lo, eaves + thickness)]


def _with_skylights(out: list[Top], sheet: FacadeSheet, cfg: Config, house: roof.HouseRoof
                    ) -> list[Top]:
    """Мансардные окна (gf#456) на видах: поднятые с грани ската на верх кровли, как на ней."""
    lights = skylights.find(sheet, cfg.sheet.skylight)
    dz = cfg.sheet.roof.thickness_m + cfg.sheet.skylight.lift_m
    lights = [skylights.raised(s, dz) for s in lights]
    return [top._replace(skylights=skylights.on_view(lights, *roof.axis(house.corners, k)[:2],
                                                     top.roof))
            for k, top in enumerate(out)]


class Marks(NamedTuple):
    """Подписи одного фасада."""

    levels: list[float]
    axes: tuple[str, str]  # левая и правая ось, если смотреть снаружи
    sheet: Sheet


def add_text(g: ElementTree.Element, css_class: str, at: Point, text: str) -> None:
    x, y = at
    node = ElementTree.SubElement(g, "text", {"class": css_class, "x": num(x), "y": num(y)})
    node.text = text


def canvas(width: float, height: float, css: str,
           patterns: Sequence[ElementTree.Element] = ()) -> ElementTree.Element:
    """Корень SVG в метрах: стиль, рисунки материалов (`<defs>`) и белый фон."""
    root = ElementTree.Element("svg", {"xmlns": sheet_format.SVG_NS,
                                       "viewBox": f"0 0 {num(width)} {num(height)}"})
    ElementTree.SubElement(root, "style").text = css
    if patterns:
        ElementTree.SubElement(root, "defs").extend(patterns)
    # Размер фона числом, не 100%: проценты считаются от viewBox, и при масштабе
    # в смотрелке фон обрезался бы.
    ElementTree.SubElement(root, "rect", {"class": "background",
                                          "width": num(width), "height": num(height)})
    return root


def sheet_svg(sheet: FacadeSheet, cfg: Config, violations: list[Violation] | None = None,
              annotations: bool = True) -> str:
    """Лист всех фасадов; силуэты стен должны быть посчитаны (unfold).

    Дом из четырёх стен — карточка на сторону; сложный (Г-, Т-, П-) — четыре цельных
    ортографических вида (gf#518, Этап C): стороны одного направления на одном виде, крыша,
    трубы и навесы — общей проекцией поверх них.

    violations — для трассы шагов 4–5: поверх листа запретные зоны и нарушения валидатора.
    Слой без data-cls, поэтому разбор листа его не видит. annotations — отметки, оси, земля
    и подписи: оформление листа (шаг 6), на промежуточных шагах их нет.
    """
    over = tops(sheet, cfg)  # настилы и ступени — по размеченным крыльцам до их слияния с навесом
    sheet = porch_roofs.settled(sheet, cfg)
    views = views_of(sheet, cfg.sheet.axes.letters) if len(sheet.facades) > RECT_POINTS else []
    if views:
        return _whole_sheet(sheet, over, views, cfg, violations, annotations)
    return _sides_sheet(sheet, over, cfg, violations, annotations)


def _sides_sheet(sheet: FacadeSheet, over: list[Top], cfg: Config,
                 violations: list[Violation] | None, annotations: bool) -> str:
    """Лист по карточке на сторону — прямоугольный дом и контур не из четырёх направлений."""
    cells, width, height, rights = _layout(sheet, over, cfg.sheet.sheet)
    pen = pen_for(sheet, cfg)
    root = _sheet_canvas(width, height, sheet, cfg, pen, any(t.roof for t in over))
    axes = _axis_labels(sheet, cfg.sheet.axes.letters)
    marks_at, merged = _marks_and_walls(sheet, over, cfg)
    for k, (facade, origin, top, right) in enumerate(
            zip(sheet.facades, cells, over, rights, strict=True)):
        facade, top = _merged_wall(facade, top, k, merged)
        g = _facade_geometry(root, facade, origin, pen, top, decor=True)
        _side_overlay(g, facade, violations)
        if annotations:
            marks = Marks(marks_at, axes[facade.side.index], cfg.sheet)
            _annotations(root, origin, facade.side.length_m, marks, right)
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="unicode")


def _whole_sheet(sheet: FacadeSheet, over: list[Top], views: list[View], cfg: Config,
                 violations: list[Violation] | None, annotations: bool) -> str:
    """Лист цельных видов: карточка на направление взгляда — кровля, трубы и навесы общей
    проекцией поверх стен направления (gf#518, Этап C)."""
    pen = pen_for(sheet, cfg)
    found = [_view_top(sheet, over, view, cfg) for view in views]
    bounds = [_view_extent(sheet, view, top) for view, top in zip(views, found, strict=True)]
    cells, width, height = _grid([b[:2] for b in bounds], [b[2] for b in bounds],
                                 cfg.sheet.sheet)
    root = _sheet_canvas(width, height, sheet, cfg, pen,
                         any(t.roof or t.step_walls for t in found))
    marks_at, merged = _marks_and_walls(sheet, over, cfg)
    for view, top, origin, bound in zip(views, found, cells, bounds, strict=True):
        card = _view_geometry(root, sheet, over, view, top, origin, pen, merged, violations)
        if annotations:
            marks = Marks(marks_at, view.axes, cfg.sheet)
            _annotations(card, origin, view.width, marks, bound[1] - view.width)
    ElementTree.indent(root)
    return ElementTree.tostring(root, encoding="unicode")


def _sheet_canvas(width: float, height: float, sheet: FacadeSheet, cfg: Config, pen: Pen,
                  painted: bool) -> ElementTree.Element:
    """Корень листа: краски и размеры в мм по масштабу; painted — красить стену над карнизом и
    кровлю листа (рисунки их материалов нужны `defs`)."""
    above = [PaletteRole.MAIN, pen.roof] if painted else []
    mm_per_m = 1000 / cfg.sheet.sheet.scale
    defs = [_glass_gradient(), *_patterns(sheet.facades, pen, above)]
    root = canvas(width, height, cfg.css, defs)
    root.set("width", f"{width * mm_per_m:.0f}mm")
    root.set("height", f"{height * mm_per_m:.0f}mm")
    return root


def _marks_and_walls(sheet: FacadeSheet, over: list[Top], cfg: Config
                     ) -> tuple[list[float], dict[int, roof.Whole]]:
    """Отметки уровней и стены со слитым фронтоном — одни на весь лист."""
    marks = levels(sheet.spec, cfg.sheet.levels, _ridge_top(sheet, over))
    return marks, roof.merged_walls(sheet)


def _merged_wall(facade: SideFacade, top: Top, k: int,
                 merged: dict[int, roof.Whole]) -> tuple[SideFacade, Top]:
    """Стена с фронтоном, слитым в одну грань: силуэт по целому контуру, без шва по карнизу."""
    if k not in merged:
        return facade, top
    return facade.model_copy(update={"silhouette": merged[k].silhouette}), top._replace(merged=True)


def _view_geometry(root: ElementTree.Element, sheet: FacadeSheet, over: list[Top], view: View,
                   top: Top, origin: tuple[float, float], pen: Pen,
                   merged: dict[int, roof.Whole],
                   violations: list[Violation] | None) -> ElementTree.Element:
    """Карточка вида: стены от дальних к ближним, затем общий слой — труба, кровля, окна на ней,
    желоба и навесы одной проекцией поверх всех стен, без обрезки по длине короткого отрезка."""
    ox, oy = origin
    card = ElementTree.SubElement(root, "g", {"class": VIEW_CLASS})
    for k in view.sides:
        facade, side_top = _merged_wall(sheet.facades[k], over[k], k, merged)
        g = _facade_geometry(card, facade, (ox + view.offset[k], oy), pen, side_top,
                             decor=True, whole=True)
        _side_overlay(g, facade, violations)
    g = ElementTree.SubElement(card, "g", {
        "class": COMMON_CLASS, "transform": f"translate({num(ox)},{num(oy)}) scale(1,-1)",
        **LINE_ATTRS})
    cornices = [e for f in sheet.facades for e in f.elements if e.cls is ElementClass.CORNICE]
    cornice_h = sorted(e.h_m for e in cornices)[len(cornices) // 2] if cornices else 0.0
    cornice_fill = element_paint(cornices[0], pen) if cornices else ""
    for shape in top.step_walls:
        ElementTree.SubElement(g, "polygon", {"class": "step-wall", "points": points(shape),
                                              "fill": _main(pen)})
        if cornice_h > EPS:
            xs = [x for x, _ in shape]
            z_high = max(y for _, y in shape)
            band = [(min(xs), z_high - cornice_h), (max(xs), z_high - cornice_h),
                    (max(xs), z_high), (min(xs), z_high)]
            ElementTree.SubElement(g, "polygon", {"class": "step-cornice", "points": points(band),
                                                  "fill": cornice_fill})
    _items(g, top, pen, roof_items.ItemKind.CHIMNEY)
    _awnings(g, top, pen)  # столбы и навесы — под свесом кровли: он их и закрывает
    _top_layers(g, top, pen)
    return card


def _shift(shape: Polygon, dx: float) -> Polygon:
    """Многоугольник на dx вправо — из координат стены в координаты вида."""
    return [(x + dx, y) for x, y in shape]


def _moved(view: View, shapes: list[tuple[int, Polygon]]) -> list[Polygon]:
    """Многоугольники сторон на своих местах вида."""
    return [_shift(shape, view.offset[k]) for k, shape in shapes]


def _view_top(sheet: FacadeSheet, over: list[Top], view: View, cfg: Config) -> Top:
    """Всё над карнизом сводного вида в координатах 0…ширина: кровля дома разом, трубы, желоба,
    мансардные и слуховые окна, навесы и стены над карнизом — каждый на своём месте."""
    corners = plan_corners([f.side for f in sheet.facades])
    thickness = cfg.sheet.roof.thickness_m
    house = roof.roofs(sheet)
    cover = (roof.whole_view(house, (view.left, view.u), thickness) if house is not None
             else _moved(view, [(k, p) for k in view.sides for p in over[k].roof]))
    above = _moved(view, [(k, p) for k in view.sides for p in over[k].above])
    seams = [[(x + view.offset[k], y) for x, y in seam]
             for k in view.sides for seam in over[k].seams]
    lights = [skylights.raised(s, thickness + cfg.sheet.skylight.lift_m)
              for s in skylights.find(sheet, cfg.sheet.skylight)]
    step_walls = (_view_step_walls(sheet, corners, view)
                  if house is None and parts.stepped(sheet) else [])
    if step_walls:
        for shape in step_walls:
            xs = [x for x, _ in shape]
            z_high = max(y for _, y in shape)
            cover.append(_flat_plate(min(xs), max(xs), 0.0, 0.0, z_high, thickness))
    return Top(above, cover, seams, items=_view_items(sheet, corners, view, cfg),
               skylights=skylights.on_view(lights, view.left, view.u, cover),
               dormer=dormers.view(dormers.build(sheet, cfg), (view.left, view.u), thickness,
                                   [*cover, *above]),
               awnings=_view_awnings(sheet, corners, view, cfg, cover),
               overhang=max(over[k].overhang for k in view.sides),
               step_walls=step_walls)


def _view_step_walls(sheet: FacadeSheet, corners: list[Point], view: View) -> list[Polygon]:
    """Проекция закрывающих стен перепада ступенчатого дома с плоской крышей на сводный 2D-вид
    (gf#567): только стены, обращённые нормалью в сторону зрителя этого вида."""
    toward = (view.u[1], -view.u[0])
    out: list[Polygon] = []
    for w in parts.step_wall_segments(parts.slabs(sheet, corners)):
        if _dot(w.normal, toward) <= EPS:
            continue
        u0 = _dot((w.a[0] - view.left[0], w.a[1] - view.left[1]), view.u)
        u1 = _dot((w.b[0] - view.left[0], w.b[1] - view.left[1]), view.u)
        if abs(u1 - u0) > EPS:
            lo, hi = min(u0, u1), max(u0, u1)
            out.append([(lo, w.z_low), (hi, w.z_low), (hi, w.z_high), (lo, w.z_high)])
    return out


def _view_items(sheet: FacadeSheet, corners: list[Point], view: View,
                cfg: Config) -> list[tuple[roof_items.ItemKind, Polygon]]:
    """Единая проекция всех глубин вида: дымоходы и торцы попадают на неё один раз."""
    found = roof_items.roof_items(sheet, cfg.sheet.roof_items)
    k = view.sides[0]
    return [(kind, _shift(shape, view.offset[k]))
            for kind, shape in roof_items.view(found, corners, k, view.sides)]


def _view_awnings(sheet: FacadeSheet, corners: list[Point], view: View, cfg: Config,
                  cover: list[Polygon] | None = None) -> list[tuple[porch_roofs.Part, Polygon]]:
    """Навесы и угловые колонны вида — так же, срезом одной стороны, сдвинутым на место."""
    found = porch_roofs.find(sheet, cfg)
    posts = porch_roofs.corner_posts(sheet, cfg)
    k = view.sides[0]
    local = [_shift(p, -view.offset[k]) for p in cover or ()]
    return [(part, _shift(shape, view.offset[k])) for part, shape in porch_roofs.view(
        found, corners, k, posts, cfg.sheet.porch_roof.wing_wall_m, local)]


def _view_extent(sheet: FacadeSheet, view: View, top: Top) -> tuple[float, float, float]:
    """Левый и правый край рисунка вида и его верх: стены на своих местах и всё над карнизом —
    свес и навес выходят за стену, и ячейка должна их вмещать."""
    shapes = [*top.above, *top.roof, *top.seams, *top.step_walls, *(p for _, p in top.items),
              *(p for _, p in top.awnings), *(p for _, p in top.dormer),
              *(p for pair in top.skylights for p in pair)]
    xs = [view.offset[k] + x for k in view.sides
          for x in (0.0, sheet.facades[k].side.length_m)]
    xs += [x for shape in shapes for x, _ in shape]
    ys = [y for k in view.sides for _, y in sheet.facades[k].silhouette or []]
    ys += [y for shape in shapes for _, y in shape]
    return min(0.0, min(xs)), max(view.width, max(xs)), max(ys)


def _ridge_top(sheet: FacadeSheet, over: list[Top]) -> float | None:
    """Верх кровли для отметки конька: у плоской крыши конька нет; плита плоской части — верх
    крыши, но не конёк, и в отметку идёт только если выше карниза (тогда это верх кровли)."""
    if not roof.builds(sheet):
        return None
    top = max((max(y for shape in t.roof for _, y in shape) for t in over if t.roof),
              default=sheet.spec.eaves_m)
    return top if top > sheet.spec.eaves_m + EPS else None


def facade_svg(facade: SideFacade, pen: Pen, over: Top = NOTHING_ABOVE) -> str:
    """Одна стена без подписей: SVG ровно по стене (длина × верх силуэта), левый край — x = 0.
    Для текстуры дома объёмом (render/house3d.py); `over` — фронтон, если силуэт уже с ним."""
    top = _top(facade)
    main: list[str | None] = [PaletteRole.MAIN] if over.above else []
    root = canvas(facade.side.length_m, top, pen.cfg.css,
                  [_glass_gradient(), *_patterns([facade], pen, main)])
    if len(facade.silhouette or []) > RECT_POINTS:  # ступень (gf#322): над ней — не белый фон
        root.remove(next(e for e in root if e.get("class") == "background"))
    _facade_geometry(root, facade, (0.0, top), pen, over)
    return ElementTree.tostring(root, encoding="unicode")


def facade_roof_svg(sheet: FacadeSheet, cfg: Config, k: int) -> str:
    """Один фасад листа вместе с кровлей над ним, без подписей: то, как его рисует лист, но
    кадр — по стене и свесу, а не по всему листу. Для образцов каталога смотрелки (gf#354)."""
    facade, top = sheet.facades[k], tops(sheet, cfg)[k]
    pen, pad = pen_for(sheet, cfg), sheet.spec.roof.reach
    above = [PaletteRole.MAIN, pen.roof] if top.roof else []
    root = canvas(facade.side.length_m + 2 * pad, top.height(facade), cfg.css,
                  [_glass_gradient(), *_patterns([facade], pen, above)])
    _facade_geometry(root, facade, (pad, top.height(facade)), pen, top)
    return ElementTree.tostring(root, encoding="unicode")


def palette_colors(spec: HouseSpec, cfg: Config) -> dict[str, str]:
    """id материала палитры → цвет: свой или цвет вида из библиотеки."""
    kinds = cfg.library.kinds
    colors = {}
    for m in spec.materials:
        if m.color is None and m.kind not in kinds:
            raise ValueError(f"материал {m.id}: нет цвета, и вида {m.kind} нет в библиотеке")
        colors[m.id] = m.color or kinds[m.kind]
    return colors


def _hatch_of(material: str, pen: Pen) -> Hatch | None:
    """Рисунок вида материала палитры; вида нет в [patterns] библиотеки — None, заливка цветом.
    Единственное место, где решается, рисунком ли залит материал: `paint` и `_patterns`."""
    return pen.cfg.library.patterns.get(pen.kinds[material])


def paint(material: str, pen: Pen) -> str:
    """Чем залить зону или элемент из материала палитры: рисунком вида (`url(#…)` на паттерн
    листа), если у вида он есть в библиотеке, иначе цветом."""
    color = pen.colors[material]
    if _hatch_of(material, pen) is None:
        return color
    return f"url(#{hatch.pattern_id(pen.kinds[material], color)})"


def swatch(material: str, pen: Pen) -> dict | None:
    """Ячейка рисунка материала для 3D (gf#353): SVG и её размер в метрах; рисунка у вида нет —
    None, 3D красит цветом. Тот же рисунок и цвет, что у `paint` на листе."""
    look = _hatch_of(material, pen)
    if look is None:
        return None
    width, height = hatch.tile_m(look)
    return {"svg": hatch.swatch(pen.kinds[material], look, pen.colors[material],
                                pen.cfg.library.pattern_darken),
            "width_m": width, "height_m": height}


def _canopy_roof(e: Element, pen: Pen) -> str | None:
    """Материал кровли дома для козырька (gf#562): козырёк визуально совпадает с крышей."""
    if e.cls is ElementClass.CANOPY:
        roof_mat = pen.roof or PaletteRole.ROOF
        if roof_mat in pen.colors:
            return roof_mat
    return None


def element_material(e: Element, pen: Pen) -> str | None:
    """Материал палитры, которым элемент залит на листе, — или None, если он залит цветом класса."""
    if (roof_mat := _canopy_roof(e, pen)) is not None:
        return roof_mat
    return e.material if _by_material(e, pen) else None


def _by_material(e: Element, pen: Pen) -> bool:
    """Элемент залит материалом палитры: материал есть, акцента обрамления у него нет, а класс не
    из unhatched_cls (те рисуют себя сами). Одно правило на заливку элемента (`element_paint`) и
    на набор паттернов листа."""
    return (e.material is not None and pen.accent(e) is None
            and e.cls not in pen.cfg.library.unhatched_cls)


def _painted(facade: SideFacade, pen: Pen) -> list[str]:
    """Материалы, которыми на этой стене красят зоны и элементы."""
    by_material = [m for e in facade.elements if (m := element_material(e, pen)) is not None]
    return [z.material for z in facade.zones] + by_material


def _patterns(facades: list[SideFacade], pen: Pen,
              above: Sequence[str | None] = ()) -> list[ElementTree.Element]:
    """Рисунки материалов, которые нужны листу, — по одному на пару вид × цвет, а не на зону;
    `above` — материалы над карнизом (стена выше карниза и кровля, gf#320)."""
    found = {}
    painted = [m for f in facades for m in _painted(f, pen)] + [m for m in above if m in pen.colors]
    for material in painted:
        kind, color = pen.kinds[material], pen.colors[material]
        if (look := _hatch_of(material, pen)) is not None:
            found.setdefault(hatch.pattern_id(kind, color),
                             hatch.pattern(kind, look, color, pen.cfg.library.pattern_darken))
    return list(found.values())


def _top(facade: SideFacade) -> float:
    return max(y for _, y in facade.silhouette or [])


def _extent(facade: SideFacade, top: Top) -> tuple[float, float]:
    """Левый и правый край рисунка фасада по x от стены: силуэт, кровля, навесы и столбы — свес
    выходит за стену, и ячейка должна его вмещать, иначе навес обрежется краем листа."""
    shapes = [facade.silhouette or [], *top.above, *top.roof, *top.seams,
              *(p for _, p in top.items), *(p for _, p in top.awnings),
              *(p for _, p in top.dormer)]
    xs = [x for shape in shapes for x, _ in shape]
    if not xs:
        return 0.0, facade.side.length_m
    return min(0.0, min(xs)), max(facade.side.length_m, max(xs))


def _layout(sheet: FacadeSheet, over: list[Top], lay: SheetLayout
            ) -> tuple[list[tuple[float, float]], float, float, list[float]]:
    """Фасады рядами по lay.columns; (ox, oy) — левый край стены и уровень земли. Выносы свесов и
    боковых навесов — в ширине ячейки и в отступе слева; `right` — насколько рисунок правее стены
    (от этого отодвигаются отметки уровней)."""
    extents = [_extent(f, t) for f, t in zip(sheet.facades, over, strict=True)]
    heights = [t.height(f) for f, t in zip(sheet.facades, over, strict=True)]
    cells, width, height = _grid(extents, heights, lay)
    rights = [hi - f.side.length_m for f, (_, hi) in zip(sheet.facades, extents, strict=True)]
    return cells, width, height, rights


def _grid(extents: list[tuple[float, float]], heights: list[float], lay: SheetLayout
          ) -> tuple[list[tuple[float, float]], float, float]:
    """Места карточек рядами по lay.columns; (ox, oy) — левый край рисунка и уровень земли."""
    col_w = max(hi - lo for lo, hi in extents) + lay.gap_x_m
    row_h = max(heights) + lay.gap_y_m
    cells = []
    for i, (lo, _) in enumerate(extents):
        row, col = divmod(i, lay.columns)
        ground = lay.margin_top_m + (row + 1) * row_h - lay.gap_y_m
        cells.append((lay.margin_left_m + col * col_w - lo, ground))
    rows = math.ceil(len(extents) / lay.columns)
    return cells, lay.margin_left_m + lay.columns * col_w, lay.margin_top_m + rows * row_h


def _facade_geometry(root: ElementTree.Element, facade: SideFacade, origin,
                     pen: Pen, top: Top = NOTHING_ABOVE,
                     decor: bool = False, whole: bool = False) -> ElementTree.Element:
    """Геометрия стены в группе с осью y вверх; whole — стена на сводном виде: кровля, труба и
    навесы рисуются общей группой вида (`_view_geometry`), здесь только стена."""
    ox, oy = origin
    g = ElementTree.SubElement(root, "g", {
        "class": sheet_format.FACADE_CLASS, sheet_format.SIDE: str(facade.side.index),
        "transform": f"translate({num(ox)},{num(oy)}) scale(1,-1)",
    })
    silhouette = points(facade.silhouette or [])
    ElementTree.SubElement(g, "polygon", {"class": "wall", "points": silhouette,
                                 "fill": pen.cfg.library.fill.wall})
    for z in facade.zones:
        _zone(g, z, pen)
    if decor:
        _cast_shadow(g, facade, top)
        _decor_layer(g, facade, pen)
    # Контур — до элементов: карниз у края стены ложится поверх линии, а не под неё.
    outline = {"class": "outline", "points": silhouette}
    if not top.merged:
        ElementTree.SubElement(g, "polygon", outline)
    if not whole:  # труба — за стеной над карнизом и кровлей
        _items(g, top, pen, roof_items.ItemKind.CHIMNEY)
    _above_eaves(g, top, pen)
    if top.merged:  # фронтон закрыл верх контура: рисуем его по целому силуэту
        ElementTree.SubElement(g, "polygon", outline)
    room = None if top.gable is None else window_shape.gable_room(
        facade.side.length_m, min(y for _, y in top.gable), top.gable,
        pen.cfg.checks.slope_offset_m)
    by = {e.id: e for e in facade.elements}
    for e in _draw_order(facade.elements):
        _element(g, e, pen, facade, _shape(e, room), _casing_shape(e, by, room),
                 hide_cornice=top.merged)
    if not whole:
        _top_layers(g, top, pen)
        _awnings(g, top, pen)
    return g


Z_ORDER = {ElementClass.MOLDING: 0, ElementClass.BLIND: 2, ElementClass.SILL: 2,
           ElementClass.CANOPY: 2}  # наличник — под окном, остальное обрамление — поверх


def _draw_order(elements: list[Element]) -> list[Element]:
    """Z-order элементов стены: наличник всегда до окна и двери, подоконник, козырёк и ставня —
    после, чтобы наличник не закрашивал окно, а обрамление легло поверх проёма (gf#518)."""
    return sorted(elements, key=lambda e: Z_ORDER.get(e.cls, 1))


def _cast_shadow(g: ElementTree.Element, facade: SideFacade, top: Top) -> None:
    """Падающая тень свеса кровли на верхнюю полосу карнизной стены (gf#518): мягкая, без обводки,
    шириной по выносу свеса (`overhang_m`). На фронтоне (`top.above`) свес наклонный — не рисуем."""
    if not top.roof or top.overhang <= EPS or top.above:
        return
    shade = min(top.overhang * 0.7, 0.55)
    eaves = min(y for shape in top.roof for _, y in shape)
    node = box(g, "cast-shadow", (0.0, eaves - shade, facade.side.length_m, shade))
    node.set("fill", "#000000")
    node.set("fill-opacity", "0.14")
    node.set("stroke", "none")


def decor_fill(pen: Pen) -> str:
    """Заливка стилевого декора (gf#542): отделка дома, без неё — цвет балок из `[decor]`. Им же
    красит 3D (render/house3d.py)."""
    return pen.colors.get(PaletteRole.TRIM, pen.cfg.styles.decor.color)


def _decor_layer(g: ElementTree.Element, facade: SideFacade, pen: Pen) -> None:
    """Стилевой декор поверх стены и до проёмов: полигоны балок, руста и пилястр с `data-decor`,
    без `data-cls` — разбор листа их не видит (gf#542)."""
    found = wall_decor(facade, pen.spec, pen.cfg)
    look = pen.cfg.styles.decor
    style = f"stroke:{look.seam};stroke-width:{num(look.seam_w_m)}px"
    for piece in found.pieces:
        ElementTree.SubElement(g, "polygon", {
            "class": f"wall-decor-{found.kind}", "data-decor": piece.part,
            "points": points(piece.shape), "fill": decor_fill(pen), "style": style,
        })


def _above_eaves(g: ElementTree.Element, top: Top, pen: Pen) -> None:
    """Стена над карнизом — основной отделкой, как стена под ним; слитая со стеной — без обводки
    (контур рисуется по целому силуэту)."""
    extra = {"stroke": "none"} if top.merged else {}
    for shape in top.above:
        ElementTree.SubElement(g, "polygon", {"class": "above-eaves", "points": points(shape),
                                              "fill": _main(pen)} | extra)


def _top_layers(g: ElementTree.Element, top: Top, pen: Pen) -> None:
    """Слои над карнизом, поверх стены: кровля, окна и желоба на ней."""
    for shape in top.roof:  # кровля — поверх: свес закрывает верх стены
        ElementTree.SubElement(g, "polygon", {"class": "roof", "points": points(shape),
                                              "fill": _roof_fill(pen)})
    for frame, glass in top.skylights:  # мансардные окна — на кровле поверх неё
        for shape, name, fill in ((frame, "skylight", SKYLIGHT_FRAME_FILL),
                                  (glass, "skylight-glass", GLASS_GRAD_FILL)):
            ElementTree.SubElement(g, "polygon", {"class": name, "points": points(shape),
                                                  "fill": fill})
    for part, shape in top.dormer:  # слуховые окна — на кровле дома (gf#457)
        ElementTree.SubElement(g, "polygon", {"class": f"dormer-{part}", "points": points(shape),
                                              "fill": _dormer_fill(part, pen)})
    for seam in top.seams:  # примыкание кровли нижней части к стене верхней
        ElementTree.SubElement(g, "polyline", {"class": "outline joint", "points": points(seam)})
    _items(g, top, pen, roof_items.ItemKind.GUTTER)  # желоб и трубы — на кромке кровли и стене
    _items(g, top, pen, roof_items.ItemKind.PIPE)


def _awnings(g: ElementTree.Element, top: Top, pen: Pen) -> None:
    """Навесы на столбах (gf#472): кровля — цветом кровли дома; колонны, перила и настил — по
    материалу вида (gf#539): белая классика, брус, камень постамента, металл, стекло."""
    for part, shape in top.awnings:
        ElementTree.SubElement(g, "polygon", {"class": f"porch-{part}", "points": points(shape),
                                              "fill": porch_fill(part, pen)})


def porch_fill(part: porch_roofs.Part, pen: Pen) -> str:
    """Заливка куска террасы на листе и в 3D: по породе колонны, стеклу или ограждению; кровля —
    цветом кровли дома, настил — цоколя."""
    look = pen.cfg.sheet.porch_roof
    if part in (porch_roofs.Part.POST, porch_roofs.Part.POST_BRACE, porch_roofs.Part.RAIL,
                porch_roofs.Part.COLUMN):
        return look.post_fill
    if part is porch_roofs.Part.POST_LIGHT:
        return pen.colors.get(PaletteRole.TRIM, COLUMN_LIGHT)
    if part is porch_roofs.Part.POST_STONE:
        return deck_fill(pen)
    if part is porch_roofs.Part.METAL:
        return pen.colors.get(PaletteRole.TRIM, METAL_FILL)
    if part is porch_roofs.Part.RAIL_PANE:
        return GLASS_GRAD_FILL
    if part in (porch_roofs.Part.DECK, porch_roofs.Part.STEP):
        return deck_fill(pen)
    if part in (porch_roofs.Part.WING, porch_roofs.Part.GABLE):
        return _main(pen)
    return _roof_fill(pen)



def deck_fill(pen: Pen) -> str:
    """Цвет настила под навесом: цоколя дома, как у крыльца двери; в палитре его нет — из
    `[porch_roof]`. Им же красят настил в 3D и IFC."""
    return pen.colors.get(PaletteRole.PLINTH, pen.cfg.sheet.porch_roof.deck_fill)


def _items(g: ElementTree.Element, top: Top, pen: Pen, kind: roof_items.ItemKind) -> None:
    """Труба, желоба или водосточные трубы вида (gf#454): цвет — из `[roof_items]` листа."""
    look = pen.cfg.sheet.roof_items
    fill = look.chimney_fill if kind is roof_items.ItemKind.CHIMNEY else look.gutter_fill
    for found, shape in top.items:
        if found is kind:
            ElementTree.SubElement(g, "polygon", {"class": f"roof-item {kind}",
                                                  "points": points(shape), "fill": fill})


def _main(pen: Pen) -> str:
    main = PaletteRole.MAIN
    return paint(main, pen) if main in pen.colors else pen.cfg.library.fill.wall


def _dormer_fill(part: dormers.Part, pen: Pen) -> str:
    """Заливка куска дормера: стена — цвет стен, крыша — кровли, окно — стекла."""
    if part is dormers.Part.GLASS:
        return GLASS_GRAD_FILL
    return _main(pen) if part is dormers.Part.WALL else _roof_fill(pen)


def _roof_fill(pen: Pen) -> str:
    """Кровля — материалом крыши дома, если он в палитре; иначе заливкой «прочее»."""
    material = pen.roof
    return paint(material, pen) if material in pen.colors else pen.cfg.library.fill.other


def _side_overlay(g: ElementTree.Element, facade: SideFacade,
                  violations: list[Violation] | None) -> None:
    """Нарушения валидатора этой стены поверх её геометрии (трасса шагов 4–5)."""
    if violations is not None:
        _overlay(g, facade, [v for v in violations if v.side == facade.side.index])


def _overlay(g: ElementTree.Element, facade: SideFacade, violations: list[Violation]) -> None:
    """Запретные зоны — полосой во всю высоту стены, зона под кровлей соседней части — по своей
    высоте; нарушение — рамкой вокруг элемента, а без элемента (углы, проём плана) — рамкой по
    стене."""
    top = _top(facade)
    for z in facade.side.forbidden:
        y0, y1 = (0.0, top) if z.y0_m is None or z.y1_m is None else (z.y0_m, z.y1_m)
        box(g, "forbidden-zone", (z.x0_m, y0, z.x1_m - z.x0_m, y1 - y0))
    boxes = {e.id: (e.x_m, e.y_m, e.w_m, e.h_m) for e in facade.elements}
    for v in violations:
        frame = boxes.get(v.element or "", (0.0, 0.0, facade.side.length_m, top))
        node = box(g, f"violation {v.severity}", frame)
        ElementTree.SubElement(node, "title").text = f"{v.rule}: {v.message}"


def _zone(g: ElementTree.Element, z: MaterialZone, pen: Pen) -> None:
    ElementTree.SubElement(g, "polygon", {
        sheet_format.ROLE: z.role, sheet_format.MATERIAL: z.material, "points": points(z.shape),
        "fill": paint(z.material, pen),
    })


def element_fill(e: Element, pen: Pen) -> str:
    """Цвет элемента: акцент обрамления у ставен и двери (gf#510), кровля дома у козырька
    (gf#562), иначе материал палитры дома, иначе цвет класса из библиотеки. Им же красит
    выступы дом объёмом (render/house3d.py)."""
    if (accent := pen.accent(e)) is not None:
        return accent
    if (roof_mat := _canopy_roof(e, pen)) is not None:
        return pen.colors[roof_mat]
    lib = pen.cfg.library
    return pen.colors.get(e.material or "", lib.class_fill.get(e.cls, lib.fill.other))


def element_paint(e: Element, pen: Pen) -> str:
    """Заливка прямоугольника элемента: рисунок вида его материала, а без рисунка или у класса
    из unhatched_cls — цвет (element_fill)."""
    if (material := element_material(e, pen)) is not None:
        return paint(material, pen)
    return element_fill(e, pen)


def _glass(g: ElementTree.Element, e: Element, attrs: dict[str, str],
           shape: Polygon | None, cfg: Config) -> None:
    """Стекло окна поверх рамки: у окна не прямоугольником (gf#319) — контур, деление рамы внутри
    него; у прямоугольного — деление рамы по рамке. Внутри — тонкая обводка створки (gf#518)."""
    rect = (e.x_m, e.y_m, e.w_m, e.h_m)
    area = (shapely.Polygon(shape) if shape
            else shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m))
    if shape:
        drawn = {"class": "window-shape", "points": points(shape),
                 "fill": attrs["fill"]}
        if "stroke" in attrs:
            drawn["stroke"] = attrs["stroke"]
        ElementTree.SubElement(g, "polygon", drawn)
    _sash(g, area)
    if e.variant is not None:
        _mullions(g, e, cfg, rect, None if shape is None else area)


def _sash(g: ElementTree.Element, area: shapely.Polygon) -> None:
    """Внутренняя обводка створки: отступ `SASH_INSET_M` внутрь проёма, без `data-*`."""
    inner = area.buffer(-SASH_INSET_M)
    if inner.is_empty or inner.geom_type != "Polygon":
        return
    ElementTree.SubElement(g, "polygon", {"class": "window-sash", "fill": "none",
                                          "points": points(list(inner.exterior.coords)[:-1])})


def _shape(e: Element, room: window_shape.Gable | None) -> Polygon | None:
    """Контур окна не прямоугольником — по его виду (gf#319); прямоугольное окно — None."""
    if e.cls is not ElementClass.WINDOW:
        return None
    return _not_box(e, window_shape.outline(e, room))


def _not_box(e: Element, shape: Polygon) -> Polygon | None:
    """Контур, если он не прямоугольник рамки элемента, иначе None."""
    box = shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
    return None if shapely.Polygon(shape).equals(box) else shape


def _casing_shape(e: Element, by: dict[str, Element],
                  room: window_shape.Gable | None) -> Polygon | None:
    """Контур наличника окна не прямоугольником (gf#319); наличник прямоугольного окна — None."""
    w = by.get(e.parent or "")
    if e.cls is not ElementClass.MOLDING or w is None or w.cls is not ElementClass.WINDOW:
        return None
    return _not_box(e, window_shape.casing(w, e, room))


def _element(g: ElementTree.Element, e: Element, pen: Pen, facade: SideFacade,
             shape: Polygon | None = None, round_casing: Polygon | None = None,
             *, hide_cornice: bool = False) -> None:
    attrs, arch_parent, framed = _rect_attrs(e, pen, facade, shape, round_casing,
                                             hide_cornice=hide_cornice)
    ElementTree.SubElement(g, "rect", attrs)
    if e.cls is ElementClass.WINDOW:
        _glass(g, e, attrs, shape, pen.cfg)
    elif e.cls is ElementClass.DOOR:
        _door(g, e, pen)
    elif e.cls is ElementClass.PORCH:
        _porch_risers(g, e, pen)
    elif e.cls is ElementClass.BLIND:
        _blind(g, e, pen, facade, arch_parent)
    elif framed:
        drawn = (trim.casing_round(g, round_casing) if round_casing is not None
                 else _outline(g, e, pen, facade))
        drawn.set("fill", attrs["fill"])


def _rect_attrs(e: Element, pen: Pen, facade: SideFacade, shape: Polygon | None,
                round_casing: Polygon | None,
                *, hide_cornice: bool = False) -> tuple[dict[str, str], Element | None, bool]:
    """Атрибуты прямоугольника элемента для разбора и записи, родитель-арка ставни и признак
    «рисуется контуром, а не прямоугольником»."""
    attrs = {
        sheet_format.CLS: e.cls, sheet_format.ID: e.id,
        "x": num(e.x_m), "y": num(e.y_m), "width": num(e.w_m), "height": num(e.h_m),
        "fill": element_paint(e, pen),
    }
    optional = {sheet_format.FLOOR: e.floor, sheet_format.PARENT: e.parent}
    attrs |= {k: str(v) for k, v in optional.items() if v is not None} | _material(e, facade.zones)
    if e.variant is not None:
        attrs[sheet_format.VARIANT] = sheet_format.encode_variant(e.variant)
    if e.fixed:
        attrs[sheet_format.FIXED] = ",".join(e.fixed)
    if e.cls is ElementClass.WINDOW:
        attrs["fill"] = GLASS_GRAD_FILL  # материал окна красит раму
        if e.material:
            attrs["stroke"] = pen.colors[e.material]
    framed = _framed(e, pen) or round_casing is not None
    if framed or shape:  # рисунок вида — не прямоугольник: прямоугольник остаётся для разбора
        attrs["class"] = "trim-frame"
    elif e.cls is ElementClass.WINDOW:
        attrs["class"] = "window-pane"
    arch_parent = _arch_parent(e, facade)
    if arch_parent is not None:  # арочная ставня: контур — path, прямоугольник — рамка разбора
        attrs["class"] = "trim-frame"
        attrs["fill"] = "none"
    if hide_cornice and e.cls is ElementClass.CORNICE:
        # Фронтон слит со стеной (как в 3D): карниз остаётся в DOM для разбора, но без шва по базе
        attrs["class"] = "trim-frame"
        attrs["fill"] = "none"
    return attrs, arch_parent, framed


def _blind(g: ElementTree.Element, e: Element, pen: Pen, facade: SideFacade,
           arch_parent: Element | None) -> None:
    """Ставня: у арочного окна верх створки — дугой окна, у остальных — рисунок вида."""
    if arch_parent is not None:
        _arch_shutter(g, e, arch_parent, pen, facade)
        return
    trim.shutter(g, e, pen.cfg.derive.find("shutters", pen.trim.shutters), pen.cfg.sheet.trim)


def _arch_parent(e: Element, facade: SideFacade) -> Element | None:
    """Арочное окно — родитель ставни: только у него верх створки идёт дугой (gf#511)."""
    if e.cls is not ElementClass.BLIND or e.parent is None:
        return None
    parent = next((p for p in facade.elements if p.id == e.parent), None)
    if parent is None or parent.cls is not ElementClass.WINDOW or parent.variant is None:
        return None
    return parent if parent.variant.kind is VariantKind.ARCH else None


def _arch_shutter(g: ElementTree.Element, e: Element, window: Element, pen: Pen,
                  facade: SideFacade) -> None:
    """Ставня арочного окна: контур створки — половина дуги арки окна (левая створка — левая,
    правая — правая), рисунок вида обрезан контуром; прямоугольник остаётся рамкой разбора."""
    d, contour = _arch_contour(e, window)
    clip = f"arch-{facade.side.index}-{e.id}"
    ElementTree.SubElement(ElementTree.SubElement(g, "clipPath", {"id": clip}), "polygon",
                           {"points": points(contour)})
    ElementTree.SubElement(g, "path", {"d": d, "fill": element_paint(e, pen)})
    decor = ElementTree.SubElement(g, "g", {"clip-path": f"url(#{clip})"})
    trim.shutter(decor, e, pen.cfg.derive.find("shutters", pen.trim.shutters),
                 pen.cfg.sheet.trim)


def _arch_endpoints(e: Element, window: Element) -> tuple[float, Point, Point]:
    """Радиус арки и верхние точки (a, b) арочной створки: у петли — пята, у края — верх."""
    r = min(window.h_m, window.w_m / 2)
    spring, top = window.y_m + window.h_m - r, window.y_m + window.h_m
    left = e.x_m + e.w_m <= window.x_m + EPS
    y0, y1 = (top, spring) if left else (spring, top)
    return r, (e.x_m, y0), (e.x_m + e.w_m, y1)


def arch_shutter_contour(e: Element, window: Element) -> Polygon:
    """Многоугольник арочной створки (как в 2D SVG, для 3D-экструзии в house3d.py)."""
    _, a, b = _arch_endpoints(e, window)
    return shutter_contour(a, b, e.y_m)


def _arch_contour(e: Element, window: Element) -> tuple[str, Polygon]:
    """Контур арочной створки: половина дуги окна, отражённая на створку (у петли — уровень
    пяты арки, у свободного края — верх); d — путь, contour — тот же контур точками для обрезки."""
    r, a, b = _arch_endpoints(e, window)
    d = (f"M {num(a[0])} {num(e.y_m)} L {num(a[0])} {num(a[1])} "
         f"A {num(e.w_m)} {num(r)} 0 0 0 {num(b[0])} {num(b[1])} L {num(b[0])} {num(e.y_m)} Z")
    return d, shutter_contour(a, b, e.y_m)


def shutter_contour(a: Point, b: Point, bottom: float) -> Polygon:
    """Четверть эллипса от a до b для обрезки рисунка и полилинии CAD."""
    x0, y0 = a
    x1, y1 = b
    cx, cy = (x0, y1) if y0 > y1 else (x1, y0)
    start = math.pi / 2 if y0 > y1 else math.pi
    step = max(2, window_shape.ARC_POINTS // 4)
    angles = (start - math.pi / 2 * k / step for k in range(1, step))
    arc = [(cx + (x1 - x0) * math.cos(t), cy + abs(y1 - y0) * math.sin(t)) for t in angles]
    return [(x0, bottom), a, *arc, b, (x1, bottom)]


def foot_of(e: Element, elements: list[Element]) -> float:
    """Низ проёма, к которому прикреплён выводимый элемент (родитель); родителя нет — свой низ.
    Столбы навеса опускаются до него (рисунок и 3D)."""
    return next((p.y_m for p in elements if p.id == e.parent), e.y_m)


def _porch_risers(g: ElementTree.Element, e: Element, pen: Pen) -> None:
    """Ступени крыльца: горизонтали подступёнков на прямоугольнике `porch` — как ступени в 3D
    (`porch_steps`), без `data-*`: разбор листа их не видит (gf#518)."""
    steps = max(1, math.ceil(e.h_m / pen.cfg.drawing.house3d.riser_m - EPS))
    for i in range(1, steps):
        y = e.y_m + e.h_m * i / steps
        add_line(g, "porch-riser", (e.x_m, y), (e.x_m + e.w_m, y))


def _door(g: ElementTree.Element, e: Element, pen: Pen) -> None:
    """Дверь: рисунок полотна — по виду дома, стекло поверх него — по варианту элемента."""
    leaf = pen.cfg.derive.look("door", pen.trim.door)
    trim.door(g, e, leaf)
    for glass, divided in door_panes(e, pen):
        box(g, "door-glass", glass).set("fill", GLASS_GRAD_FILL)
        if divided:
            _mullions(g, e, pen.cfg, glass)


def door_panes(e: Element, pen: Pen):
    """Боковые стёкла всегда цельные, переплёт относится только к варианту полотна."""
    leaf = pen.cfg.derive.look("door", pen.trim.door)
    for pane in trim.sidelights(e, leaf):
        yield pane, False
    if e.variant is not None:
        for pane in _door_glass(e, pen, leaf):
            yield pane, True


def door_glass(e: Element, pen: Pen) -> list[tuple[float, float, float, float]]:
    return [pane for pane, _ in door_panes(e, pen)]


def _door_glass(e: Element, pen: Pen, leaf: DoorLeaf) -> list[tuple[float, float, float, float]]:
    """Где у двери стекло: `glazed` — область вида полотна (без неё — прежняя полоса), `transom` —
    ровно одна фрамуга сверху, в высоте элемента (gf#511)."""
    look = pen.cfg.sheet.door
    x, y, w, h = trim.leaf_box(e, leaf)
    if e.variant is not None and e.variant.kind is VariantKind.TRANSOM:
        return [(x, y + h - h * look.transom_share, w, h * look.transom_share)]
    if leaf.glass:
        return [(x + w * x0, y + h * y0, w * (x1 - x0), h * (y1 - y0))
                for x0, y0, x1, y1 in leaf.glass]
    low, high = look.glazed_span
    return [(x + w * look.glass_inset, y + h * low, w * (1 - 2 * look.glass_inset),
             h * (high - low))]


def _framed(e: Element, pen: Pen) -> bool:
    """Элемент со своим контуром (сандрик, двускатный и прочие козырьки): прямоугольник остаётся
    только для разбора, красится контур."""
    if e.cls is ElementClass.CANOPY:
        look = pen.cfg.derive.find("canopy", pen.trim.canopy)
        return look is not None and trim.canopy_framed(look.shape)
    if e.cls is ElementClass.MOLDING:
        look = pen.cfg.derive.find("casing", pen.trim.casing)
        return look is not None and trim.casing_framed(look.shape)
    return False


def _outline(g: ElementTree.Element, e: Element, pen: Pen,
             facade: SideFacade) -> ElementTree.Element:
    if e.cls is ElementClass.CANOPY:
        look = pen.cfg.derive.find("canopy", pen.trim.canopy)
        return trim.canopy(g, e, look, pen.cfg.sheet.trim, foot_of(e, facade.elements))
    return trim.casing(g, e, pen.cfg.derive.find("casing", pen.trim.casing))


def _material(e: Element, zones: list[MaterialZone]) -> dict[str, str]:
    """Материал элемента в SVG (`facade: Элементы в SVG`): свой, а без своего — зоны под его
    центром (верхней на листе, то есть последней) с пометкой, что он не свой. Цвет от этого
    не меняется: окно и дверь без своего материала красятся по классу."""
    if e.material is not None:
        return {sheet_format.MATERIAL: e.material}
    center = shapely.Point(e.x_m + e.w_m / 2, e.y_m + e.h_m / 2)
    under = [z for z in zones if shapely.Polygon(z.shape).covers(center)]
    if not under:
        return {}
    return {sheet_format.MATERIAL: under[-1].material, sheet_format.ZONE_MATERIAL: "true"}


def _mullions(g: ElementTree.Element, e: Element, cfg: Config, glass: tuple[float, ...],
              inside: shapely.Polygon | None = None) -> None:
    """Деление стекла на створки — линии поверх него, в разбор не входят; схема переплёта
    (`variant.muntin`) рисует свой рисунок, без схемы — прежняя сетка `cols × rows`; у окна не
    прямоугольником — в пределах контура (inside)."""
    for a, b in mullion_segments(e, cfg, glass, inside):
        add_line(g, "mullion", a, b)


def mullion_segments(e: Element, cfg: Config, glass: tuple[float, ...],
                     inside: shapely.Polygon | None = None):
    """Переплёт в координатах стены, обрезанный тем же контуром в SVG и объёме."""
    for a, b in _mullion_lines(e.variant, glass, cfg):
        if inside is not None:
            cut = inside.intersection(shapely.LineString([a, b]))
            if cut.is_empty or cut.geom_type != "LineString":
                continue
            a, b = cut.coords[0], cut.coords[-1]
        yield a, b


def _mullion_lines(v: OpeningVariant | None, box: tuple[float, ...],
                   cfg: Config) -> list[tuple[Point, Point]]:
    """Линии переплёта варианта: схема из настроек, а без схемы — сетка cols × rows."""
    if v is None:
        return []
    if v.muntin is None:
        return _grid_lines(v, box)
    look = cfg.derive.muntin[v.muntin.value]
    match v.muntin:
        case WindowGrid.NONE:
            return []
        case WindowGrid.CASEMENT:
            x0, y0, _, h = box
            return [((x, y0), (x, y0 + h)) for x in _even(x0, box[2], v.cols)]
        case WindowGrid.COLONIAL:
            return _grid_lines(v, box)
        case WindowGrid.CRAFTSMAN:
            return _craftsman_lines(v, box, look.upper)
        case WindowGrid.PRAIRIE:
            return _prairie_lines(box, look.border)
        case WindowGrid.ARCH_FAN:
            return _fan_lines(v, box, look.rays, v.kind is VariantKind.ARCH)
        case WindowGrid.TRANSOM:
            return _transom_lines(v, box, look.transom_at)
    return []


def _even(start: float, size: float, count: int) -> list[float]:
    """Доли count по size от start: места деления без краёв."""
    return [start + size * i / count for i in range(1, count)]


def _grid_lines(v: OpeningVariant, box: tuple[float, ...]) -> list[tuple[Point, Point]]:
    """Прежняя сетка cols × rows — вертикали и горизонтали через равные доли."""
    x0, y0, w, h = box
    lines = [((x, y0), (x, y0 + h)) for x in _even(x0, w, v.cols)]
    lines += [((x0, y), (x0 + w, y)) for y in _even(y0, h, v.rows)]
    return lines


def _craftsman_lines(v: OpeningVariant, box: tuple[float, ...],
                     upper: float) -> list[tuple[Point, Point]]:
    """Craftsman 3-over-1: горизонталь на границе верхней части, вертикали только над ней."""
    x0, y0, w, h = box
    split = y0 + h * upper
    lines = [((x0, split), (x0 + w, split)), ((x0, split - h * 0.04), (x0 + w, split - h * 0.04))]
    lines += [((x, split), (x, y0 + h)) for x in _even(x0, w, v.cols)]
    return lines


def _prairie_lines(box: tuple[float, ...], border: float) -> list[tuple[Point, Point]]:
    """Prairie: рамка по периметру и квадраты по углам, центр окна остаётся свободным."""
    x0, y0, w, h = box
    xl, xr = x0 + w * border, x0 + w * (1 - border)
    yb, yt = y0 + h * border, y0 + h * (1 - border)
    return [
        ((x0, yb), (xl, yb)), ((xr, yb), (x0 + w, yb)),
        ((x0, yt), (xl, yt)), ((xr, yt), (x0 + w, yt)),
        ((xl, y0), (xl, yb)), ((xr, y0), (xr, yb)),
        ((xl, yt), (xl, y0 + h)), ((xr, yt), (xr, y0 + h)),
    ]


def _fan_lines(v: OpeningVariant, box: tuple[float, ...], rays: int,
               arch: bool) -> list[tuple[Point, Point]]:
    """Arch fan: горизонталь основания, веер лучей к верхнему контуру и створки ниже основания;
    у прямоугольного — к верхней линии, у арочного — к дуге радиусом min(h, w / 2)."""
    x0, y0, w, h = box
    r = min(h, w / 2)
    base = y0 + h - r
    hub = (x0 + w / 2, base)
    targets = ([(x0 + w / 2 + w / 2 * math.cos(a), base + r * math.sin(a))
                for a in (math.pi * k / (rays + 1) for k in range(1, rays + 1))]
               if arch else
               [(x0 + w * k / (rays + 1), y0 + h) for k in range(1, rays + 1)])
    lower = [((x, y0), (x, base)) for x in _even(x0, w, v.cols)]
    return [((x0, base), (x0 + w, base)), *lower, *((hub, target) for target in targets)]


def _transom_lines(v: OpeningVariant, box: tuple[float, ...],
                   at: float) -> list[tuple[Point, Point]]:
    """Transom: фрамуга во всю ширину у верха, вертикали створок только ниже неё."""
    x0, y0, w, h = box
    y = y0 + h * at
    return [((x0, y), (x0 + w, y)), *(((x, y0), (x, y)) for x in _even(x0, w, v.cols))]


def _axis_labels(sheet: FacadeSheet, letters: str) -> dict[int, tuple[str, str]]:
    """Оси на краях каждого фасада, как в эскизном проекте: 1, 2… по x, буквы по y.

    Сторона i идёт от угла i к углу i+1 по часовой; снаружи её левый край — угол i+1.
    """
    sides = [f.side for f in sheet.facades]
    corners = plan_corners(sides)

    def key(v: float) -> int:  # координаты в пределах EPS — одна ось
        return round(v / EPS)

    xs = sorted({key(x) for x, _ in corners})
    ys = sorted({key(y) for _, y in corners})

    def label(corner, side) -> str:
        if side.runs_along_x:
            return str(xs.index(key(corner[0])) + 1)
        return letters[ys.index(key(corner[1]))]

    return {
        s.index: (label(corners[(k + 1) % len(corners)], s), label(corners[k], s))
        for k, s in enumerate(sides)
    }


def levels(spec: HouseSpec, cfg: Levels, ridge: float | None = None) -> list[float]:
    """Земля, цоколь, этажи, карниз и конёк — одни на все фасады дома. Конёк выше карниза меньше
    чем на `merge_below_m` не ставится: слился бы с карнизом."""
    values = [0.0, *spec.floor_levels(), spec.eaves_m]
    if ridge is not None and ridge > spec.eaves_m + cfg.merge_below_m:
        values.append(ridge)
    uniq: list[float] = []
    for v in sorted(values):
        if not uniq or v - uniq[-1] > cfg.merge_below_m:
            uniq.append(v)
    return uniq


def _annotations(root: ElementTree.Element, origin, length: float, marks: Marks,
                 right: float = 0.0) -> None:
    """Линия земли, отметки уровней справа (за выносом свесов), оси по краям, габаритная
    размерная цепочка и подпись снизу."""
    ox, oy = origin
    cfg = marks.sheet
    g = ElementTree.SubElement(root, "g", {"class": "annotations",
                                  "transform": f"translate({num(ox)},{num(oy)})"})
    ext = cfg.ground.extend_m
    add_line(g, "ground", (-ext, 0.0), (length + ext, 0.0))
    for v in marks.levels:
        level_mark(g, length + right + cfg.levels.offset_m, v, cfg.levels)
    for x, name in ((0.0, marks.axes[0]), (length, marks.axes[1])):
        _axis_bubble(g, x, name, cfg.axes)
    _dimension(g, length, cfg)
    title = f"Фасад в осях {marks.axes[0]}–{marks.axes[1]}"
    add_text(g, "title", (length / 2, cfg.title.y_m), title)


def _dimension(g: ElementTree.Element, length: float, cfg: Sheet) -> None:
    """Габаритная размерная цепочка между крайними осями снизу: линия, засечки под 45° и размер
    в миллиметрах с пробелом разрядов (11 200), как на чертежах ГОСТ 21.501 (gf#518)."""
    y = cfg.axes.bubble_y_m + cfg.axes.bubble_radius_m + 0.15
    add_line(g, "dim-line", (0.0, y), (length, y))
    tick = 0.1
    for x in (0.0, length):
        add_line(g, "dim-line", (x - tick, y + tick), (x + tick, y - tick))
    value = f"{round(length * 1000):,}".replace(",", " ")
    add_text(g, "dim-text", (length / 2, y - 0.08), value)  # над линией — не на подписи фасада


def level_mark(g: ElementTree.Element, x: float, level: float, cfg: Levels) -> None:
    """Отметка уровня: треугольник на полке и значение над ней, «+3,300»."""
    y = -level
    add_line(g, "level-shelf", (x - cfg.shelf_left_m, y), (x + cfg.shelf_right_m, y))
    half, height = cfg.marker_half_width_m, cfg.marker_height_m
    marker = [(x, y), (x - half, y - height), (x + half, y - height)]
    ElementTree.SubElement(g, "polygon", {"class": "level-marker", "points": points(marker)})
    ground = level == 0.0
    # Земля подписана под полкой: цоколь бывает ниже высоты шрифта, подписи слиплись бы.
    ty = y + cfg.text_below_m if ground else y - cfg.text_above_m
    label = f"{'±' if ground else '+'}{level:.3f}".replace(".", ",")
    add_text(g, "level-text", (x + cfg.text_dx_m, ty), label)


def _axis_bubble(g: ElementTree.Element, x: float, name: str, cfg: Axes) -> None:
    add_line(g, "axis-line", (x, cfg.line_from_m), (x, cfg.line_to_m))
    ElementTree.SubElement(g, "circle", {"class": "axis-bubble", "cx": num(x),
                                "cy": num(cfg.bubble_y_m), "r": num(cfg.bubble_radius_m)})
    add_text(g, "axis-text", (x, cfg.bubble_y_m + cfg.text_dy_m), name)
