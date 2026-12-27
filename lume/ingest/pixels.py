"""Полосы в координатах рисунка, далее наружное кольцо в метрах (Y вверх)."""

import re
from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise
from xml.parsers import expat

import numpy
from shapely import Polygon, box, union_all
from shapely.geometry.polygon import orient

from lume.ingest.models import XY, Aperture, MetricPlan, Partition, PlanOptions, finite, segments


@dataclass(frozen=True)
class Strip:
    # s вдоль полосы, t поперёк.
    vertical: bool
    s: float
    end: float
    t: float
    outer: float

    def polygon(self):
        if self.vertical:
            return box(self.t, self.s, self.outer, self.end)
        return box(self.s, self.t, self.end, self.outer)

    def matches(self, arc: tuple[float, float, float]) -> bool:
        x, y, r = arc
        s, t = (y, x) if self.vertical else (x, y)
        return (
            self.t <= t <= self.outer
            and min(abs(s - self.s), abs(s - self.end)) <= 1
            and abs(self.end - self.s - r) <= 1
        )


class Drawing:
    def __init__(self):
        self.bars: list[Strip] = []
        self.arcs: list[tuple[float, float, float]] = []

    def element(self, name, attrs):
        if name == "rect" and attrs.get("fill") in {None, "black", "#000", "#000000"}:
            x, y, w, h = (finite(attrs[key]) for key in ("x", "y", "width", "height"))
            self.bars.append(
                Strip(True, y, y + h, x, x + w) if h > w else Strip(False, x, x + w, y, y + h)
            )
        if name == "path" and "A" in attrs["d"]:
            x, y, r = map(float, re.findall(r"-?\d+(?:\.\d+)?", attrs["d"])[:3])
            self.arcs.append((x, y, r))


def _runs(mask: numpy.ndarray, vertical: bool) -> list[Strip]:
    transitions = numpy.diff(mask.astype(int), axis=1, prepend=0, append=0)
    rows, starts = numpy.where(transitions == 1)
    ends = numpy.where(transitions == -1)[1]
    spans = defaultdict(list)
    for row, start, end in zip(rows.tolist(), starts.tolist(), ends.tolist(), strict=True):
        spans[start, end].append(row)
    result = []
    for (start, end), indices in spans.items():
        first = indices[0]
        for row, nxt in pairwise(indices + [indices[-1] + 2]):
            if nxt == row + 1:
                continue
            if end - start > row + 1 - first:
                result.append(Strip(vertical, start, end, first, row + 1))
            first = nxt
    return result


def _drawing(raw: bytes, raster: bool, options: PlanOptions) -> Drawing:
    drawing = Drawing()
    if raster:
        mask = options.raster_decoder(raw)
        drawing.bars = _runs(mask, False) + _runs(mask.T, True)
    else:
        parser = expat.ParserCreate()
        parser.StartElementHandler = drawing.element
        parser.Parse(raw, True)
    return drawing


def _corner(bar: Strip, other: Strip, edge: float, raster: bool) -> bool:
    # Торец у угла двора продолжается поперечной стеной внутрь крыла.
    return (
        other.vertical != bar.vertical
        and (
            (other.s <= bar.t and other.end >= bar.outer)
            or (raster and (other.s == bar.outer or other.end == bar.t))
        )
        and edge in (other.t, other.outer)
    )


def _gaps(bars: list[Strip], raster: bool) -> list[Strip]:
    gaps = []
    for left in bars:
        aligned = [
            b
            for b in bars
            if b.vertical == left.vertical
            and b.s > left.s
            and min(b.outer, left.outer) - max(b.t, left.t) >= (left.outer - left.t) / 2
        ]
        if not aligned:
            continue
        right = min(aligned, key=lambda b: b.s)
        if right.s <= left.end or any(
            _corner(left, b, left.end, raster) or _corner(right, b, right.s, raster) for b in bars
        ):
            continue
        gaps.append(Strip(left.vertical, left.end, right.s, left.t, left.outer))
    return gaps


