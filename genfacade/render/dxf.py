"""Лист фасадов → DXF для CAD (`facade: CAD через экспорт`, ТЗ 7.7, gf#402).

Готовая библиотека — `ezdxf` (docs/decisions.md, 10.12.2026): своего конвертера нет. Читаем
тот же `06_sheet.svg`, что отдаёт шаг 6, — примитивы SVG через преобразования групп, в метрах
натуры, в DXF R2010 (`AC1024`: true color и UTF-8). Слой — по классу элемента: `WALLS`,
`WINDOWS`, `DOORS`, `FINISH`, `ANNOTATIONS`; цвет — заливка или обводка из SVG, рисунок
материала (`url(#…)`) — цветом материала из `<defs><pattern>`.
"""

import io
import math
import re
from typing import NamedTuple
from xml.etree import ElementTree

import ezdxf

from genfacade.config import Config
from genfacade.render import sheet_format
from genfacade.render.svg import sheet_svg, shutter_contour
from genfacade.schema import ElementClass, FacadeSheet

DXF_FILE = "sheet.dxf"
VERSION = "R2010"  # AC1024: true color (420) и UTF-8 — без кодовой страницы
METRES = 6  # $INSUNITS: метры
WALLS, WINDOWS, DOORS, FINISH, ANNOTATIONS = (
    "WALLS", "WINDOWS", "DOORS", "FINISH", "ANNOTATIONS")
LAYERS = (WALLS, WINDOWS, DOORS, FINISH, ANNOTATIONS)
# Класс элемента → слой. Прочие элементы (наличники, цоколь, козырьки, ставни) — отделка.
ELEMENT_LAYERS = {ElementClass.WINDOW: WINDOWS, ElementClass.DOOR: DOORS,
                  ElementClass.GARAGE_DOOR: DOORS}
# Части стены и крыши: класс рисунка → WALLS. Рисунок отделки (створки, стекло двери, филёнки,
# наличники без класса) — FINISH; рамка разбора (`trim-frame`) и фон листа не переносятся.
WALL_PARTS = frozenset({"wall", "step-wall", "outline", "above-eaves", "roof", "roof-item",
                        "chimney", "gutter", "pipe", "skylight", "skylight-glass"})
WALL_PREFIXES = ("dormer-", "porch-")
FINISH_PARTS = frozenset({"mullion", "door-glass", "trim-line"})
HIDDEN_PARTS = frozenset({"cast-shadow", "background", "trim-frame"})
SKIPPED_TAGS = frozenset({"style", "defs", "title", "desc", "metadata"})
NO_COLOR = frozenset({"none", "transparent", "inherit"})

Matrix = tuple[float, float, float, float, float, float]  # x' = a·x + c·y + e, y' = b·x + d·y + f
IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
OPERATION = re.compile(r"(\w+)\s*\(([^)]*)\)")
NUMBER = re.compile(r"[\s,]+")
HEX = re.compile(r"#([0-9a-fA-F]{3,8})\s*$")
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
CLASS = re.compile(r"\.([\w-]+)")
ATTRIBUTE = re.compile(r"\[\s*([\w:-]+)\s*(?:=\s*[\"']?([^\"'\]]*)[\"']?)?\s*\]")
TAG = re.compile(r"[A-Za-z][\w-]*")
FONT = re.compile(r"svg\s*\{[^}]*?font-size\s*:\s*([\d.]+)")
TEXT_WIDTH = 0.6  # доля высоты шрифта на знак — оценка для выравнивания по центру


def sheet_dxf(sheet: FacadeSheet, cfg: Config) -> str:
    """Лист фасадов дома (JSON шага 6) → текст DXF в метрах."""
    return svg_to_dxf(sheet_svg(sheet, cfg))


def svg_to_dxf(svg_text: str) -> str:
    """SVG листа (`06_sheet.svg`) → текст DXF R2010: объекты листа слоями по классам."""
    # Разбираем только свой же лист, не чужие файлы — защита defusedxml не нужна.
    root = ElementTree.fromstring(svg_text)  # noqa: S314
    width, height = _viewbox(root)
    doc = ezdxf.new(VERSION)
    doc.header["$INSUNITS"] = METRES
    for name in LAYERS:
        doc.layers.add(name)
    sheet = _looks(root)
    # Ось Y DXF смотрит вверх, лист рисуется вниз: переворачиваем по высоте viewBox.
    flip: Matrix = (1.0, 0.0, 0.0, -1.0, 0.0, height)
    _walk(root, doc.modelspace(), flip, sheet, {}, (), False)
    stream = io.StringIO()
    doc.write(stream)
    return stream.getvalue()


