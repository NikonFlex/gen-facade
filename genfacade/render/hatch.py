"""Рисунок вида материала на листе: SVG `<pattern>` в метрах фасада (gf#304,
`facade: Рисунок материала`).

Рисунок — часть оформления листа, JSON он не меняет. Паттерн один на пару вид × цвет: цвет
линий считается из цвета материала (темнее), поэтому два кирпича разного цвета — два паттерна.
`patternUnits="userSpaceOnUse"` — рисунок лежит в системе координат фасада: ряды идут от земли,
шаг — метры натуры, а не доля зоны.
"""

import re
from xml.etree import ElementTree

from genfacade.config import Hatch
from genfacade.render.sheet_format import SVG_NS, num

PRECISION = 6  # знаков в метрах: суммы шагов не оставляют хвостов float в SVG
# Координаты внутри `<pattern>` — в сантиметрах + `patternTransform="scale(0.01)"` (gf#776):
# в метрах ячейка `0.15 × 0.15` меньше 1 px, и CairoSVG / часть рендереров теряют заливку.
PATTERN_SCALE = 100.0
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def darken(color: str, k: float) -> str:
    """Цвет #rrggbb темнее: каждый канал × (1 − k)."""
    if not HEX.fullmatch(color):
        raise ValueError(f"цвет материала {color!r} — не #rrggbb: линии рисунка не посчитать")
    channels = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#" + "".join(f"{round(c * (1 - k)):02x}" for c in channels)


def pattern_id(kind: str, color: str) -> str:
    return f"hatch-{kind}-{color.lstrip('#').lower()}"


def tile_m(hatch: Hatch) -> tuple[float, float]:
    """Ячейка рисунка в метрах (ширина, высота), как она стоит на листе: у повёрнутого рисунка
    оси поменяны. Её же берёт 3D для текстуры-плитки (gf#353)."""
    height = round(sum(c.h_m for c in hatch.courses), PRECISION)
    return (height, hatch.width_m) if hatch.vertical else (hatch.width_m, height)


def pattern(kind: str, hatch: Hatch, color: str, darkening: float) -> ElementTree.Element:
    """`<pattern>`: фон цвета материала, мягкая тоновая вариация (gf#567) и линии швов;
    id — pattern_id(kind, color). Внутри координаты в см (`PATTERN_SCALE`) с обратным
    `patternTransform="scale(0.01)"`, чтобы мелкие ячейки (`0.15 м`) не пропадали в растре."""
    s = PATTERN_SCALE
    w, h = tile_m(hatch)
    node = ElementTree.Element("pattern", {
        "id": pattern_id(kind, color), "patternUnits": "userSpaceOnUse",
        "patternTransform": "scale(0.01)",
        "width": num(w * s), "height": num(h * s)})
    ElementTree.SubElement(node, "rect", {"width": num(w * s), "height": num(h * s),
                                          "fill": color})
    for x, y, rw, rh, fill in _tone_rects(hatch):
        ElementTree.SubElement(node, "rect", {
            "x": num(x * s), "y": num(y * s), "width": num(rw * s), "height": num(rh * s),
            "fill": fill,
        })
    ElementTree.SubElement(node, "path", {
        "d": " ".join(f"M{num(x1 * s)},{num(y1 * s)}L{num(x2 * s)},{num(y2 * s)}"
                      for (x1, y1), (x2, y2) in _segments(hatch)),
        "fill": "none", "stroke": darken(color, darkening), "stroke-width": num(hatch.line_m * s)})
    return node


def _tone_rects(hatch: Hatch) -> list[tuple[float, float, float, float, str]]:
    """Лёгкая детерминированная тоновая вариация плиток/рядов внутри `<pattern>` (gf#567):
    2–3 полупрозрачных прямоугольника убирают «плоскую раскраску», не утяжеляя SVG."""
    out: list[tuple[float, float, float, float, str]] = []
    y = 0.0
    if len(hatch.courses) > 1:
        for i, course in enumerate(hatch.courses):
            stops = [0.0, *sorted(course.joints_m), hatch.width_m]
            for j, (x0, x1) in enumerate(zip(stops[:-1], stops[1:], strict=True)):
                tone = (i * 3 + j) % 3
                if tone == 0:
                    out.append((x0, y, x1 - x0, course.h_m, "rgba(0,0,0,0.05)"))
                elif tone == 1:
                    out.append((x0, y, x1 - x0, course.h_m, "rgba(255,255,255,0.05)"))
            y += course.h_m
    elif hatch.courses:
        h = hatch.courses[0].h_m
        out.append((0.0, 0.0, hatch.width_m, h * 0.35, "rgba(0,0,0,0.04)"))
        out.append((0.0, h * 0.55, hatch.width_m, h * 0.35, "rgba(255,255,255,0.04)"))
    if hatch.vertical:
        out = [(ry, rx, rh, rw, fill) for rx, ry, rw, rh, fill in out]
    return [(round(x, PRECISION), round(y, PRECISION), round(w, PRECISION),
             round(h, PRECISION), fill)
            for x, y, w, h, fill in out if w > 0 and h > 0]


def swatch(kind: str, hatch: Hatch, color: str, darkening: float) -> str:
    """SVG одной ячейки рисунка (gf#353): для 3D, где им выкладывают кровлю и выступы тем же
    шагом, что на листе. Ячейка стоит как на листе — ряды от земли вверх, поэтому слой
    перевёрнут по y, как стена в svg.py."""
    width, height = tile_m(hatch)
    box = f"0 0 {num(width)} {num(height)}"
    root = ElementTree.Element("svg", {"xmlns": SVG_NS, "viewBox": box})
    ElementTree.SubElement(root, "defs").append(pattern(kind, hatch, color, darkening))
    flip = ElementTree.SubElement(root, "g", {
        "transform": f"translate(0,{num(height)}) scale(1,-1)"})
    ElementTree.SubElement(flip, "rect", {"width": num(width), "height": num(height),
                                          "fill": f"url(#{pattern_id(kind, color)})"})
    return ElementTree.tostring(root, encoding="unicode")


def _segments(hatch: Hatch) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """Швы в осях «ряд — поперёк ряда»; у повёрнутого рисунка оси меняются местами."""
    half, out, y = hatch.line_m / 2, [], 0.0
    for course in hatch.courses:
        # Линия лежит целиком внутри ячейки: на её краю половина толщины обрезалась бы
        edge = y + half
        out.append(((0.0, edge), (hatch.width_m, edge)))
        if hatch.groove_m:
            out.append(((0.0, edge + hatch.groove_m), (hatch.width_m, edge + hatch.groove_m)))
        out += [((x, y), (x, y + course.h_m)) for x in course.joints_m]
        y += course.h_m
    if hatch.vertical:
        out = [((y1, x1), (y2, x2)) for (x1, y1), (x2, y2) in out]
    return [((round(a[0], PRECISION), round(a[1], PRECISION)),
             (round(b[0], PRECISION), round(b[1], PRECISION))) for a, b in out]
