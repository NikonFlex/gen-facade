"""Рисунок выводимых элементов на листе (gf#318): ставни, козырёк, сандрик наличника, полотно
двери. Что рисовать, решает форма (`shape`) записи вида в config/derive.toml, размеры рисунка —
config/sheet.toml, [trim] и запись; вид дома выбирает запись, модель шага 4 его не знает.
Прямоугольник элемента (derive.py) — рамка рисунка: рисунок не выходит за неё.
"""

import math
from xml.etree import ElementTree

from genfacade.config import CanopyLook, CasingLook, DoorLeaf, ShutterLook, TrimLook
from genfacade.render.shapes import add_line, box, points
from genfacade.schema import CanopyShape, CasingShape, DoorShape, Element, Point, ShutterShape

DOME_STEPS = 16  # звеньев дуги арки и сегмента: глазу достаточно, в разбор рисунок не входит


def casing_framed(shape: CasingShape) -> bool:
    """Наличник со своим контуром (сандрик): прямоугольник элемента — только рамка для разбора."""
    return shape is not CasingShape.FRAME


def canopy_framed(shape: CanopyShape) -> bool:
    return shape is not CanopyShape.SLAB


def casing(g: ElementTree.Element, e: Element, look: CasingLook) -> ElementTree.Element:
    """Контур наличника с сандриком: рамка по бокам и сверху, над ней — треугольник или дуга."""
    top = e.y_m + e.h_m - look.rise_m
    x0, x1 = e.x_m, e.x_m + e.w_m
    if look.shape is CasingShape.PEDIMENT:
        roof = [((x0 + x1) / 2, top + look.rise_m)]
    else:
        roof = list(reversed(_dome(x0, x1, top, look.rise_m)))
    shape = [(x0, e.y_m), (x1, e.y_m), (x1, top), *roof, (x0, top)]
    return ElementTree.SubElement(g, "polygon", {"points": points(shape)})


def casing_round(g: ElementTree.Element, shape: list[Point]) -> ElementTree.Element:
    """Наличник окна не прямоугольником (gf#319): контур по контуру окна (`window_shape.casing`);
    прямоугольник элемента остаётся рамкой для разбора."""
    return ElementTree.SubElement(g, "polygon", {"points": points(shape)})


def _dome(x0: float, x1: float, y: float, rise: float) -> list[Point]:
    """Дуга над основанием x0…x1 на высоте y: полуэллипс высотой rise, слева направо."""
    mid, half = (x0 + x1) / 2, (x1 - x0) / 2
    angles = [math.pi * (1 - k / DOME_STEPS) for k in range(1, DOME_STEPS)]
    return [(mid + half * math.cos(a), y + rise * math.sin(a)) for a in angles]


def shutter(g: ElementTree.Element, e: Element, look: ShutterLook | None, p: TrimLook) -> None:
    """Рисунок створки: планки жалюзи, доски, две филёнки или доски на планках с диагональю; вида
    у дома нет (look — None) — ставня остаётся прямоугольником."""
    if look is None:
        return
    x0, y0, w, h = e.x_m, e.y_m, e.w_m, e.h_m
    if look.shape is ShutterShape.LOUVER:
        for k in range(1, int(h / p.louver_step_m)):
            y = y0 + k * p.louver_step_m
            add_line(g, "trim-line", (x0, y), (x0 + w, y))
    elif look.shape in (ShutterShape.BOARD, ShutterShape.BATTEN_Z):
        for k in range(1, int(w / p.board_step_m)):
            x = x0 + k * p.board_step_m
            add_line(g, "trim-line", (x, y0), (x, y0 + h))
    if look.shape is ShutterShape.PANEL:
        _panels(g, (x0, y0, w, h), 1, 2, p.panel_inset)
    elif look.shape is ShutterShape.BATTEN_Z:
        low, high = y0 + h * p.batten_at, y0 + h * (1 - p.batten_at)
        for y in (low, high):
            add_line(g, "trim-line", (x0, y), (x0 + w, y))
        add_line(g, "trim-line", (x0, low), (x0 + w, high))


def _panels(g: ElementTree.Element, rect: tuple[float, ...], cols: int, rows: int,
            inset: float) -> None:
    """Сетка филёнок cols × rows в рамке; отступ inset — доля ширины рамки, со всех сторон один."""
    x0, y0, w, h = rect
    gap = w * inset
    pw, ph = (w - (cols + 1) * gap) / cols, (h - (rows + 1) * gap) / rows
    for i in range(cols):
        for j in range(rows):
            box(g, "trim-line", (x0 + gap + i * (pw + gap), y0 + gap + j * (ph + gap), pw, ph)
                ).set("fill", "none")


def canopy(g: ElementTree.Element, e: Element, look: CanopyLook, p: TrimLook,
           foot: float) -> ElementTree.Element:
    """Козырёк: двускатный — треугольник, арочный — свод, на кронштейнах — плита и два кронштейна,
    на столбах — плита и два столба вниз до foot, низа двери."""
    x0, y0, w, h = e.x_m, e.y_m, e.w_m, e.h_m
    if look.shape is CanopyShape.GABLE:
        shape = [(x0, y0), (x0 + w, y0), (x0 + w / 2, y0 + h)]
    elif look.shape is CanopyShape.ARCHED:
        shape = [(x0, y0), (x0 + w, y0), *reversed(_dome(x0, x0 + w, y0, h))]
    else:
        return _slab_on_supports(g, e, look, p, foot)
    return ElementTree.SubElement(g, "polygon", {"points": points(shape)})


