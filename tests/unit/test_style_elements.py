"""Ставни по форме окна, схемы переплётов и архитектурные виды двери (gf#511).

Лист рисуется тем же путём, что у хозяина: `facade_svg`/`sheet_svg` по настоящему дому из
фикстур, без подмены рисунка. Проверяется наблюдаемое: `<path>` арки у створок, отсутствие
ставен на скате, линии `mullion` каждой схемы и `door-glass` у глухой, остеклённой двери и
двери с фрамугой.
"""

import re
from xml.etree import ElementTree

from simple_house import with_side

from genfacade import derive
from genfacade.render import sheet_format
from genfacade.render.parse import parse_sheet_svg
from genfacade.render.svg import facade_svg, pen_for, sheet_svg
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    HouseTrim,
    OpeningVariant,
    Trim,
    VariantKind,
)

SCHEMES = ("none", "casement", "colonial", "craftsman", "prairie", "arch_fan", "transom")
DOOR_STYLES = ("craftsman_glass", "modern_strip", "scandi_top_glass", "arched_plank",
               "colonial_transom")
WINDOW_BOX = (1.2, 1.0, 1.2, 1.5)  # x, y, w, h — окно 1,2 × 1,5 м в стене 5 м
TOL = 0.02  # рисунок листа округляется, но геометрия схемы видна


def _facade_nodes(svg: str, tag: str | None = None) -> list[ElementTree.Element]:
    """Узлы группы фасада: рисунки материалов в `<defs>` в проверку не идут."""
    root = ElementTree.fromstring(svg)
    group = next(n for n in root.iter()
                 if n.tag.rsplit("}", 1)[-1] == "g" and n.get("class") == "facade")
    nodes = [n for n in group.iter() if n is not group]
    if tag is not None:
        nodes = [n for n in nodes if n.tag.rsplit("}", 1)[-1] == tag]
    return nodes


def _vertical(line: tuple[float, float, float, float]) -> bool:
    x1, y1, x2, y2 = line
    return abs(x1 - x2) <= EPS and abs(y1 - y2) > EPS


def _horizontal(line: tuple[float, float, float, float]) -> bool:
    x1, y1, x2, y2 = line
    return abs(y1 - y2) <= EPS and abs(x1 - x2) > EPS


def _diagonal(line: tuple[float, float, float, float]) -> bool:
    x1, y1, x2, y2 = line
    return abs(x1 - x2) > EPS and abs(y1 - y2) > EPS


def _style_window(variant: OpeningVariant) -> Element:
    x, y, w, h = WINDOW_BOX
    return Element(id="w_style", cls=ElementClass.WINDOW, x_m=x, y_m=y, w_m=w, h_m=h,
                   floor=1, variant=variant)


def _window_svg(cfg, sheet, variant: OpeningVariant):
    window = _style_window(variant)
    sheet = with_side(sheet, 1, elements=[window])
    return window, facade_svg(sheet.facades[1], pen_for(sheet, cfg))


def _muntin(cfg, sheet, muntin, kind: VariantKind = VariantKind.REGULAR,
            cols: int = 2, rows: int = 2):
    variant = OpeningVariant(kind=kind, cols=cols, rows=rows, muntin=muntin)
    window, svg = _window_svg(cfg, sheet, variant)
    lines = [(float(n.get("x1")), float(n.get("y1")), float(n.get("x2")), float(n.get("y2")))
             for n in _facade_nodes(svg, "line") if n.get("class") == "mullion"]
    return window, lines


def _start_x(path_d: str) -> float:
    """x начальной точки пути; первая команда moveto в SVG — абсолютная и при строчной букве."""
    found = re.search(r"[Mm]\s*([-\d.eE+]+)[\s,]+([-\d.eE+]+)", path_d)
    assert found is not None, path_d
    return float(found.group(1))


def _inside_rect(node, rect) -> bool:
    x, y, w, h = (float(rect.get(key)) for key in ("x", "y", "width", "height"))
    x1, y1 = float(node.get("x1")), float(node.get("y1"))
    x2, y2 = float(node.get("x2")), float(node.get("y2"))
    return (min(x1, x2) >= x - EPS and max(x1, x2) <= x + w + EPS
            and min(y1, y2) >= y - EPS and max(y1, y2) <= y + h + EPS)


def _covers_center(line, box) -> bool:
    x0, y0, x1, y1 = box
    lx0, lx1 = sorted((line[0], line[2]))
    ly0, ly1 = sorted((line[1], line[3]))
    across = min(lx1, x1) - max(lx0, x0) > EPS
    along = min(ly1, y1) - max(ly0, y0) > EPS
    return across and along


