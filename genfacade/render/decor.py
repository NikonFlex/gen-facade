"""Стилевой декор стены (gf#542): геометрия балок фахверка, углового руста и пилястр.

Одна геометрия на лист (`render/svg.py`) и на дом объёмом (`render/house3d.py`): куски —
полигоны в метрах стены (x от левого края, y от земли), проёмы вырезаны из них. Вид декора —
настройка стиля (`config/styles.toml`, `wall_decor`), размеры — `[decor]` там же.
"""

import math
from enum import StrEnum
from typing import NamedTuple

import shapely

from genfacade.config import Config, WallDecor
from genfacade.schema import (
    EPS,
    OPENINGS,
    HouseSpec,
    Polygon,
    SideFacade,
    WallDecorKind,
)


class DecorPart(StrEnum):
    """Кусок декора: стойка, ригель, укосина, камень руста, база, ствол или капитель пилястры."""

    POST = "post"
    RAIL = "rail"
    BRACE = "brace"
    QUOIN = "quoin"
    BASE = "base"
    SHAFT = "shaft"
    CAPITAL = "capital"


class Piece(NamedTuple):
    part: DecorPart
    shape: Polygon


class Decor(NamedTuple):
    kind: WallDecorKind
    out_m: float  # выступ из стены в 3D; 0 — декора нет
    pieces: list[Piece]


class _Wall(NamedTuple):
    """Стена для декора: низ и верх, длина, проёмы и прямоугольник, за который нельзя выходить."""

    bottom: float
    top: float
    length: float
    blockers: shapely.Geometry
    bounds: shapely.Geometry


def wall_decor(facade: SideFacade, spec: HouseSpec, cfg: Config) -> Decor:
    """Декор стены по стилю дома; стиль без декора — пустой список кусков."""
    kind = spec.wall_decor if spec.wall_decor is not None else cfg.styles.decor_for(spec.style)
    if kind is WallDecorKind.NONE:
        return Decor(kind, 0.0, [])
    look = cfg.styles.decor
    pieces = _BUILDERS[kind](facade, spec, look)
    return Decor(kind, look.out_m(kind), pieces)


def _wall(facade: SideFacade, spec: HouseSpec) -> _Wall:
    """Низ — цоколь, верх — верх силуэта (со щипцом, если он слит); проёмы — прямоугольниками."""
    top = max((y for _, y in facade.silhouette or []), default=spec.eaves_m)
    bottom, length = spec.plinth_m, facade.side.length_m
    boxes = [shapely.box(e.x_m, e.y_m, e.x_m + e.w_m, e.y_m + e.h_m)
             for e in facade.elements if e.cls in OPENINGS]
    rect = shapely.box(0.0, bottom, length, top)
    bounds = shapely.Polygon(facade.silhouette).intersection(rect) if facade.silhouette else rect
    return _Wall(bottom, top, length,
                 shapely.union_all(boxes) if boxes else shapely.Polygon(),
                 bounds)


def _polygons(shape: shapely.Geometry) -> list[Polygon]:
    return [[(x, y) for x, y in part.exterior.coords[:-1]]
            for part in getattr(shape, "geoms", [shape])
            if part.geom_type == "Polygon" and part.area > EPS]


def _cut(part: DecorPart, shape: shapely.Geometry, wall: _Wall) -> list[Piece]:
    """Куски декора без частей, попавших в проёмы и за край стены."""
    kept = shape.intersection(wall.bounds)
    if not wall.blockers.is_empty:
        kept = kept.difference(wall.blockers)
    return [Piece(part, poly) for poly in _polygons(kept)]


def _strip(a: tuple[float, float], b: tuple[float, float], width: float) -> shapely.Polygon:
    """Полоса шириной `width` вдоль отрезка — балка стойки, ригеля или укосины."""
    return shapely.LineString([a, b]).buffer(width / 2, cap_style="flat", join_style="mitre")


def _unique(values: list[float], tolerance: float = EPS) -> list[float]:
    """Значения по возрастанию без повторов ближе допуска."""
    out: list[float] = []
    for value in sorted(values):
        if not out or value - out[-1] > tolerance:
            out.append(value)
    return out


def _clamp(value: float, low: float, high: float) -> float:
    return min(high, max(low, value))


def _half_timber(facade: SideFacade, spec: HouseSpec, look: WallDecor) -> list[Piece]:
    """Сетка фахверка: стойки, ригели по этажам, подоконникам и перемычкам, укосины в крайних
    пролётах — всё режется по проёмам."""
    wall, beam = _wall(facade, spec), look.beam_w_m
    out: list[Piece] = []
    for x in _post_positions(facade, look):
        out += _cut(DecorPart.POST, _strip((x, wall.bottom), (x, wall.top), beam), wall)
    for y in _rail_levels(facade, spec, look):
        out += _cut(DecorPart.RAIL, _strip((0.0, y), (wall.length, y), beam), wall)
    return out + _braces(wall, facade, spec, look)