class Looks(NamedTuple):
    """Как читать лист: рисунки материалов, правила CSS и высота шрифта в метрах."""

    patterns: dict[str, str]
    rules: list[tuple[str, dict[str, str]]]
    font_m: float


def _viewbox(root: ElementTree.Element) -> tuple[float, float]:
    """Ширина и высота листа в метрах — из viewBox, иначе из width/height (единицы — метры)."""
    values = NUMBER.split(root.get("viewBox", "").strip())
    if len(values) >= 4:
        return float(values[2]), float(values[3])
    return float(root.get("width", "0")), float(root.get("height", "0"))


def _looks(root: ElementTree.Element) -> Looks:
    """`<defs><pattern>` — цвет рисунка материала; `<style>` — правила CSS и высота шрифта."""
    patterns = {}
    for pattern in root.findall("{*}defs/{*}pattern"):
        rect = pattern.find("{*}rect")
        ident = pattern.get("id")
        fill = rect.get("fill") if rect is not None else None
        if ident and fill:
            patterns[ident] = fill
    style = root.find("{*}style")
    text = (style.text or "") if style is not None else ""
    rules = [(one.strip(), _props(body)) for selector, body in RULE.findall(text)
             for one in selector.split(",")]
    found = FONT.search(text)
    return Looks(patterns, rules, float(found.group(1)) if found else 0.3)


def _props(body: str) -> dict[str, str]:
    """`fill: #fff; stroke: none` → {fill, stroke…}: значения без `px` — числа в метрах."""
    out = {}
    for line in body.split(";"):
        key, sep, value = line.partition(":")
        if sep and key.strip():
            out[key.strip()] = value.strip().removesuffix("px")
    return out


def _node(tag: str, attrs: dict[str, str]) -> tuple[str, dict[str, str]]:
    return tag, attrs


def _walk(node: ElementTree.Element, msp, matrix: Matrix, sheet: Looks,
          inherited: dict[str, str], ancestors: tuple, annotations: bool) -> None:
    """Обойти лист: стиль наследуется от групп, `transform` — в матрицу; не-группа рисуется."""
    tag = node.tag.rsplit("}", 1)[-1]
    if tag in SKIPPED_TAGS:
        return
    own = _style(sheet.rules, _node(tag, node.attrib), ancestors, inherited)
    if tag not in ("g", "svg"):
        _draw(node, tag, msp, matrix, sheet, own, annotations)
        return
    here = _transform(node.get("transform", ""), matrix)
    deep = annotations or "annotations" in node.get("class", "").split()
    nested = (*ancestors, _node(tag, node.attrib))
    for child in node:
        _walk(child, msp, here, sheet, own, nested, deep)


def _style(rules: list[tuple[str, dict[str, str]]], node, ancestors: tuple,
           inherited: dict[str, str]) -> dict[str, str]:
    """Что досталось объекту: унаследованное, поверх — правила CSS, поверх — атрибуты самого."""
    props = dict(inherited)
    for selector, decl in rules:
        if _matches(selector, node, ancestors):
            props.update(decl)
    for key in ("fill", "stroke", "text-anchor"):
        if key in node[1]:
            props[key] = node[1][key]
    return props


def _matches(selector: str, node, ancestors: tuple) -> bool:
    """Простой CSS: потомки через пробел, в звене — тег, `.класс` и `[атрибут="значение"]`."""
    parts = selector.split()
    if not parts or not _compound(parts[-1], node):
        return False
    rest, k = parts[:-1], len(ancestors) - 1
    for one in reversed(rest):
        while k >= 0 and not _compound(one, ancestors[k]):
            k -= 1
        if k < 0:
            return False
        k -= 1
    return True


