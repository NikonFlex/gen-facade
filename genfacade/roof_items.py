"""Дымовая труба и водосток (gf#454, `facade: Дымовая труба`, `facade: Водосток`): то, что стоит на
кровле и по её краю. Считает код по параметрам дома (`HouseSpec.chimneys`, `HouseSpec.gutters`) и
скатам (`roof.py`); модель шага 4 их не ставит и не видит. Лист, дом объёмом и IFC берут отсюда.

Труба — квадрат `chimney_m` в плане в месте `ChimneySpot` на кровле главной части: доля длины
конька (`ridge`: отрезок, где скаты сходятся на высшей отметке, начало — конец, ближний к углу 0
контура части) и отступ от него в метрах. Низ — по самой низкой точке кровли под трубой, то есть
внутри кровли; верх — по расстоянию от конька (`_top`, СНиП 41-01-2003 п. 6.6.12). У односкатной
крыши конёк — высокая кромка у стены, труба сдвинута от стены внутрь на полсечения: иначе она
стояла бы наружу. У плоской крыши «конёк» — ось главной части вдоль её длинной стороны (`site`).

Водосток — желоб по краю свеса каждой карнизной стороны части (от угла до угла контура кровли)
на высоте низа кровли у края и водосточные трубы по стене у каждого конца желоба, от желоба до
земли. Дом из частей: по карнизным сторонам каждой части, но желоб не идёт там, где край свеса
под кровлей или у стены другой части, и не дублирует желоб, что уже лёг на ту же линию; у конца,
что упёрся в соседнюю часть, труба стоит у этого конца.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import NamedTuple

import shapely

from genfacade import roof
from genfacade.config import RoofItemsLook
from genfacade.roof import HouseRoof, Roofline
from genfacade.schema import (
    EPS,
    OPENINGS,
    ChimneySpot,
    ElementClass,
    FacadeSheet,
    Point,
    Polygon,
    RoofKind,
)
from genfacade.unfold import plan_corners

Point3 = tuple[float, float, float]
KEEP_MIN_M = 10 * EPS  # желоба короче этого — крошка после вычитания, не желоб
POINT_RIDGE_M = 0.05  # конёк короче этого — вершина шатра: доли конька не определены (gf#471)
SINGLE_PIPE_MAX_M = 12.0  # карниз до этой длины — одна труба с одного конца, длиннее — две (gf#562)
GUTTER_SLOPE = 0.008  # уклон желоба к одиночной трубе (8 мм/м, читается на листе и в 3D)
PIPE_CLEARANCE_M = 0.10  # минимальный зазор от края трубы до проёма/обвязки на стене
_BLOCKING_CLASSES = frozenset(OPENINGS) | {
    ElementClass.MOLDING,
    ElementClass.BLIND,
    ElementClass.CANOPY,
    ElementClass.SILL,
    ElementClass.PORCH,
}
PIPE_SCALE = 0.72  # тонкий диаметр трубы в 2D/3D: 0,09 * 0,72 ≈ 0,065 м (как в house3d.js, gf#567)
PIPE_BASE_M = 0.18  # низ вертикального ствола трубы (ниже — сливной носик)
PIPE_SPOUT_M = 0.08  # низ сливного носика у отмостки
PIPE_SPOUT_OUT_M = 0.16  # вынос сливного носика наружу от цоколя
PIPE_FUNNEL_H_M = 0.08  # высота воронки-приёмника под желобом
PIPE_CLAMP_H_M = 0.03  # высота хомута крепления трубы к стене
PIPE_CLAMP_FRACS = (0.35, 0.72)  # доли высоты ствола, на которых стоят два хомута


class ItemKind(StrEnum):
    """Что нарисовано на виде стены."""

    CHIMNEY = "chimney"
    GUTTER = "gutter"
    PIPE = "pipe"


@dataclass(frozen=True)
class Chimney:
    """Труба: четыре угла в плане, низ и верх."""

    footprint: list[Point]
    z0: float
    z1: float


@dataclass(frozen=True)
class Gutter:
    """Желоб: ось в плане от a к b, верх z (отметка свеса), отметки концов za и zb (с уклоном к
    одиночной трубе), сечение size × size, сторона части и её наружная нормаль."""

    a: Point
    b: Point
    z: float
    size: float
    wall: tuple[Point, Point]
    normal: Point
    za: float | None = None
    zb: float | None = None

    def z_ends(self) -> tuple[float, float]:
        """Высоты верха желоба в точках a и b."""
        return (self.z if self.za is None else self.za,
                self.z if self.zb is None else self.zb)


@dataclass(frozen=True)
class Pipe:
    """Водосточная труба от воронки под желобом до сливного носика."""

    center: Point
    elbow: Point
    z_top: float
    diameter: float
    wall: tuple[Point, Point]
    normal: Point


    def path(self) -> tuple[Point3, Point3, Point3, Point3]:
        """Ось сверху вниз: вход, колено, основание ствола и слив."""
        dist = math.dist(self.elbow, self.center)
        drop = min(dist * 0.9, self.z_top * 0.25)
        knee = max(0.25, self.z_top - drop)
        base = min(PIPE_BASE_M, knee - EPS)
        dx, dy = self.normal
        if dist > EPS:
            dx = (self.elbow[0] - self.center[0]) / dist
            dy = (self.elbow[1] - self.center[1]) / dist
        tip = (self.center[0] + dx * PIPE_SPOUT_OUT_M, self.center[1] + dy * PIPE_SPOUT_OUT_M)
        return ((*self.elbow, self.z_top), (*self.center, knee), (*self.center, base),
                (*tip, PIPE_SPOUT_M))

    def funnel(self) -> tuple[float, float, float, float]:
        """Воронка: отметки низа и верха и соответствующие радиусы."""
        low = self.z_top - PIPE_FUNNEL_H_M * 0.25
        r = self.radius
        return low, low + PIPE_FUNNEL_H_M, r * 1.05, r * 1.55

    @property
    def radius(self) -> float:
        return self.diameter * PIPE_SCALE / 2


@dataclass(frozen=True)
class Items:
    chimneys: list[Chimney]
    gutters: list[Gutter]
    pipes: list[Pipe]


def roof_items(sheet: FacadeSheet, cfg: RoofItemsLook) -> Items:
    """Труба и водосток дома по параметрам; скатов нет — только трубы на плоской крыше."""
    house = roof.roofs(sheet)
    if house is None:
        return Items(_chimneys(_flat_site(sheet), sheet.spec.chimneys, cfg), [], [])
    return of_house(
        house,
        sheet.spec.chimneys,
        sheet.spec.gutters,
        cfg,
        blockers=_wall_blockers(sheet),
    )


def of_house(
    house: HouseRoof,
    chimneys: list[ChimneySpot],
    gutters: bool,
    cfg: RoofItemsLook,
    *,
    blockers: list["_WallBlocker"] | None = None,
) -> Items:
    """Трубы в местах `chimneys` на кровле главной части (пусто — нет) и водосток (gutters)."""
    order = roof.own_parts(house)
    found = _chimneys(_roof_site(house.parts[order[0]]), chimneys, cfg)
    made, pipes = _gutters(house, order, cfg, blockers or []) if gutters else ([], [])
    return Items(found, made, pipes)


# ——— труба ———

def ridge(line: Roofline) -> tuple[Point, Point, float] | None:
    """Конёк части: концы и высота. Начало — конец, ближний к углу 0 контура части. Скатов нет
    (плоская крыша) — None. Вальмовая пирамида — отрезок нулевой длины."""
    if not line.slopes:
        return None
    verts = [v for _, face in roof.faces(line, shapely.Polygon(line.corners)) for v in face]
    top = max(z for _, _, z in verts)
    high = {(round(x, 6), round(y, 6)) for x, y, z in verts if z >= top - EPS}
    a, b = max(((p, q) for p in high for q in high), key=lambda pq: math.dist(*pq))
    return _first_near(a, b, line.corners[0]) + (top,)


def _first_near(a: Point, b: Point, corner: Point) -> tuple[Point, Point]:
    """Концы отрезка так, что первый — ближний к углу."""
    return (b, a) if math.dist(b, corner) < math.dist(a, corner) - EPS else (a, b)


class Site(NamedTuple):
    """Где ставятся трубы: ось a→b на высоте top (по ней и считается `ChimneySpot.along`),
    высота кровли в точке плана, сдвиг центра от кромки (у односкатной — внутрь на полсечения,
    единичный вектор; иначе нули) и длина настоящего конька span: у шатра конька нет (0), а ось —
    отрезок в метр от вершины вдоль длинной стороны."""

    a: Point
    b: Point
    top: float
    height: Callable[[Point], float]
    lean: Point
    span: float


def site(sheet: FacadeSheet) -> Site | None:
    """Место труб главной части дома: у скатной крыши — её конёк, у плоской — ось главной части
    вдоль длинной стороны на высоте кровли; крыши без конька (контур не построить) — None."""
    house = roof.roofs(sheet)
    if house is None:
        return _flat_site(sheet)
    return _roof_site(house.parts[roof.own_parts(house)[0]])


def _roof_site(line: Roofline) -> Site | None:
    found = ridge(line)
    if found is None:
        return None
    lean = (0.0, 0.0)
    if len(line.slopes) == 1:  # односкатная: конёк — кромка у стены, труба — внутрь от неё
        lean = (-line.slopes[0].inward[0], -line.slopes[0].inward[1])
    a, b, top = found
    span = math.dist(a, b)
    if span < POINT_RIDGE_M:  # шатёр: ось — длинная сторона части, длина оси 1 м
        u = _long_side(line.corners)
        b, span = (a[0] + u[0], a[1] + u[1]), 0.0
    return Site(a, b, top, line.height, lean, span)


def _long_side(corners: list[Point]) -> Point:
    """Единичное направление самой длинной стороны контура (первой из равных)."""
    p, q = max(zip(corners, corners[1:] + corners[:1], strict=True), key=lambda e: math.dist(*e))
    length = math.dist(p, q)
    return (q[0] - p[0]) / length, (q[1] - p[1]) / length


def _flat_site(sheet: FacadeSheet) -> Site | None:
    """Плоская крыша: ось контура вдоль его длинной стороны через внутреннюю точку, высота кровли —
    карниз дома."""
    if sheet.spec.roof.kind is not RoofKind.FLAT:
        return None
    corners = plan_corners([f.side for f in sheet.facades])
    poly = shapely.Polygon(corners)
    u = _long_side(corners)
    c, reach = poly.representative_point(), 2 * poly.length
    axis = shapely.LineString([(c.x - u[0] * reach, c.y - u[1] * reach),
                               (c.x + u[0] * reach, c.y + u[1] * reach)])
    cut = next((line for line in _lines(poly.intersection(axis)) if line.covers(c)), None)
    if cut is None:
        return None
    a, b = _first_near(*_ends(cut), corners[0])
    eaves = sheet.spec.eaves_m
    return Site(a, b, eaves, lambda _: eaves, (0.0, 0.0), math.dist(a, b))


def _chimneys(found: Site | None, spots: list[ChimneySpot], cfg: RoofItemsLook) -> list[Chimney]:
    return [] if found is None else [_chimney(found, at, cfg) for at in spots]


def _chimney(found: Site, spot: ChimneySpot, cfg: RoofItemsLook) -> Chimney:
    """Труба в месте `spot`: центр — точка на кровле (вдоль конька и поперёк, `ChimneySpot`);
    низ — самая низкая точка кровли под сечением, верх — `_top`, но не ниже кровли под сечением
    плюс `chimney_over_m`: на пологой кровле линия 10° уходит под неё, а на плоской крыше это и
    есть верх — кровля плюс over при любом отступе."""
    (ax, ay), (bx, by) = found.a, found.b
    length = math.dist(found.a, found.b)
    u = ((bx - ax) / length, (by - ay) / length) if length > EPS else (1.0, 0.0)
    cx = ax + spot.along * (bx - ax) - u[1] * spot.across_m
    cy = ay + spot.along * (by - ay) + u[0] * spot.across_m
    end = (ax + (bx - ax) * found.span / length, ay + (by - ay) * found.span / length)
    d = shapely.Point(cx, cy).distance(shapely.LineString([found.a, end]))
    cx, cy = cx + found.lean[0] * cfg.chimney_m / 2, cy + found.lean[1] * cfg.chimney_m / 2
    h = cfg.chimney_m / 2
    ring = [(cx + sx * h * u[0] - sy * h * u[1], cy + sx * h * u[1] + sy * h * u[0])
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    under = [found.height(p) for p in ring]
    return Chimney(ring, min(under), max(_top(found, d, cfg), max(under) + cfg.chimney_over_m))


def _top(found: Site, d: float, cfg: RoofItemsLook) -> float:
    """Верх трубы по расстоянию d центра от конька (СНиП 41-01-2003 п. 6.6.12): до near — выше
    конька на over; до far — вровень; дальше — на линии вниз от конька под углом slope."""
    if d <= cfg.chimney_near_m + EPS:
        return found.top + cfg.chimney_over_m
    if d <= cfg.chimney_far_m + EPS:
        return found.top
    return found.top - d * math.tan(math.radians(cfg.chimney_slope_deg))


# ——— водосток ———

class _WallBlocker(NamedTuple):
    """Запретные горизонтальные интервалы проёмов и обвязки на стене для расстановки труб."""

    at: Callable[[Point], Point]
    toward: Point
    spans: tuple[tuple[float, float], ...]


def _wall_blockers(sheet: FacadeSheet) -> list[_WallBlocker]:
    corners = plan_corners([f.side for f in sheet.facades])
    if not corners or len(corners) != len(sheet.facades):
        return []
    out: list[_WallBlocker] = []
    for k, facade in enumerate(sheet.facades):
        spans = tuple(
            (e.x_m - PIPE_CLEARANCE_M, e.x_m + e.w_m + PIPE_CLEARANCE_M)
            for e in facade.elements
            if e.cls in _BLOCKING_CLASSES
        )
        if spans:
            at, toward, _ = roof.view_frame(corners, k)
            out.append(_WallBlocker(at, toward, spans))
    return out


def _blocked_on_wall(
    wall: tuple[Point, Point],
    normal: Point,
    blockers: list[_WallBlocker],
) -> list[tuple[float, float]]:
    """Перевести запретные интервалы подходящих фасадов в координату `s` вдоль отрезка `wall`."""
    a, b = wall
    length = math.dist(a, b)
    if length <= EPS or not blockers:
        return []
    out: list[tuple[float, float]] = []
    for blk in blockers:
        if not _on_wall(wall, normal, blk.at, blk.toward):
            continue
        xa, xb = blk.at(a)[0], blk.at(b)[0]
        span = xb - xa
        if abs(span) <= EPS:
            continue
        for x0, x1 in blk.spans:
            s0 = (x0 - xa) / span * length
            s1 = (x1 - xa) / span * length
            out.append((min(s0, s1), max(s0, s1)))
    return out


def _is_clear(s: float, radius: float, blocked: list[tuple[float, float]]) -> bool:
    return all(s + radius <= x0 + EPS or s - radius >= x1 - EPS for x0, x1 in blocked)


def _nearest_clear_s(
    s0: float,
    lo: float,
    hi: float,
    radius: float,
    blocked: list[tuple[float, float]],
) -> float | None:
    """Ближайшая к `s0` точка в `[lo, hi]`, свободная от всех запретных интервалов с запасом `r`."""
    if lo > hi + EPS:
        return None
    clamped = max(lo, min(hi, s0))
    if _is_clear(clamped, radius, blocked):
        return clamped
    candidates: list[float] = [lo, hi]
    for x0, x1 in blocked:
        for edge in (x0 - radius - EPS, x1 + radius + EPS):
            if lo - EPS <= edge <= hi + EPS:
                candidates.append(max(lo, min(hi, edge)))
    valid = [c for c in candidates if _is_clear(c, radius, blocked)]
    return min(valid, key=lambda c: abs(c - s0)) if valid else None


def _gutters(
    house: HouseRoof,
    order: list[int],
    cfg: RoofItemsLook,
    blockers: list[_WallBlocker],
) -> tuple[list[Gutter], list[Pipe]]:
    gutters: list[Gutter] = []
    pipes: list[Pipe] = []
    for number in order:
        line = house.parts[number]
        cut = Cut(_others(house, order, number), gutters, cfg, blockers)
        for k in _eave_sides(line):
            for g, ends in _pieces(line, k, cut):
                gutters.append(g)
                wall_blk = _blocked_on_wall(g.wall, g.normal, blockers)
                for end in ends:
                    pipe = _pipe(g, end, cfg, wall_blk)
                    if pipe is not None:
                        pipes.append(pipe)
    return gutters, pipes


class Cut(NamedTuple):
    """Где желоб части не идёт (`_others`), что уже построено (желоба, у которых нет трубы на
    стыке), настройки и запретные интервалы проёмов стен."""

    others: shapely.Geometry
    done: list[Gutter]
    cfg: RoofItemsLook
    blockers: list[_WallBlocker] = []


def _eave_sides(line: Roofline) -> list[int]:
    """Стороны части со скатом от карниза дома — карнизные (низ ската на стене). Малая вальма
    полувальмовой начинается выше карниза: желоба на её кромке у стены нет."""
    return [k for k, c in enumerate(line.corners)
            if any(math.dist(s.at, c) <= EPS and line.slope_base(s) <= line.eaves + EPS
                   for s in line.slopes)]


def _others(house: HouseRoof, order: list[int], number: int) -> shapely.Geometry:
    """Где желоб части не идёт: стены других частей и кровля главнее неё (под ней край свеса)."""
    mine, out = order.index(number), []
    for rank, j in enumerate(order):
        if j == number:
            continue
        line = house.parts[j]
        out.append(shapely.Polygon(line.corners).buffer(-EPS))
        if rank < mine:
            out.append(line.outline().buffer(-EPS))
    return shapely.union_all(out) if out else shapely.Polygon()


def _frame(line: Roofline, k: int) -> tuple[Point, Point, Point, float]:
    """Сторона k части: начало (угол k), направление к углу k+1, наружная нормаль и длина."""
    a, b = line.corners[k], line.corners[(k + 1) % len(line.corners)]
    length = math.dist(a, b)
    t = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    sign = 1.0 if shapely.is_ccw(shapely.Polygon(line.corners).exterior) else -1.0
    return a, t, (sign * t[1], -sign * t[0]), length


def _edge(line: Roofline, k: int) -> shapely.LineString:
    """Край кровли над стороной k от угла до угла контура кровли (`Roofline.outline`): сторона,
    вынесенная на свес, продолженная на свесы соседних сторон."""
    over, n = line.side_overhangs(), len(line.corners)
    a, t, out, length = _frame(line, k)
    d, before, after = over[k], over[(k - 1) % n], over[(k + 1) % n]
    return shapely.LineString([
        (a[0] + out[0] * d - t[0] * before, a[1] + out[1] * d - t[1] * before),
        (a[0] + t[0] * (length + after) + out[0] * d, a[1] + t[1] * (length + after) + out[1] * d)])


def _lines(geometry: shapely.Geometry) -> list[shapely.LineString]:
    return [g for g in getattr(geometry, "geoms", [geometry])
            if isinstance(g, shapely.LineString) and g.length > KEEP_MIN_M]


def _ends(piece: shapely.LineString) -> tuple[Point, Point]:
    return piece.coords[0], piece.coords[-1]


def _pieces(line: Roofline, k: int, cut: Cut) -> list[tuple[Gutter, list[tuple[Point, bool]]]]:
    """Желоба на стороне k: свободные куски края свеса. Каждый — с концами, где нужна труба:
    (конец, внутри ли стороны). Кусок, что лёг на уже построенный желоб на той же высоте, у
    этого стыка трубы не получает."""
    a, t, out, _ = _frame(line, k)
    d = line.side_overhangs()[k]
    slope = next((s for s in line.slopes if math.dist(s.at, a) <= EPS), None)
    base = line.eaves if slope is None else line.slope_base(slope)
    rise = line.rise if slope is None else line.slope_rise(slope)
    z = base - rise * d  # низ желоба у края свеса
    cfg = cut.cfg
    half = cfg.gutter_m / 2
    wall = (a, line.corners[(k + 1) % len(line.corners)])
    over = shapely.union_all([shapely.LineString([_edge_of(g, half)[0], _edge_of(g, half)[1]])
                              .buffer(EPS) for g in cut.done if abs(g.z - z) <= EPS]
                             or [shapely.Polygon()])
    result = []
    for free in _lines(_edge(line, k).difference(cut.others)):
        for piece in _lines(free.difference(over)):
            p, q = _ends(piece)
            if (q[0] - p[0]) * t[0] + (q[1] - p[1]) * t[1] < 0:
                p, q = q, p
            walled = [e for e in (p, q) if any(math.dist(e, f) <= 10 * EPS for f in _ends(free))]
            za, zb = z, z
            if len(walled) == 2 and min(piece.length, math.dist(*wall)) <= SINGLE_PIPE_MAX_M + EPS:
                wall_blk = _blocked_on_wall(wall, out, cut.blockers)
                pick_right = _prefer_right_end(wall, p, q, cfg, wall_blk)
                walled = [walled[1 if pick_right else 0]]
                if pick_right:
                    zb = z - GUTTER_SLOPE * piece.length
                else:
                    za = z - GUTTER_SLOPE * piece.length
            centre = [(x + out[0] * half, y + out[1] * half) for x, y in (p, q)]
            result.append((Gutter(centre[0], centre[1], z, cfg.gutter_m, wall, out, za, zb),
                           [(e, e is p) for e in walled]))
    return result


def _prefer_right_end(
    wall: tuple[Point, Point],
    p: Point,
    q: Point,
    cfg: RoofItemsLook,
    blocked: list[tuple[float, float]],
) -> bool:
    """True, если левый край занят проёмом, а правый свободен или ближе к простенку."""
    if not blocked:
        return False
    a, b = wall
    length = math.dist(a, b)
    t = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
    r = cfg.pipe_m / 2
    sp = (p[0] - a[0]) * t[0] + (p[1] - a[1]) * t[1]
    sq = (q[0] - a[0]) * t[0] + (q[1] - a[1]) * t[1]
    s_left = max(sp, 0.0) + cfg.pipe_inset_m
    s_right = min(sq, length) - cfg.pipe_inset_m
    if _is_clear(s_left, r, blocked):
        return False
    if _is_clear(s_right, r, blocked):
        return True
    lo, hi = max(sp, 0.0) + r, min(sq, length) - r
    cand_l = _nearest_clear_s(s_left, lo, hi, r, blocked)
    cand_r = _nearest_clear_s(s_right, lo, hi, r, blocked)
    if cand_l is None:
        return cand_r is not None
    if cand_r is None:
        return False
    return abs(cand_r - s_right) < abs(cand_l - s_left)


def _edge_of(g: Gutter, half: float) -> tuple[Point, Point]:
    """Край свеса под осью желоба: ось сдвинута от него наружу на полсечения."""
    return ((g.a[0] - g.normal[0] * half, g.a[1] - g.normal[1] * half),
            (g.b[0] - g.normal[0] * half, g.b[1] - g.normal[1] * half))


def _pipe(
    g: Gutter,
    end: tuple[Point, bool],
    cfg: RoofItemsLook,
    blocked: list[tuple[float, float]] | None = None,
) -> Pipe | None:
    """Труба у конца желоба: не перекрывает проёмы и обвязку (сдвиг в простенок или пропуск)."""
    (x, y), first = end
    a, b = g.wall
    length = math.dist(a, b)
    t, out = ((b[0] - a[0]) / length, (b[1] - a[1]) / length), g.normal
    s_end = (x - a[0]) * t[0] + (y - a[1]) * t[1]
    s0 = max(s_end, 0.0) + cfg.pipe_inset_m if first else min(s_end, length) - cfg.pipe_inset_m
    r = cfg.pipe_m / 2
    sa = (g.a[0] - a[0]) * t[0] + (g.a[1] - a[1]) * t[1]
    sb = (g.b[0] - a[0]) * t[0] + (g.b[1] - a[1]) * t[1]
    lo = max(0.0, min(sa, sb)) + r
    hi = min(length, max(sa, sb)) - r
    s = _nearest_clear_s(s0, lo, hi, r, blocked) if blocked else s0
    if s is None:
        return None
    centre = (a[0] + t[0] * s + out[0] * r, a[1] + t[1] * s + out[1] * r)
    if abs(s - s0) <= EPS:
        elbow = (x + out[0] * cfg.gutter_m / 2, y + out[1] * cfg.gutter_m / 2)
        za, zb = g.z_ends()
        z_end = za if first else zb
    else:
        frac = max(0.0, min(1.0, (s - sa) / (sb - sa))) if abs(sb - sa) > EPS else 0.0
        elbow = (g.a[0] + (g.b[0] - g.a[0]) * frac, g.a[1] + (g.b[1] - g.a[1]) * frac)
        za, zb = g.z_ends()
        z_end = za + (zb - za) * frac
    return Pipe(centre, elbow, z_end - cfg.gutter_m / 2, cfg.pipe_m, g.wall, g.normal)


# ——— на виде стены ———

def view(items: Items, corners: list[Point], k: int,
         sides: list[int] | None = None) -> list[tuple[ItemKind, Polygon]]:
    """Труба, желоба и трубы на виде стены k (x вдоль стены слева направо, y — высота): труба — вся;
    желоба и трубы — те, что на самой стене (у неё общая линия и наружная нормаль), и те, что
    смотрят на зрителя торцом (перпендикулярны стене) в передней половине дома: задние за домом.
    Порядок — как рисовать."""
    at, toward, front = roof.view_frame(corners, k)
    plan = [at(p) for p in corners] if sides else []
    frames = [roof.view_frame(corners, i).at for i in sides] if sides else [at]

    def facing(item: Pipe | Gutter) -> bool:
        return any(_on_wall(item.wall, item.normal, frame, toward) for frame in frames)

    out: list[tuple[ItemKind, Polygon]] = []
    for c in items.chimneys:
        xs = [at(p)[0] for p in c.footprint]
        out.append((ItemKind.CHIMNEY, _rect(min(xs), c.z0, max(xs), c.z1)))
    for g in items.gutters:
        (xa, da), (xb, db) = at(g.a), at(g.b)
        za, zb = g.z_ends()
        if facing(g):
            shape = [(xa, za - g.size), (xb, zb - g.size), (xb, zb), (xa, za)]
            out.extend((ItemKind.GUTTER, p) for p in roof.visible_strips(shape, da, plan))
        elif abs(xa - xb) <= EPS and max(da, db) >= front:  # торцом: стена по длине желоба
            z_front = za if da >= db else zb
            out.append((ItemKind.GUTTER,
                        _rect(xa - g.size / 2, z_front - g.size, xa + g.size / 2, z_front)))
    for p in items.pipes:
        _, d = at(p.center)
        on_wall = facing(p)
        if on_wall or (
                abs(p.normal[0] * toward[0] + p.normal[1] * toward[1]) <= EPS and d >= front):
            out.extend((ItemKind.PIPE, visible) for poly in _pipe_shapes(p, at, on_wall)
                       for visible in roof.visible_strips(poly, d, plan))
    return out


def _on_wall(wall: tuple[Point, Point], normal: Point, at, toward: Point) -> bool:
    """Сторона части — на линии стены вида и смотрит туда же."""
    return (normal[0] * toward[0] + normal[1] * toward[1] > 1 - EPS
            and all(abs(at(p)[1]) <= EPS for p in wall))


def _pipe_shapes(p: Pipe, at: Callable[[Point], Point], on_wall: bool) -> list[Polygon]:
    """2D-геометрия водосточной трубы, совпадающая с 3D (`house3d.js`, gf#567): тонкий ствол
    (~0,065 м) от 0,18 м до колена, воронка под желобом, наклонное колено, 2 хомута и сливной
    носик внизу (0,18 → 0,08 м)."""
    r = p.radius
    xc, _ = at(p.center)
    xe, _ = at(p.elbow)
    _, (_, _, y_knee), (_, _, y_base), (tx, ty, _) = p.path()

    # 1. Вертикальный ствол от 0,18 м до колена
    stem = _rect(xc - r, y_base, xc + r, y_knee)
    # 2. Воронка-приёмник под желобом (высота 0,08 м, верх 1,55 * d, низ 1,05 * d)
    y_f0, y_f1, r0, r1 = p.funnel()
    funnel: Polygon = [
        (xe - r0, y_f0), (xe + r0, y_f0), (xe + r1, y_f1), (xe - r1, y_f1),
    ]
    # 3. Колено от верха ствола к воронке
    knee = _segment_poly((xc, y_knee), (xe, p.z_top), r)
    # 4. Два хомута крепления на долях 0,35 и 0,72 высоты ствола
    clamps = [
        _rect(xc - r * 1.35, y - PIPE_CLAMP_H_M / 2, xc + r * 1.35, y + PIPE_CLAMP_H_M / 2)
        for frac in PIPE_CLAMP_FRACS
        for y in (y_base + (y_knee - y_base) * frac,)
    ]
    # 5. Сливной носик внизу (0,18 → 0,08 м): на торце — отвод наружу, на фасаде — трапеция
    spout: Polygon = [
        (xc - r * 1.15, PIPE_SPOUT_M), (xc + r * 1.15, PIPE_SPOUT_M),
        (xc + r, y_base), (xc - r, y_base),
    ]
    if not on_wall:
        xt, _ = at((tx, ty))
        if abs(xt - xc) > EPS:
            spout = _segment_poly((xc, y_base), (xt, PIPE_SPOUT_M), r)
    return [stem, knee, funnel, *clamps, spout]


def _segment_poly(a: Point, b: Point, half_w: float) -> Polygon:
    """Полоса шириной `2 * half_w` вдоль отрезка a→b; при нулевой длине — прямоугольник."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if length <= EPS:
        return _rect(a[0] - half_w, min(a[1], b[1]), a[0] + half_w, max(a[1], b[1]))
    nx, ny = -dy / length * half_w, dx / length * half_w
    return [(a[0] - nx, a[1] - ny), (a[0] + nx, a[1] + ny),
            (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny)]


def _rect(x0: float, y0: float, x1: float, y1: float) -> Polygon:
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def height(items: Items) -> float:
    """Высота верха самой высокой трубы — для рамки листа; труб нет — 0."""
    return max((c.z1 for c in items.chimneys), default=0.0)