def _post_positions(facade: SideFacade, look: WallDecor) -> list[float]:
    """Стойки: у краёв стены и по бокам проёмов (то есть между окнами), без слипшихся."""
    length, beam, clear = facade.side.length_m, look.beam_w_m, look.clear_m
    low, high = beam / 2, length - beam / 2
    xs = [low, high]
    for e in facade.elements:
        if e.cls in OPENINGS:
            xs += [_clamp(e.x_m - clear - beam / 2, low, high),
                   _clamp(e.x_m + e.w_m + clear + beam / 2, low, high)]
    return _unique(xs, tolerance=2 * beam)


def _rail_levels(facade: SideFacade, spec: HouseSpec, look: WallDecor) -> list[float]:
    """Ригели: по низу и верху стены, по этажам и по подоконнику и перемычке каждого проёма."""
    wall, beam = _wall(facade, spec), look.beam_w_m
    low, high = wall.bottom + beam / 2, wall.top - beam / 2
    levels = [low, high] + [_clamp(y, low, high) for y in spec.floor_levels()]
    for e in facade.elements:
        if e.cls in OPENINGS:
            levels += [_clamp(e.y_m, low, high), _clamp(e.y_m + e.h_m, low, high)]
    return _unique(levels)


def _outer_bays(facade: SideFacade, look: WallDecor) -> tuple[float, float]:
    """Крайние пролёты: от угла до ближайшего проёма, а без проёмов — не шире `bay_m`."""
    length, clear = facade.side.length_m, look.clear_m
    xs = [x for e in facade.elements if e.cls in OPENINGS
          for x in (e.x_m, e.x_m + e.w_m)]
    left = min(xs) - clear if xs else min(length / 2, look.bay_m)
    right = max(xs) + clear if xs else max(length / 2, length - look.bay_m)
    return min(left, length / 2), max(right, length / 2)


def _braces(wall: _Wall, facade: SideFacade, spec: HouseSpec, look: WallDecor) -> list[Piece]:
    """Укосины в крайних пролётах: по одной на этаж, слева и справа, без захода в проёмы."""
    beam, length = look.beam_w_m, wall.length
    left_end, right_start = _outer_bays(facade, look)
    levels = _unique([wall.bottom, *spec.floor_levels(), wall.top])
    out: list[Piece] = []
    for y0, y1 in zip(levels, levels[1:], strict=False):
        if y1 - y0 < 2 * beam:
            continue
        if left_end - beam >= 2 * beam:
            out += _cut(DecorPart.BRACE, _strip((beam, y0), (left_end, y1), beam), wall)
        if length - beam - right_start >= 2 * beam:
            out += _cut(DecorPart.BRACE,
                        _strip((length - beam, y0), (right_start, y1), beam), wall)
    return out


def _quoins(facade: SideFacade, spec: HouseSpec, look: WallDecor) -> list[Piece]:
    """Угловой руст: чередующиеся длинный и короткий камень по левому и правому краям стены."""
    wall = _wall(facade, spec)
    count = max(1, math.ceil((wall.top - wall.bottom) / look.quoin_h_m))
    out: list[Piece] = []
    for i in range(count):
        y0 = wall.bottom + i * look.quoin_h_m
        y1 = min(wall.top, y0 + look.quoin_h_m)
        width = look.quoin_long_m if i % 2 == 0 else look.quoin_short_m
        for x0 in (0.0, wall.length - width):
            out += _cut(DecorPart.QUOIN, shapely.box(x0, y0, x0 + width, y1), wall)
    return out


def _edge_top(wall: _Wall, x0: float, x1: float) -> float:
    """Верх стены на вертикальной полосе [x0, x1] (у щипца — карниз, а не конёк)."""
    strip = wall.bounds.intersection(shapely.box(x0, wall.bottom, x1, wall.top))
    return strip.bounds[3] if not strip.is_empty else wall.top


def _pilasters(facade: SideFacade, spec: HouseSpec, look: WallDecor) -> list[Piece]:
    """Пилястры по краям стены: база, ствол и капитель."""
    wall = _wall(facade, spec)
    out: list[Piece] = []
    for x0 in (0.0, wall.length - look.pilaster_w_m):
        x1 = x0 + look.pilaster_w_m
        top = _edge_top(wall, x0, x1)
        height = top - wall.bottom
        base = min(look.pilaster_base_m, height / 2)
        capital = min(look.pilaster_capital_m, height / 2)
        parts = ((DecorPart.BASE, wall.bottom, wall.bottom + base),
                 (DecorPart.SHAFT, wall.bottom + base, top - capital),
                 (DecorPart.CAPITAL, top - capital, top))
        for part, y0, y1 in parts:
            if y1 - y0 > EPS:
                pad = 0.0 if part is DecorPart.SHAFT else look.pilaster_pad_m
                out += _cut(part, shapely.box(x0 - pad, y0, x1 + pad, y1), wall)
    return out


_BUILDERS = {
    WallDecorKind.HALF_TIMBER: _half_timber,
    WallDecorKind.QUOINS: _quoins,
    WallDecorKind.PILASTERS: _pilasters,
}