def _compound(selector: str, node) -> bool:
    tag, attrs = node
    head = TAG.match(selector)
    if head:
        if head.group(0) != tag:
            return False
        selector = selector[head.end():]
    for name in CLASS.findall(selector):
        if name not in attrs.get("class", "").split():
            return False
    for key, value in ATTRIBUTE.findall(selector):
        if key not in attrs or (value and attrs[key] != value):
            return False
    return True


def _transform(text: str, base: Matrix) -> Matrix:
    """`transform` группы поверх матрицы предков: translate, scale, rotate, matrix."""
    matrix = base
    for name, args in OPERATION.findall(text or ""):
        values = [float(v) for v in NUMBER.split(args.strip()) if v]
        if values:
            matrix = _multiply(matrix, _operation(name, values))
    return matrix


def _operation(name: str, values: list[float]) -> Matrix:
    if name == "translate":
        return (1.0, 0.0, 0.0, 1.0, values[0], values[1] if len(values) > 1 else 0.0)
    if name == "scale":
        sx = values[0]
        return (sx, 0.0, 0.0, values[1] if len(values) > 1 else sx, 0.0, 0.0)
    if name == "rotate":
        angle = math.radians(values[0])
        cos, sin = math.cos(angle), math.sin(angle)
        turn: Matrix = (cos, sin, -sin, cos, 0.0, 0.0)
        if len(values) < 3:
            return turn
        cx, cy = values[1], values[2]
        return _multiply(_multiply((1.0, 0.0, 0.0, 1.0, cx, cy), turn),
                         (1.0, 0.0, 0.0, 1.0, -cx, -cy))
    if name == "matrix" and len(values) >= 6:
        a, b, c, d, e, f = values[:6]
        return (a, b, c, d, e, f)
    return IDENTITY


def _multiply(outer: Matrix, inner: Matrix) -> Matrix:
    a, b, c, d, e, f = outer
    a2, b2, c2, d2, e2, f2 = inner
    return (a * a2 + c * b2, b * a2 + d * b2, a * c2 + c * d2, b * c2 + d * d2,
            a * e2 + c * f2 + e, b * e2 + d * f2 + f)