def _check_arch_shutters(cfg, house) -> None:
    """Арка окна продолжается в створки: `<path>` с дугой, левая и правая створки по сторонам."""
    window = _style_window(OpeningVariant(kind=VariantKind.ARCH, cols=2, rows=2))
    spec = house.spec.model_copy(update={"trim": HouseTrim(shutters="louvered")})
    wall = derive.Wall(spec, 5.0, cfg.derive)
    placed = derive.place([window], {window.id: {Trim.SHUTTERS}}, wall)
    sheet = with_side(house.model_copy(update={"spec": spec}), 1, elements=placed)
    svg = facade_svg(sheet.facades[1], pen_for(sheet, cfg))
    arcs = [n for n in _facade_nodes(svg, "path") if re.search(r"[Aa]", n.get("d", ""))]
    assert arcs, "arch shutter must render SVG <path> with arc command"
    assert len(arcs) == 2
    blinds = [n for n in _facade_nodes(svg, "rect") if n.get("data-cls") == "blind"]
    assert len(blinds) == 2 and all(n.get("class") == "trim-frame" for n in blinds)
    assert all(n.get("d") and n.get("fill") not in (None, "none") for n in arcs)
    starts = sorted(_start_x(n.get("d", "")) for n in arcs)
    assert starts[0] <= window.x_m + EPS
    assert starts[1] >= window.x_m + window.w_m - EPS
    lines = [n for n in _facade_nodes(svg, "line") if n.get("class") == "trim-line"]
    widths = [abs(float(n.get("x2")) - float(n.get("x1"))) for n in lines
              if any(_inside_rect(n, blind) for blind in blinds)]
    blind_w = float(blinds[0].get("width"))
    clipped = any(n.get("clip-path") for n in _facade_nodes(svg)) or any(
        abs(w - blind_w) > TOL for w in widths)
    assert clipped, "arch shutter decor must be clipped by the arch contour"


def _check_slope_shutters(cfg, house) -> None:
    """Скат ставен не получает и не резервирует место у соседнего окна."""
    spec = house.spec.model_copy(update={"trim": HouseTrim(shutters="louvered")})
    slope = Element(id="slope", cls=ElementClass.WINDOW, x_m=1.0, y_m=1.0, w_m=1.2, h_m=1.5,
                    floor=1, variant=OpeningVariant(kind=VariantKind.SLOPE))
    regular = Element(id="regular", cls=ElementClass.WINDOW, x_m=2.9, y_m=1.0, w_m=1.2,
                      h_m=1.5, floor=1)
    marks = {slope.id: {Trim.SHUTTERS}, regular.id: {Trim.SHUTTERS}}
    placed = derive.place([slope, regular], marks, derive.Wall(spec, 8.0, cfg.derive))
    blinds = [e for e in placed if e.cls is ElementClass.BLIND]
    assert not [e for e in blinds if e.parent == slope.id]
    assert len([e for e in blinds if e.parent == regular.id]) == 2


def _check_grids(cfg, sheet, window_grid) -> None:
    assert {g.value for g in window_grid} == set(SCHEMES)
    assert set(SCHEMES) <= set(cfg.derive.muntin)
    _, lines = _muntin(cfg, sheet, window_grid("none"))
    assert not lines
    _, lines = _muntin(cfg, sheet, window_grid("casement"))
    assert lines and all(_vertical(line) for line in lines)
    _, lines = _muntin(cfg, sheet, window_grid("colonial"))
    assert any(_vertical(line) for line in lines)
    assert any(_horizontal(line) for line in lines)


def _check_craftsman_and_prairie(cfg, sheet, window_grid) -> None:
    window, lines = _muntin(cfg, sheet, window_grid("craftsman"))
    verticals = [line for line in lines if _vertical(line)]
    horizontals = [line for line in lines if _horizontal(line)]
    top_third = window.y_m + window.h_m * 2 / 3
    assert verticals and horizontals
    assert all(min(line[1], line[3]) >= top_third - TOL for line in verticals)
    assert any(max(line[1], line[3]) >= top_third - TOL for line in horizontals)
    window, lines = _muntin(cfg, sheet, window_grid("prairie"))
    x0, y0, w, h = window.x_m, window.y_m, window.w_m, window.h_m
    center = (x0 + w * 0.4, y0 + h * 0.4, x0 + w * 0.6, y0 + h * 0.6)
    assert lines and not any(_covers_center(line, center) for line in lines)
    assert any(_vertical(line) and line[0] < x0 + w * 0.35 for line in lines)
    assert any(_vertical(line) and line[0] > x0 + w * 0.65 for line in lines)
    assert any(_horizontal(line) and line[1] < y0 + h * 0.35 for line in lines)
    assert any(_horizontal(line) and line[1] > y0 + h * 0.65 for line in lines)


def _check_fan(cfg, sheet, window_grid) -> None:
    for kind in (VariantKind.ARCH, VariantKind.REGULAR):
        window, lines = _muntin(cfg, sheet, window_grid("arch_fan"), kind=kind)
        base_y = window.y_m + window.h_m - min(window.h_m, window.w_m / 2)
        assert any(_horizontal(line) and abs(line[1] - base_y) <= TOL for line in lines)
        diagonals = [line for line in lines if _diagonal(line)]
        assert len(diagonals) >= 2
        assert all(min(line[0], line[2]) >= window.x_m - TOL
                   and max(line[0], line[2]) <= window.x_m + window.w_m + TOL
                   for line in lines)
        assert any(max(line[1], line[3]) > base_y + TOL for line in diagonals)


