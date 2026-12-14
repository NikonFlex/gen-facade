"""Примитивы SVG листа: линия, прямоугольник, многоугольник — общие для листа (svg.py) и рисунка
выводимых элементов (trim.py). Координаты — метры натуры, как на листе."""

import math
from xml.etree import ElementTree

from genfacade.config import House3d
from genfacade.render.sheet_format import num
from genfacade.schema import CanopyShape, ElementClass, Point, Polygon, SillShape


def points(poly: Polygon) -> str:
    return " ".join(f"{num(x)},{num(y)}" for x, y in poly)


def add_line(g: ElementTree.Element, css_class: str, start: Point, end: Point) -> None:
    (x1, y1), (x2, y2) = start, end
    ElementTree.SubElement(g, "line", {"class": css_class, "x1": num(x1), "y1": num(y1),
                                       "x2": num(x2), "y2": num(y2)})


def box(g: ElementTree.Element, css_class: str, rect: tuple[float, ...]) -> ElementTree.Element:
    x, y, w, h = rect
    return ElementTree.SubElement(g, "rect", {"class": css_class, "x": num(x), "y": num(y),
                                              "width": num(w), "height": num(h)})


ARCH_STEPS = 16  # звеньев полуэллипса для IFC и смотрелки


def profile(r: dict, look: House3d) -> Polygon:
    """Контур без повторения первой точки. Щипец и свод лежат в XY стены, остальные в ZY."""
    if r["cls"] is ElementClass.PORCH:
        return porch(r, look.tread_m)
    if r["shape"] in (CanopyShape.SLAB, SillShape.WEDGE):
        return wedge(r, look.slope_edge)
    if r["shape"] is CanopyShape.GABLE:
        return gable(r)
    if r["shape"] is CanopyShape.ARCHED:
        return arched(r)
    return []


def wedge(r: dict, slope: float) -> Polygon:
    d, low, high = r["depth"], r["y0"], r["y1"]
    return [(0., low), (d, low), (d, low + (high - low) * slope), (0., high)]


def gable(r: dict) -> Polygon:
    left, right = r["x0"], r["x1"]
    return [(left, r["y0"]), (right, r["y0"]), ((left + right) / 2, r["y1"])]


def arched(r: dict) -> Polygon:
    left, right, low = r["x0"], r["x1"], r["y0"]
    mid, half, rise = (left + right) / 2, (right - left) / 2, r["y1"] - low
    angles = (math.pi * i / ARCH_STEPS for i in range(1, ARCH_STEPS))
    return [(left, low), (right, low),
            *((mid + half * math.cos(a), low + rise * math.sin(a)) for a in angles)]


def porch(r: dict, tread: float) -> Polygon:
    n, low = r["steps"], r["y0"]
    rise = (r["y1"] - low) / n
    ring = [(0., low)]
    for i in range(n):
        reach = r["depth"] + (n - 1 - i) * tread
        ring.extend([(reach, low + i * rise), (reach, low + (i + 1) * rise)])
    return [*ring, (0., r["y1"])]