def _apply(matrix: Matrix, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = matrix
    return a * x + c * y + e, b * x + d * y + f


def _draw(node: ElementTree.Element, tag: str, msp, matrix: Matrix, sheet: Looks,
          style: dict[str, str], annotations: bool) -> None:
    """Примитив листа → объект DXF своего слоя; чего в DXF нет — пропуск."""
    layer = _layer(node, annotations)
    if layer is None:
        return
    if tag == "rect":
        _rect(node, msp, matrix, sheet, style, layer)
    elif tag in ("path", "polygon", "polyline"):
        points = (_shutter_path(node.get("d", "")) if tag == "path"
                  else _parse_points(node.get("points", "")))
        if points:
            msp.add_lwpolyline([_apply(matrix, *p) for p in points], close=tag != "polyline",
                               dxfattribs=_dxf(layer, _color(style, sheet)))
    elif tag == "line":
        _line(node, msp, matrix, sheet, style, layer)
    elif tag == "circle":
        _circle(node, msp, matrix, sheet, style, layer)
    elif tag == "text":
        _text(node, msp, matrix, sheet, style, layer)


def _shutter_path(path: str) -> list[tuple[float, float]]:
    """Единственный путь в геометрии листа — арочная створка M L A L Z из svg._arch_contour."""
    match NUMBER.split(path.strip()):
        case ["M", _, bottom, "L", x0, y0, "A", _, _, "0", "0", "0", x1, y1, "L", _, _, "Z"]:
            return shutter_contour((float(x0), float(y0)), (float(x1), float(y1)), float(bottom))
        case _:
            return []


def _layer(node: ElementTree.Element, annotations: bool) -> str | None:
    """Слой объекта: отметки и оси — ANNOTATIONS; проёмы — свои; стена и крыша — WALLS; прочее —
    отделка. Скрытая рамка разбора и фон листа (None) не переносятся."""
    if annotations:
        return ANNOTATIONS
    attrs = node.attrib
    tokens = attrs.get("class", "").split()
    if HIDDEN_PARTS.intersection(tokens):
        return None
    cls = attrs.get(sheet_format.CLS)
    if cls:
        return ELEMENT_LAYERS.get(cls, FINISH)
    if attrs.get(sheet_format.ROLE):  # зона отделки
        return FINISH
    if "window-shape" in tokens:  # видимый контур окна не прямоугольником
        return WINDOWS
    if FINISH_PARTS.intersection(tokens) or not tokens:
        return FINISH
    if WALL_PARTS.intersection(tokens) or any(t.startswith(WALL_PREFIXES) for t in tokens):
        return WALLS
    return FINISH  # рисунок вида без класса (наличник, козырёк) — отделка


def _color(style: dict[str, str], sheet: Looks, first: str = "fill") -> int | None:
    """Цвет объекта числом 0xRRGGBB: заливка (first) или, если её нет, обводка; `url(#…)` — цвет
    материала. Чёрный — 0, поэтому «нет цвета» — только None, а не ложное значение."""
    second = "stroke" if first == "fill" else "fill"
    found = _rgb(style.get(first), sheet)
    return found if found is not None else _rgb(style.get(second), sheet)


def _rgb(value: str | None, sheet: Looks) -> int | None:
    """Значение цвета SVG → 0xRRGGBB; `none` и непонятное — None."""
    if not value or value in NO_COLOR:
        return None
    if value.startswith("url("):
        ident = value[value.index("#") + 1:value.rindex(")")] if "#" in value else ""
        return _rgb(sheet.patterns.get(ident), sheet)
    found = HEX.search(value)
    if found is None:
        return None
    digits = found.group(1)
    if len(digits) in (3, 4):  # #rgb и #rgba
        digits = "".join(c * 2 for c in digits[:3])
    return int(digits[:6], 16)


def _dxf(layer: str, color: int | None) -> dict:
    return {"layer": layer} | ({"true_color": color} if color is not None else {})


def _rect(node: ElementTree.Element, msp, matrix: Matrix, sheet: Looks,
          style: dict[str, str], layer: str) -> None:
    x, y = float(node.get("x") or 0), float(node.get("y") or 0)
    w, h = float(node.get("width") or 0), float(node.get("height") or 0)
    corners = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    msp.add_lwpolyline([_apply(matrix, *p) for p in corners], close=True,
                       dxfattribs=_dxf(layer, _color(style, sheet)))


def _parse_points(text: str) -> list[tuple[float, float]]:
    """`x,y x,y …` (числа — `repr(float)`, минус перед числом) → пары координат."""
    out = []
    for pair in text.split():
        x, _, y = pair.partition(",")
        if y:
            out.append((float(x), float(y)))
    return out


def _line(node: ElementTree.Element, msp, matrix: Matrix, sheet: Looks,
          style: dict[str, str], layer: str) -> None:
    start = _apply(matrix, float(node.get("x1") or 0), float(node.get("y1") or 0))
    end = _apply(matrix, float(node.get("x2") or 0), float(node.get("y2") or 0))
    msp.add_line(start, end, dxfattribs=_dxf(layer, _color(style, sheet, "stroke")))


def _circle(node: ElementTree.Element, msp, matrix: Matrix, sheet: Looks,
            style: dict[str, str], layer: str) -> None:
    center = _apply(matrix, float(node.get("cx") or 0), float(node.get("cy") or 0))
    radius = float(node.get("r") or 0) * math.hypot(matrix[0], matrix[1])
    msp.add_circle(center, radius, dxfattribs=_dxf(layer, _color(style, sheet, "stroke")))


def _text(node: ElementTree.Element, msp, matrix: Matrix, sheet: Looks,
          style: dict[str, str], layer: str) -> None:
    """Подпись листа (отметки, оси, название фасада) — текстом DXF, а не контурами."""
    text = node.text or ""
    if not text.strip():
        return
    x, y = float(node.get("x") or 0), float(node.get("y") or 0)
    start = _apply(matrix, x, y)
    if style.get("text-anchor") == "middle":
        start = (start[0] - TEXT_WIDTH * sheet.font_m * len(text) / 2, start[1])
    height = sheet.font_m * math.hypot(matrix[0], matrix[1])
    entity = msp.add_text(text, dxfattribs=_dxf(layer, _color(style, sheet)) | {"height": height})
    entity.set_placement(start)