def _slab_on_supports(g: ElementTree.Element, e: Element, look: CanopyLook, p: TrimLook,
                      foot: float) -> ElementTree.Element:
    """Плита сверху и две опоры: кронштейны-треугольники под плитой или столбы до foot."""
    x0, y0, w, h = e.x_m, e.y_m, e.w_m, e.h_m
    slab = min(p.slab_m, h)
    top = ElementTree.SubElement(g, "g")
    box(top, "", (x0, y0 + h - slab, w, slab))
    if look.shape is CanopyShape.POSTS:
        for x in (x0, x0 + w - p.post_w_m):
            box(top, "", (x, foot, p.post_w_m, y0 + h - slab - foot))
        return top
    for at, side in ((x0 + w * p.bracket_at, 1), (x0 + w * (1 - p.bracket_at), -1)):
        shape = [(at, y0 + h - slab), (at, y0), (at + side * p.bracket_w_m, y0 + h - slab)]
        ElementTree.SubElement(top, "polygon", {"points": points(shape)})
    return top


def leaf_box(e: Element, leaf: DoorLeaf) -> tuple[float, float, float, float]:
    """Полотно двери: проём, а при боковых стёклах — без полос по краям."""
    side = e.w_m * leaf.side_share
    return (e.x_m + side, e.y_m, e.w_m - 2 * side, e.h_m)


def door(g: ElementTree.Element, e: Element, leaf: DoorLeaf, glass: str) -> None:
    """Рисунок полотна под стеклом: филёнки, шов двупольной двери, боковые стёкла, а у
    архитектурных видов (gf#511) — оправа и декор линиями `trim-line`."""
    x, y, w, h = leaf_box(e, leaf)
    if leaf.shape is DoorShape.PANELS:
        _panels(g, (x, y, w, h), leaf.cols, leaf.rows, leaf.inset)
    elif leaf.shape is DoorShape.DOUBLE:
        _panels(g, (x, y, w, h), 2, leaf.rows, leaf.inset)
        add_line(g, "trim-line", (x + w / 2, y), (x + w / 2, y + h))
    elif leaf.shape is DoorShape.SIDELIGHTS:
        side = e.w_m * leaf.side_share
        for sx in (e.x_m, e.x_m + e.w_m - side):
            box(g, "door-glass", (sx, y, side, h)).set("fill", glass)
    elif leaf.shape is DoorShape.CRAFTSMAN_GLASS:
        _craftsman_door(g, (x, y, w, h))
    elif leaf.shape is DoorShape.MODERN_STRIP:
        _strip_door(g, (x, y, w, h))
    elif leaf.shape is DoorShape.SCANDI_TOP_GLASS:
        _top_frame_door(g, (x, y, w, h))
    elif leaf.shape is DoorShape.ARCHED_PLANK:
        _arched_door(g, (x, y, w, h))
    elif leaf.shape is DoorShape.COLONIAL_TRANSOM:
        _colonial_door(g, (x, y, w, h), leaf)


def _across(g: ElementTree.Element, rect: tuple[float, ...], share: float) -> None:
    """Горизонтальная линия рисунка полотна на доле share его высоты."""
    x, y, w, h = rect
    add_line(g, "trim-line", (x, y + h * share), (x + w, y + h * share))


def _uprights(g: ElementTree.Element, rect: tuple[float, ...], shares: tuple[float, ...],
              start: float, end: float) -> None:
    """Вертикальные линии рисунка полотна на долях shares, от start до end его высоты."""
    x, y, w, h = rect
    for share in shares:
        add_line(g, "trim-line", (x + w * share, y + h * start), (x + w * share, y + h * end))


def _craftsman_door(g: ElementTree.Element, rect: tuple[float, ...]) -> None:
    """Craftsman 3-over-1: рама верхней части, полочка и вертикальные филёнки снизу."""
    _across(g, rect, 2 / 3)
    _across(g, rect, 0.62)
    _uprights(g, rect, (1 / 3, 2 / 3), 0.0, 2 / 3)


def _strip_door(g: ElementTree.Element, rect: tuple[float, ...]) -> None:
    """Modern: узкая вертикальная секция во всё полотно и верхняя планка."""
    _uprights(g, rect, (0.38, 0.62), 0.0, 1.0)
    _across(g, rect, 0.08)


def _top_frame_door(g: ElementTree.Element, rect: tuple[float, ...]) -> None:
    """Scandi: верхняя прямоугольная оправа, низ — гладкое полотно."""
    x, y, w, h = rect
    _across(g, rect, 0.58)
    _uprights(g, rect, (0.12, 0.88), 0.58, 0.94)
    add_line(g, "trim-line", (x + w * 0.12, y + h * 0.94), (x + w * 0.88, y + h * 0.94))


def _arched_door(g: ElementTree.Element, rect: tuple[float, ...]) -> None:
    """Arched plank: арочный верх, вертикальные доски и малая верхняя оправа."""
    x, y, w, h = rect
    _uprights(g, rect, (1 / 3, 2 / 3), 0.0, 0.8)
    _across(g, rect, 0.8)
    base, rise = y + h * 0.8, min(w / 2, h * 0.15)
    arc = [(x, base), *_dome(x, x + w, base, rise), (x + w, base)]
    ElementTree.SubElement(g, "polyline", {"class": "trim-line", "points": points(arc),
                                           "fill": "none"})


def _colonial_door(g: ElementTree.Element, rect: tuple[float, ...], leaf: DoorLeaf) -> None:
    """Colonial: боковые оправы, верхняя рама фрамуги и филёнки в нижней части."""
    x, y, w, h = rect
    top = y + h * 0.78
    _uprights(g, rect, (0.06, 0.94), 0.0, 0.78)
    add_line(g, "trim-line", (x, top), (x + w, top))
    _panels(g, (x + w * 0.06, y, w * 0.88, top - y), 2, 2, max(leaf.inset, 0.08))