@dataclass(frozen=True)
class Side:
    a: XY
    b: XY

    def projection_band(self, bar: Strip) -> bool:
        vertical = self.a[0] == self.b[0]
        t = self.a[0] if vertical else self.a[1]
        return vertical == bar.vertical and bar.t <= t <= bar.outer

    def projection(self, bar: Strip, depth: float = 0) -> float | None:
        vertical = self.a[0] == self.b[0]
        s, t = self.a[::-1] if vertical else self.a
        end = self.b[1] if vertical else self.b[0]
        if vertical == bar.vertical:
            low, high = bar.s, bar.end
            touches = bar.t <= t <= bar.outer
        else:
            low, high = bar.t, bar.outer
            touches = bar.s - depth < t < bar.end + depth
        if (
            touches
            and (vertical != bar.vertical) == bool(depth)
            and min(s, end) < low < high < max(s, end)
        ):
            return min(abs(s - low), abs(s - high))
        return None


def _ring(bars: list[Strip], gaps: list[Strip]) -> list[Side]:
    shell = union_all([b.polygon() for b in bars + gaps])
    if not isinstance(shell, Polygon) or not shell.interiors:
        raise ValueError("Нет замкнутого контура")
    outline = orient(Polygon(shell.exterior).simplify(0), sign=1)
    return [Side(a, b) for a, b in pairwise(outline.exterior.coords)]


def _partitions(sides: list[Side], drawing: Drawing, scale: float) -> tuple[Partition, ...]:
    zones = []
    for i, side in enumerate(sides):
        depth = max((b.outer - b.t for b in drawing.bars if side.projection_band(b)), default=0)
        for bar in drawing.bars:
            offset = side.projection(bar, depth)
            if offset is not None:
                zones.append(
                    Partition(
                        wall_id=f"w{i}",
                        start_m=offset * scale,
                        end_m=(offset + bar.outer - bar.t) * scale,
                    )
                )
    return tuple(zones)


@dataclass(frozen=True)
class Gap:
    side: Side
    strip: Strip
    offset: float
    door: bool

    @property
    def width(self):
        return self.strip.end - self.strip.s

    def aperture(self, index: int, sides: list[Side], scale: float) -> Aperture:
        return Aperture(
            opening_id=f"p{index}",
            wall_id=f"w{sides.index(self.side)}",
            offset_m=self.offset * scale,
            width_m=self.width * scale,
            sill_m=0 if self.door else 0.9,
            height_m=2.1 if self.door else 1.5,
        )


def _external(
    sides: list[Side], strips: list[Strip], arcs: list[tuple[float, float, float]]
) -> list[Gap]:
    detected = [
        Gap(side, b, offset, any(b.matches(a) for a in arcs))
        for side in sides
        for b in strips
        if (offset := side.projection(b)) is not None
    ]
    if not detected:
        raise ValueError("Нет входа на плане")
    detected.sort(key=lambda g: (not g.door, g.width))
    first = detected[0]
    detected[0] = Gap(first.side, first.strip, first.offset, True)
    return detected


def pixel_plan(raw: bytes, raster: bool, options: PlanOptions) -> MetricPlan:
    drawing = _drawing(raw, raster, options)
    gaps = _gaps(drawing.bars, raster)
    sides = _ring(drawing.bars, gaps)
    external = _external(sides, [b for b in gaps if b.end - b.s >= options.seam_px], drawing.arcs)
    entrance = external[0]
    scale = 0.90 / entrance.width
    idx = sides.index(entrance.side)
    sides = sides[idx:] + sides[:idx]
    xmin = min(side.a[0] for side in sides)
    ymax = max(side.a[1] for side in sides)
    points = [((s.a[0] - xmin) * scale, (ymax - s.a[1]) * scale) for s in sides]
    return MetricPlan(
        walls=segments(points),
        partitions=_partitions(sides, drawing, scale),
        openings=tuple(g.aperture(i, sides, scale) for i, g in enumerate(external)),
        door_opening_ids=frozenset(f"p{i}" for i, g in enumerate(external) if g.door),
    )