def _check_transom(cfg, sheet, window_grid) -> None:
    window, lines = _muntin(cfg, sheet, window_grid("transom"), cols=2, rows=2)
    horizontals = [line for line in lines if _horizontal(line)]
    verticals = [line for line in lines if _vertical(line)]
    assert horizontals and verticals
    transom_y = max(max(line[1], line[3]) for line in horizontals)
    assert transom_y >= window.y_m + window.h_m / 2
    assert all(max(line[1], line[3]) <= transom_y + TOL for line in verticals)


def _check_legacy_grid(cfg, sheet, window_grid) -> None:
    window, lines = _muntin(cfg, sheet, None, cols=2, rows=2)
    verticals = [line for line in lines if _vertical(line)]
    horizontals = [line for line in lines if _horizontal(line)]
    assert len(verticals) == 1 and len(horizontals) == 1
    assert abs(verticals[0][0] - (window.x_m + window.w_m / 2)) <= TOL
    assert abs(horizontals[0][1] - (window.y_m + window.h_m / 2)) <= TOL
    legacy = OpeningVariant(kind=VariantKind.REGULAR, cols=2, rows=2)
    assert sheet_format.encode_variant(legacy) == "regular:2:2"
    assert sheet_format.decode_variant("regular:2:2").muntin is None
    kept = OpeningVariant(kind=VariantKind.REGULAR, cols=2, rows=2,
                          muntin=window_grid("colonial"))
    parsed, _ = parse_sheet_svg(sheet_svg(with_side(sheet, 1, elements=[_style_window(kept)]),
                                          cfg))[1]
    assert parsed[0].variant == kept


def _door_svg(cfg, sheet, style: str, variant: OpeningVariant | None):
    door = next(e for e in sheet.facades[0].elements if e.cls is ElementClass.DOOR)
    spec = sheet.spec.model_copy(update={
        "trim": sheet.spec.trim.model_copy(update={"door": style})})
    door = door.model_copy(update={"variant": variant})
    sheet = with_side(sheet, 0, elements=[door]).model_copy(update={"spec": spec})
    return door, facade_svg(sheet.facades[0], pen_for(sheet, cfg))


def _glass_rects(svg: str) -> list[tuple[float, float, float, float]]:
    return [tuple(float(n.get(key)) for key in ("x", "y", "width", "height"))
            for n in _facade_nodes(svg, "rect") if n.get("class") == "door-glass"]


def _drawing_signature(svg: str) -> tuple:
    """Рисунок стены без самой двери: смена вида полотна должна менять именно его."""
    return tuple((node.tag.rsplit("}", 1)[-1],
                  tuple(sorted((key, value) for key, value in node.attrib.items()
                               if key != "data-id")))
                 for node in _facade_nodes(svg) if node.get("data-cls") != "door")


def _check_doors(cfg, sheet, door_shape) -> None:
    solid, glazed = set(), set()
    for style in DOOR_STYLES:
        assert cfg.derive.door[style].shape is door_shape(style)
        _, svg = _door_svg(cfg, sheet, style, None)
        assert not _glass_rects(svg)
        assert any(n.get("class") == "trim-line" for n in _facade_nodes(svg))
        solid.add(_drawing_signature(svg))
        door, svg = _door_svg(cfg, sheet, style,
                              OpeningVariant(kind=VariantKind.GLAZED, cols=1, rows=2))
        glass = _glass_rects(svg)
        assert glass
        assert all(door.x_m - EPS <= x and x + w <= door.x_m + door.w_m + EPS
                   and door.y_m - EPS <= y and y + h <= door.y_m + door.h_m + EPS
                   for x, y, w, h in glass)
        glazed.add(tuple(sorted(glass)))
        door, svg = _door_svg(cfg, sheet, style,
                              OpeningVariant(kind=VariantKind.TRANSOM, cols=1, rows=2))
        glass = _glass_rects(svg)
        assert len(glass) == 1
        assert abs((glass[0][1] + glass[0][3]) - (door.y_m + door.h_m)) <= TOL
    assert len(solid) == len(DOOR_STYLES)
    assert len(glazed) == len(DOOR_STYLES)


def test_style_elements_shutters_muntins_and_doors(cfg, house) -> None:
    """R1–R4: арка ставни, скат без ставен, 7 схем переплёта и 5 видов двери на листе."""
    _check_arch_shutters(cfg, house)
    from genfacade.schema import DoorShape, WindowGrid  # noqa: PLC0415 — новых типов до правки нет

    _check_slope_shutters(cfg, house)
    _check_grids(cfg, house, WindowGrid)
    _check_craftsman_and_prairie(cfg, house, WindowGrid)
    _check_fan(cfg, house, WindowGrid)
    _check_transom(cfg, house, WindowGrid)
    _check_legacy_grid(cfg, house, WindowGrid)
    _check_doors(cfg, house, DoorShape)
