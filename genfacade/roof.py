"""Крыша дома (gf#320): скаты над прямоугольным контуром — для листа (шаг 6) и дома объёмом.

Скат — плоскость, которая поднимается от карнизной кромки (линии стены на высоте карниза) внутрь
дома с уклоном крыши; за стену она продолжается свесом и опускается. Крыша — нижняя огибающая
скатов: высота над точкой плана — меньшая из высот всех скатов. Вид крыши задаёт, от каких стен
идут скаты: двускатная — от двух длинных, вальмовая — от всех, односкатная — от одной длинной.
Так фронтоны, вальмы и конёк получаются сами, а соседние фасады сходятся на углу по построению:
высота над углом одна для обеих стен (`facade: Общие параметры дома`).

Модель шага 4 крыши не касается: её стена — силуэт до карниза. Отсюда только то, что рисуется
выше: стена над карнизом (фронтон, верх стены под односкатной крышей) и кровля на виде. В JSON
листа их нет: их однозначно задают крыша дома (HouseSpec) и план, лист и дом объёмом считают здесь.
Контур не из четырёх сторон — крыша по крыльям (`roofs`, ниже): нижняя огибающая скатов от всех
стен верна только для выпуклого контура, поэтому у Г-, Т-, П-дома она своя у каждого крыла. Контур,
что не разбивается на крылья (косой), — скатов нет, валидатор предупреждает (`Rule.ROOF_FLAT`).

Дом из частей разной высоты (gf#322, `facade: Части дома`): у каждого крыла контура своя крыша
вида дома, как у отдельного прямоугольного дома, с карнизом части. Крыша части обрывается на
стене более высокого соседа: площадь — крыло со свесом, свес не режется (`_area`). Стена более
высокой части над крышей нижней — `joints`: на листе её видно со стороны нижней части, линия
примыкания — по кровле нижней.
"""

import dataclasses
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations
from typing import NamedTuple

import shapely

from genfacade.parts import Span, parts_of, side_spans, stepped
from genfacade.plan.genplan_svg import PlanError
from genfacade.schema import (
    EPS,
    Element,
    ElementClass,
    FacadeSheet,
    ForbiddenZone,
    OpeningKind,
    Point,
    Polygon,
    Rect,
    Roof,
    RoofKind,
    WallGable,
)
from genfacade.unfold import plan_corners

RECT_SIDES = 4
FAR = 1e4  # полуплоскость отсечения — полоса такой длины, метров: больше любого дома

Point3 = tuple[float, float, float]


@dataclass(frozen=True)
class Slope:
    """Плоскость ската: кромка проходит через точку `at`, `inward` — нормаль стены внутрь дома.

    `base` и `rise` — высота кромки и рост на метр глубины. Пусто — карниз дома и уклон крыши
    (`Roofline`): так скат идёт от карниза. Свои значения — у верхнего пологого ската мансардной
    (кромка на переломе) и у малой вальмы полувальмовой (кромка на верху усечённого щипца).
    """

    at: Point
    inward: Point
    base: float | None = None
    rise: float | None = None

    def depth(self, p: Point) -> float:
        """Насколько точка плана глубже кромки внутрь дома (за стеной — меньше нуля)."""
        return (p[0] - self.at[0]) * self.inward[0] + (p[1] - self.at[1]) * self.inward[1]


@dataclass(frozen=True)
class Roofline:
    """Скаты дома: углы контура в плане, карниз, рост высоты на метр глубины, свес."""

    corners: list[Point]
    slopes: list[Slope]
    eaves: float
    rise: float
    overhang: float  # карнизный свес — за стену со скатом
    gable_overhang: float  # фронтонный — за стену без ската (щипец, торец)

    def slope_base(self, s: Slope) -> float:
        """Высота кромки ската: своя (перелом, усечение) или карниз дома."""
        return self.eaves if s.base is None else s.base

    def slope_rise(self, s: Slope) -> float:
        """Рост ската на метр глубины: свой (верхний пологий) или уклон крыши."""
        return self.rise if s.rise is None else s.rise

    def slope_height(self, s: Slope, p: Point) -> float:
        """Высота плоскости ската s над точкой плана p."""
        return self.slope_base(s) + self.slope_rise(s) * s.depth(p)

    def height(self, p: Point) -> float:
        return min((self.slope_height(s, p) for s in self.slopes), default=self.eaves)

    @property
    def reach(self) -> float:
        """Наибольший свес — для рамок и отсечек, которым важен вынос кровли, а не его сторона."""
        return max(self.overhang, self.gable_overhang)

    def side_overhangs(self) -> list[float]:
        """Свес каждой стороны контура: карнизный у стороны со скатом, фронтонный — у остальных.
        Скатов нет (плоская крыша) — карнизный по всем сторонам. Малая вальма полувальмовой идёт
        от верха усечённого щипца: её свес в плане — не вынос карниза, а ноль (иначе кровля ушла
        бы за щипец вниз по скату)."""
        if not self.slopes:
            return [self.overhang] * len(self.corners)
        out = []
        for c in self.corners:
            anchored = [s for s in self.slopes if math.dist(s.at, c) <= EPS]
            if anchored and min(self.slope_base(s) for s in anchored) > self.eaves + EPS:
                out.append(0.0)
            else:
                out.append(self.overhang if anchored else self.gable_overhang)
        return out

    def outline(self) -> shapely.Geometry:
        """Контур кровли в плане: каждая сторона вынесена наружу на свой свес. Свесы равны —
        контур с митровыми углами; разные — пересечение полуплоскостей сторон (крылья — выпуклые
        прямоугольники)."""
        base, over = shapely.Polygon(self.corners), self.side_overhangs()
        if len(set(over)) == 1:
            return base.buffer(over[0], join_style="mitre")
        sign = 1.0 if shapely.is_ccw(base.exterior) else -1.0
        far = 4.0 * (base.length + max(over))
        area = base.buffer(far, join_style="mitre")
        for k, d in enumerate(over):
            (x0, y0), (x1, y1) = self.corners[k], self.corners[(k + 1) % len(self.corners)]
            n = math.dist((x0, y0), (x1, y1))
            out = (sign * (y1 - y0) / n, -sign * (x1 - x0) / n)  # наружу от стороны
            ux, uy = (x1 - x0) / n, (y1 - y0) / n
            ax, ay = x0 + out[0] * d - ux * far, y0 + out[1] * d - uy * far
            bx, by = x1 + out[0] * d + ux * far, y1 + out[1] * d + uy * far
            half = shapely.Polygon([(ax, ay), (bx, by), (bx - out[0] * far, by - out[1] * far),
                                    (ax - out[0] * far, ay - out[1] * far)])
            area = area.intersection(half)
        return area


def roofline(sheet: FacadeSheet) -> Roofline | None:
    """Скаты прямоугольного дома; крыша плоская, контур не прямоугольник или дом из частей — None
    (дом из частей — `roofs`)."""
    sides = [f.side for f in sheet.facades]
    roof = sheet.spec.roof
    if _parted(sheet) or not builds(sheet):
        return None
    corners = plan_corners(sides)
    normals = [s.orientation for s in sides]
    eaves = _eave_sides(*_walls(sheet), roof)
    slopes = _roof_slopes(corners, normals, eaves, roof, sheet.spec.eaves_m)
    rise = math.tan(math.radians(roof.pitch_deg))
    return Roofline(corners, slopes, sheet.spec.eaves_m, rise, roof.overhang_m,
                    roof.gable_overhang)


def builds(sheet: FacadeSheet) -> bool:
    """Скаты строятся: контур — прямоугольник со скатной крышей дома или дом из частей (разной
    высоты или Г-, Т-, П-дом одной), у одной из которых крыша скатная."""
    if _parted(sheet):
        return any(r.kind is not RoofKind.FLAT for r in sheet.roofs or [sheet.spec.roof])
    return len(sheet.facades) == RECT_SIDES and bool(_eave_sides(*_walls(sheet), sheet.spec.roof))


def _wing_rects(sheet: FacadeSheet) -> list[Rect]:
    """Крылья контура не из четырёх сторон — хранимые листом, без них разбиение контура. Контур,
    что не разбивается на прямоугольники (косой), — пусто: скатов у него нет, как раньше.
    Прямоугольник у хранимых крыльев — дом одной высоты, разрезанный на части под разными крышами
    (gf#460, `wing_splits` разметки): крылья берём как есть."""
    if not sheet.wings and len(sheet.facades) == RECT_SIDES:
        return []
    try:
        return parts_of(sheet, plan_corners([f.side for f in sheet.facades]))
    except (PlanError, ValueError):
        return []


def _parted(sheet: FacadeSheet) -> bool:
    """Дом из частей: разной высоты (участки сторон) или контур из крыльев — крыша у каждого
    крыла своя (`roofs`)."""
    return stepped(sheet) or bool(_wing_rects(sheet))


def part_roof(sheet: FacadeSheet, part: int) -> Roof:
    """Крыша части: своя у листа, без неё — крыша дома (`facade: Крыша над частями дома`)."""
    return sheet.roofs[part] if sheet.roofs else sheet.spec.roof


def _walls(sheet: FacadeSheet) -> tuple[list[float], list[bool], list[Point]]:
    """Длины, входы и наружные нормали сторон листа — для `_eave_sides`."""
    sides = [f.side for f in sheet.facades]
    return [s.length_m for s in sides], [s.has_entrance for s in sides], [s.orientation
                                                                           for s in sides]


def eave_walls(sheet: FacadeSheet) -> set[int]:
    """Стены с карнизом — под нижним краем ската (`facade: Карниз под скатом`): у щипцовой стены
    и высокой стены односкатной крыши края ската нет, свес идёт по скату или торцом. Скатов нет
    (крыша плоская или контур не прямоугольник) — край крыши над всеми стенами. У дома из частей
    стена с карнизом, если у любой её части скат идёт от этой стены."""
    if not builds(sheet):
        return set(range(len(sheet.facades)))
    if _parted(sheet):
        house = roofs(sheet)
        if house is None:  # дом из частей без скатов — карниза нет ни у одной стены
            return set()
        return {k for k, f in enumerate(sheet.facades) if any(
            math.dist(s.inward, (-f.side.orientation[0], -f.side.orientation[1])) <= EPS
            for span in house.spans[k] for s in house.parts[span.part].slopes)}
    return _eave_sides(*_walls(sheet), sheet.spec.roof)


def _eave_sides(lengths: list[float], entrances: list[bool], normals: list[Point], roof: Roof
                ) -> set[int]:
    """Стены прямоугольника, от которых идут скаты (`facade: Направление ската`); стороны 0, 2 и
    1, 3 — пары напротив, normals — их наружные нормали. С направлением крыши низ ската — на стене,
    что смотрит в его сторону, у двускатной — и на стене напротив. Без него двускатная — от длинных
    стен, односкатная — низ у длинной стены со входом, иначе у первой из длинных."""
    if roof.down_to is not None:
        to = roof.down_to.normal
        down = max(range(RECT_SIDES), key=lambda k: normals[k][0] * to[0] + normals[k][1] * to[1])
        return {down, (down + 2) % RECT_SIDES} if roof.kind is RoofKind.GABLE else {down}
    first = 0 if lengths[0] >= lengths[1] - EPS else 1  # пара длинных стен
    long = (first, first + 2)
    low = next((k for k in long if entrances[k]), first)
    return {RoofKind.FLAT: set(), RoofKind.HIP: set(range(RECT_SIDES)), RoofKind.GABLE: set(long),
            RoofKind.SHED: {low}, RoofKind.MANSARD: set(long),
            RoofKind.HALF_HIP: set(long)}[roof.kind]


def _roof_slopes(corners: list[Point], normals: list[Point], on: set[int], roof: Roof,
                 eaves: float) -> list[Slope]:
    """Плоскости скатов вида roof от карнизных стен on (gf#543: и верхние/торцевые у мансардной
    и полувальмовой). Плоскости идут от карниза с уклоном крыши; у мансардной над переломом —
    вторая, пологая, у полувальмовой на торцах — малая вальма от верха усечённого щипца."""
    rise = math.tan(math.radians(roof.pitch_deg))
    slopes = [Slope(corners[k], (-normals[k][0], -normals[k][1])) for k in sorted(on)]
    half = _halfspan(corners, normals, on)
    if half is None:
        return slopes
    if roof.kind is RoofKind.MANSARD:
        return _mansard_slopes(corners, normals, sorted(on), roof, eaves, rise, half)
    if roof.kind is RoofKind.HALF_HIP:
        return slopes + _half_hip_slopes(corners, normals, on, roof, eaves, rise, half)
    return slopes


def _halfspan(corners: list[Point], normals: list[Point], on: set[int]) -> float | None:
    """Половина пролёта между двумя противоположными карнизными стенами; их нет — None."""
    sides = sorted(on)
    if len(sides) != 2:
        return None
    k, j = sides
    if normals[k][0] * normals[j][0] + normals[k][1] * normals[j][1] > -0.5:
        return None
    span = abs((corners[j][0] - corners[k][0]) * normals[k][0]
               + (corners[j][1] - corners[k][1]) * normals[k][1])
    return span / 2 if span > EPS else None


def _mansard_slopes(corners: list[Point], normals: list[Point], sides: list[int], roof: Roof,
                    eaves: float, rise: float, half: float) -> list[Slope]:
    """Скаты мансардной: от каждого карниза крутой нижний, от перелома — пологий верхний."""
    broken, out = roof.break_frac * half, []
    for k in sides:
        inward = (-normals[k][0], -normals[k][1])
        out.append(Slope(corners[k], inward))
        at = (corners[k][0] + inward[0] * broken, corners[k][1] + inward[1] * broken)
        out.append(Slope(at, inward, base=eaves + rise * broken, rise=roof.upper_rise))
    return out


def _half_hip_slopes(corners: list[Point], normals: list[Point], on: set[int], roof: Roof,
                     eaves: float, rise: float, half: float) -> list[Slope]:
    """Малые вальмы полувальмовой на торцах: от верха усечённого щипца до конька."""
    base = eaves + half * rise * (1 - roof.hip_frac)
    return [Slope(corners[k], (-normals[k][0], -normals[k][1]), base=base, rise=rise)
            for k in range(len(corners)) if k not in on]


def wall_axis(line: Roofline, k: int) -> tuple[Point, Point, float]:
    """Вид стены k: начало в плане (её левый край снаружи — угол k+1), единичное направление
    слева направо и длина."""
    return axis(line.corners, k)


def axis(corners: list[Point], k: int) -> tuple[Point, Point, float]:
    n = len(corners)
    left, right = corners[(k + 1) % n], corners[k]
    length = math.dist(left, right)
    return left, ((right[0] - left[0]) / length, (right[1] - left[1]) / length), length


# Точка плана (или её вершина в объёме) → (x вдоль стены, d к зрителю); читаются только x, y.
PlanToView = Callable[[Point | Point3], tuple[float, float]]


class ViewFrame(NamedTuple):
    """Вид стены k: `at` — точка плана → (x вдоль стены слева направо, расстояние к зрителю от
    стены), `toward` — наружная нормаль стены, `front` — середина глубины дома: что дальше от
    зрителя, чем она, — в задней половине, за домом."""

    at: PlanToView
    toward: Point
    front: float


def projector(left: Point, u: Point, toward: Point) -> PlanToView:
    """Точка плана → (x вдоль стены от left по u, d от стены по toward)."""
    return lambda p: ((p[0] - left[0]) * u[0] + (p[1] - left[1]) * u[1],
                      (p[0] - left[0]) * toward[0] + (p[1] - left[1]) * toward[1])


def view_frame(corners: list[Point], k: int) -> ViewFrame:
    left, u, _ = axis(corners, k)
    toward = (u[1], -u[0])
    at = projector(left, u, toward)
    depth = [at(c)[1] for c in corners]
    return ViewFrame(at, toward, (max(depth) + min(depth)) / 2)


def visible_strips(shape: Polygon, depth: float, plan: Polygon) -> list[Polygon]:
    """На ортогональном виде вычесть полосы, за которыми элемент закрыт ближней стеной.

    План уже в осях вида (x, глубина к зрителю). Вертикальные в плане рёбра видны торцом.
    """
    left, right = min(x for x, _ in shape), max(x for x, _ in shape)
    masks = []
    for (x, d), (y, e) in zip(plan, plan[1:] + plan[:1], strict=True):
        overlap = min(right, max(x, y)) - max(left, min(x, y))
        if abs(d - e) <= EPS and d > depth + EPS and overlap > EPS:
            masks.append(shapely.box(min(x, y), -FAR, max(x, y), FAR))
    if not masks:
        return [shape]
    return polygons(shapely.Polygon(shape).difference(shapely.union_all(masks)))


def above_eaves(line: Roofline, k: int) -> Polygon | None:
    """Стена k выше карниза — по высоте крыши над линией стены; не выше карниза — None."""
    left, u, length = wall_axis(line, k)
    return _above(line, left, u, 0.0, length)


def _breaks(line: Roofline, at, x0: float, x1: float) -> list[float]:
    """Где на отрезке [x0, x1] линии at(x) над домом сменяется скат — излом верха; с концами."""
    xs = {x0, x1}
    for a, b in combinations(line.slopes, 2):
        gap0 = line.slope_height(a, at(x0)) - line.slope_height(b, at(x0))
        gap1 = line.slope_height(a, at(x1)) - line.slope_height(b, at(x1))
        if abs(gap1 - gap0) > EPS and x0 + EPS < (
                x := x0 + gap0 / (gap0 - gap1) * (x1 - x0)) < x1 - EPS:
            xs.add(x)
    return sorted(xs)


def _walker(left: Point, u: Point):
    """Точка линии (начало left, направление u) по расстоянию x вдоль неё."""
    return lambda x: (left[0] + u[0] * x, left[1] + u[1] * x)


def _above(line: Roofline, left: Point, u: Point, x0: float, x1: float) -> Polygon | None:
    """Стена над карнизом на участке [x0, x1] стены (начало left, направление u)."""
    at = _walker(left, u)
    top = [(x, line.height(at(x))) for x in _breaks(line, at, x0, x1)]
    ring = [(x0, line.eaves), *top, (x1, line.eaves)]
    if max(y for _, y in top) - line.eaves <= EPS:
        return None
    return [p for p, q in zip(ring, ring[1:] + ring[:1], strict=True) if math.dist(p, q) > EPS]


def faces(line: Roofline, base: shapely.Geometry | None = None
          ) -> list[tuple[Slope, list[Point3]]]:
    """Скаты в объёме: у каждого — часть плана со свесом, где он ниже остальных; вершины —
    (x, y плана, высота). base — площадь крыши вместо контура со свесом (дом из частей)."""
    out = []
    if base is None:
        base = line.outline()
    for s in line.slopes:
        area = base
        for other in (o for o in line.slopes if o is not s):
            area = area.intersection(_not_above(line, s, other))
        for piece in getattr(area, "geoms", [area]):
            if isinstance(piece, shapely.Polygon) and piece.area > EPS:
                ring = list(shapely.Polygon(piece).exterior.coords)[:-1]
                out.append((s, [(x, y, line.slope_height(s, (x, y))) for x, y in ring]))
    return out


def _not_above(line: Roofline, s: Slope, other: Slope) -> shapely.Polygon:
    """Полуплоскость, где скат s не выше ската other: (r_s·n_s − r_o·n_o)·p ≤ c_o − c_s +
    r_o·a_o·n_o − r_s·a_s·n_s, c — высота кромки. Плоскости одного направления (мансардная:
    крутой и пологий скат от одной стены) — сравнение высот, а не нормалей."""
    rs, ro = line.slope_rise(s), line.slope_rise(other)
    n = (rs * s.inward[0] - ro * other.inward[0], rs * s.inward[1] - ro * other.inward[1])
    c = (line.slope_base(other) - line.slope_base(s)
         + rs * (s.inward[0] * s.at[0] + s.inward[1] * s.at[1])
         - ro * (other.inward[0] * other.at[0] + other.inward[1] * other.at[1]))
    if math.hypot(*n) <= EPS:  # плоскости параллельны: одна всегда выше — вся площадь или пусто
        return halfplane((1.0, 0.0), FAR) if c >= -EPS else shapely.Polygon()
    return halfplane(n, c)


def halfplane(n: Point, c: float) -> shapely.Polygon:
    """Полуплоскость n·p ≤ c (n ненулевой) — полосой длины FAR."""
    size = math.hypot(*n)
    unit = (n[0] / size, n[1] / size)
    on = (unit[0] * c / size, unit[1] * c / size)  # точка на границе
    along = (-unit[1] * FAR, unit[0] * FAR)
    back = (-unit[0] * FAR, -unit[1] * FAR)
    return shapely.Polygon([
        (on[0] + along[0], on[1] + along[1]), (on[0] - along[0], on[1] - along[1]),
        (on[0] - along[0] + back[0], on[1] - along[1] + back[1]),
        (on[0] + along[0] + back[0], on[1] + along[1] + back[1])])


def roof_view(line: Roofline, k: int, thickness: float) -> list[Polygon]:
    """Кровля на виде стены k: скат, обращённый к зрителю, и торцы кровли толщиной `thickness`,
    повёрнутые к нему (на фронтоне скат виден с ребра — полосой). Скат, уходящий от зрителя, —
    за стеной. Многоугольники в метрах вида: x от левого края стены, y — высота."""
    left, u, _ = wall_axis(line, k)
    return polygons(_projected(faces(line), left, u, thickness))


def _on_view(p: Point3, left: Point, u: Point) -> Point:
    """Точка объёма на виде стены (начало left, направление u): x вдоль стены, y — высота."""
    return (p[0] - left[0]) * u[0] + (p[1] - left[1]) * u[1], p[2]


def _projected(items: list[tuple[Slope, list[Point3]]], left: Point, u: Point, thickness: float
               ) -> shapely.Geometry:
    """Кровля скатов items на виде стены (начало left, направление u): союз проекций."""
    toward = (u[1], -u[0])  # наружная нормаль стены — к зрителю

    def facing(n: Point) -> bool:
        return n[0] * toward[0] + n[1] * toward[1] > EPS

    pieces = []
    for slope, face in items:
        if facing((-slope.inward[0], -slope.inward[1])):
            pieces.append([(x, y, z + thickness) for x, y, z in face])
        pieces += [[a, b, (*b[:2], b[2] + thickness), (*a[:2], a[2] + thickness)]
                   for a, b in _edges(face) if facing(_outward(a, b, face))]
    flat = [shapely.Polygon([_on_view(p, left, u) for p in piece]) for piece in pieces]
    return shapely.union_all([p.buffer(0) for p in flat if p.area > EPS])


def polygons(shape: shapely.Geometry) -> list[Polygon]:
    """Многоугольники фигуры; кольцо с канонической вершины — не зависит от порядка частей."""
    return [list(shapely.normalize(g).exterior.coords)[:-1]
            for g in getattr(shape, "geoms", [shape])
            if isinstance(g, shapely.Polygon) and g.area > EPS]


def _edges(face: list[Point3]) -> list[tuple[Point3, Point3]]:
    return list(zip(face, face[1:] + face[:1], strict=True))


def _outward(a: Point3, b: Point3, face: list[Point3]) -> Point:
    """Нормаль кромки ската ab в плане — наружу от ската."""
    area = sum(p[0] * q[1] - q[0] * p[1] for p, q in _edges(face))  # > 0 — обход против часовой
    dx, dy = b[0] - a[0], b[1] - a[1]
    return (dy, -dx) if area > 0 else (-dy, dx)


# ——— фронтон: стена выше карниза как место окон (gf#321) ———

def gables(sheet: FacadeSheet) -> list[Polygon | None]:
    """Стена выше карниза у каждой стороны листа — зона фронтона, где бывают окна этажа под
    скатом; скаты не строятся, контур не обходится, дом из частей (gf#322: в синтетике обучения
    таких нет, условие модели — как при обучении) или у стены нет части выше карниза — None
    (контур отклоняет развёртка, валидатор и метрики листа на нём не падают)."""
    try:
        line = roofline(sheet)
    except PlanError:
        line = None
    return [None if line is None else above_eaves(line, k) for k in range(len(sheet.facades))]


def sheet_gables(sheet: FacadeSheet) -> list[Polygon | None]:
    """Зона фронтона листа для проверок, отрисовки и метрик: `gables` модели, а у стены со щипцом
    над карнизом (`facade: Щипец над карнизной стеной`) — треугольник, который строит крыша (окно
    мансарды в щипце остаётся окном под скатом). Условие и разметка шага 4 остаются на `gables`:
    щипцов над стеной в корпусе обучения окон нет. Два щипца на одной стене — зона модели."""
    base = gables(sheet)
    # дом из частей (Г-, Т-, П-дом, ступени высоты): `gables` пуст, фронтон — по скатам частей.
    # Зона фронтона отсчитывается от карниза дома (`spec.eaves_m` у `wall_shape`, `gable_room`),
    # поэтому у ступенчатой стены — только там, где карниз всех её участков им и является:
    # щипец низкой части над её карнизом (st-55603: выступ со щипцом под главной крышей) —
    # фронтон; стена более высокой части выше карниза дома — не фронтон, а её тело
    parted = stepped(sheet) or bool(_wing_rects(sheet))
    house = roofs(sheet) if sheet.wall_gables or parted else None
    if house is None:
        return base
    level = {k for k, f in enumerate(sheet.facades)
             if all(abs(r.eaves_m - sheet.spec.eaves_m) <= EPS for r in f.runs)}
    sides = level if parted else {g.side for g in sheet.wall_gables}
    found = [house_above(house, k) if k in sides else [] for k in range(len(base))]
    return [f[0] if len(f) == 1 else above for above, f in zip(base, found, strict=True)]


def gable_windows(sheet: FacadeSheet) -> list[Element]:
    """Окна выше карниза на стенах с фронтоном (`sheet_gables`) — как их видят лист, валидатор,
    метрики и 3D (gf#453)."""
    return [e for f, zone in zip(sheet.facades, sheet_gables(sheet), strict=True)
            if zone is not None for e in f.elements if over_eaves(e, sheet.spec.eaves_m)]


def under_roof(e: Element, floors: int) -> bool:
    """Элемент этажа под скатом — окно во фронтоне и его выводимые элементы — по записи: этаж
    `floors + 1` ставят сборщик разметки, синтетика и модель, по нему ведут себя привязка, уровни
    и раскладка синтетики. Проверки и метрики поле этажа не читают — им `over_eaves`."""
    return (e.floor or 1) > floors


def over_eaves(e: Element, eaves: float) -> bool:
    """Окно во фронтоне по геометрии: верх выше карниза (стену проверяет вызывающий). Так его
    видят валидатор, метрики и дом объёмом: поле этажа пишет сам метод."""
    return e.cls is ElementClass.WINDOW and e.y_m + e.h_m > eaves + EPS


def peaks(above: Polygon, eaves: float) -> list[Point]:
    """Вершины верха стены выше карниза слева направо: у щипца двускатной — конёк; с ними и длиной
    стены зона фронтона восстанавливается (низ — карниз от края до края)."""
    return [p for p in above if p[1] > eaves + EPS]


def slopes(above: Polygon, eaves: float) -> list[tuple[Point, Point]]:
    """Кромки ската на стене: стороны зоны фронтона, кроме низа по карнизу и вертикальных краёв
    стены."""
    pairs = zip(above, above[1:] + above[:1], strict=True)
    return [(a, b) for a, b in pairs
            if abs(a[0] - b[0]) > EPS
            and not (abs(a[1] - eaves) <= EPS and abs(b[1] - eaves) <= EPS)]


def wall_shape(length: float, eaves: float, above: Polygon | None) -> shapely.Geometry:
    """Стена целиком: прямоугольник до карниза и зона фронтона над ним."""
    wall = shapely.box(0.0, 0.0, length, eaves)
    return wall if above is None else wall.union(shapely.Polygon(above))


def room(length: float, eaves: float, above: Polygon | None, offset: float) -> shapely.Geometry:
    """Где может стоять окно: стена целиком без полосы шириной offset вдоль ската."""
    wall = wall_shape(length, eaves, above)
    if above is None or offset <= 0:
        return wall
    band = shapely.union_all([shapely.LineString(e).buffer(offset, cap_style="flat")
                              for e in slopes(above, eaves)])
    return wall.difference(band)
# ——— Дом из частей разной высоты (gf#322) ———


class Extension(NamedTuple):
    """Кровля части `part`, продолженная над соседней частью `into` (поперечный щипец, gf#431):
    zone — площадь продолжения в плане; в ней видна та из двух кровель, что выше."""

    part: int
    into: int
    zone: shapely.Polygon


@dataclass(frozen=True)
class HouseRoof:
    """Крыша дома: контур, скаты каждой части (прямоугольный дом — одна часть), участки сторон и
    продолжения кровель над соседними частями."""

    corners: list[Point]
    parts: list[Roofline]
    spans: list[list[Span]]
    extensions: tuple[Extension, ...] = ()


def roofs(sheet: FacadeSheet) -> HouseRoof | None:
    """Скаты дома — прямоугольного и из частей, со щипцами над карнизными стенами
    (`wall_gables`); крыша плоская или скатов не построить — None."""
    house = _parts_roof(sheet)
    if house is None or not sheet.wall_gables:
        return house
    lines, through = list(house.parts), list(house.extensions)
    for g in sheet.wall_gables:
        if (found := _wall_gable(house, g)) is not None:
            through.append(Extension(len(lines), found[1], found[2]))
            lines.append(found[0])
    return dataclasses.replace(house, parts=lines, extensions=tuple(through))


class Whole(NamedTuple):
    """Стена вместе с фронтоном: силуэт в одну грань, стена над карнизом и зона фронтона листа."""

    silhouette: Polygon
    above: list[Polygon]
    zone: Polygon | None


def merged_walls(sheet: FacadeSheet) -> dict[int, Whole]:
    """Стены, у которых фронтон слит с силуэтом в одну грань (3D и лист): без шва по карнизу и с
    единой толщиной внешнего контура. Фронтон, не слившийся в один многоугольник, — не сюда."""
    house, zones = roofs(sheet), sheet_gables(sheet)
    found = {}
    for k, f in enumerate(sheet.facades):
        above = house_above(house, k) if house is not None else []
        # вершины — на сетку EPS: карниз силуэта и основание фронтона считаются разными путями и
        # расходятся в последних знаках — без этого стык по карнизу оставался щелью, а не краем
        whole = shapely.unary_union([shapely.set_precision(shapely.Polygon(ring), EPS)
                                     for ring in (f.silhouette or [], *above)])
        if above and whole.geom_type == "Polygon":
            found[k] = Whole(list(whole.exterior.coords)[:-1], above, zones[k])
    return found


def _parts_roof(sheet: FacadeSheet) -> HouseRoof | None:
    """Скаты дома без щипцов над карнизными стенами."""
    if (line := roofline(sheet)) is not None:
        return HouseRoof(line.corners, [line], [
            [Span(0.0, wall_axis(line, k)[2], 0)] for k in range(RECT_SIDES)])
    if not stepped(sheet):
        return _wing_house(sheet)
    if not builds(sheet):
        return None
    corners = plan_corners([f.side for f in sheet.facades])
    eaves = {r.part: r.eaves_m for f in sheet.facades for r in f.runs}
    spans = [[Span(r.x0_m, r.x1_m, r.part) for r in f.runs] for f in sheet.facades]
    lines = _lines(sheet, parts_of(sheet, corners), eaves, spans)
    return HouseRoof(corners, lines, spans, _extensions(lines))


def _wing_house(sheet: FacadeSheet) -> HouseRoof | None:
    """Скаты Г-, Т-, П-дома одной высоты: у каждого крыла своя крыша (`part_roof`) с карнизом дома,
    участки сторон — по геометрии крыльев, участков листа у такого дома нет (модель видит стены
    целиком). При `roof.unified` строится единая крыша по внешнему габариту плана (над нишами и
    вырезами крыльца)."""
    if not builds(sheet):
        return None
    corners = plan_corners([f.side for f in sheet.facades])
    if sheet.spec.roof.unified and not sheet.roofs:
        xs, ys = [c[0] for c in corners], [c[1] for c in corners]
        bbox = Rect(x0_m=min(xs), y0_m=min(ys), x1_m=max(xs), y1_m=max(ys))
        spans = [[Span(0.0, f.side.length_m, 0)] for f in sheet.facades]
        return HouseRoof(corners, _lines(sheet, [bbox], [sheet.spec.eaves_m], spans), spans)
    rects = _wing_rects(sheet)
    spans = [side_spans(k, f.side.length_m, corners[k], corners[(k + 1) % len(corners)], rects)
             for k, f in enumerate(sheet.facades)]
    lines = _lines(sheet, rects, [sheet.spec.eaves_m] * len(rects), spans)
    return HouseRoof(corners, lines, spans, _extensions(lines))


class Rank(NamedTuple):
    """Старшинство части: карниз, потом площадь крыла, потом меньший номер (order = −номер)."""

    eaves: float
    area: float
    order: int


def _rank(eaves: float, area: float, number: int) -> Rank:
    return Rank(eaves, area, -number)


def _line_rank(line: Roofline, number: int) -> Rank:
    return _rank(line.eaves, shapely.Polygon(line.corners).area, number)


def _outranks(a: Rank, b: Rank) -> bool:
    """Часть a главнее b: у главной кровля выше у общей стены, и скат другой не идёт от этой стены.
    Карниз и площадь равны с допуском EPS; в остальном всё решает номер."""
    for x, y in ((a.eaves, b.eaves), (a.area, b.area)):
        if abs(x - y) > EPS:
            return x > y
    return a.order > b.order


def own_parts(house: HouseRoof) -> list[int]:
    """Номера частей дома от главной к низшей (`_outranks`); щипцы над стенами (`wall_gables`),
    что дописаны к частям, — не часть дома и сюда не входят. Прямоугольный дом — одна часть."""
    count = 1 + max(s.part for side in house.spans for s in side)
    ranks = {k: _line_rank(house.parts[k], k) for k in range(count)}
    order = list(range(count))
    for _ in range(count):  # частичный порядок `_outranks`: пузырёк, частей единицы
        for i in range(count - 1):
            if _outranks(ranks[order[i + 1]], ranks[order[i]]):
                order[i], order[i + 1] = order[i + 1], order[i]
    return order


def main_part(house: HouseRoof) -> int:
    """Главная часть дома — старшая по `_outranks` среди частей с участком на стене: щипцы над
    карнизной стеной частями не считаются (gf#457: на ней стоят дормеры)."""
    on_walls = sorted({s.part for side in house.spans for s in side})
    best = on_walls[0]
    for k in on_walls[1:]:
        if _outranks(_line_rank(house.parts[k], k), _line_rank(house.parts[best], best)):
            best = k
    return best


class Wing(NamedTuple):
    """Крыло дома для скатов: прямоугольник, карниз и крылья главнее него (`_outranks`)."""

    rect: Rect
    eaves: float
    taller: list[Rect]


def _lines(sheet: FacadeSheet, rects: list[Rect],
           eaves: Sequence[float] | Mapping[int, float],
           spans: list[list[Span]]) -> list[Roofline]:
    """Скаты каждого крыла rects с карнизом eaves[k]."""
    ranks = [_rank(eaves[k], shapely.box(w.x0_m, w.y0_m, w.x1_m, w.y1_m).area, k)
             for k, w in enumerate(rects)]
    return [_part_line(sheet, spans, k, Wing(w, eaves[k], [
        r for j, r in enumerate(rects) if _outranks(ranks[j], ranks[k])]))
            for k, w in enumerate(rects)]


def _part_line(sheet: FacadeSheet, spans: list[list[Span]], part: int, wing: Wing) -> Roofline:
    """Скаты крыла крышей части (`part_roof`) как отдельного прямоугольного дома: углы по
    часовой, сторона k идёт от угла k к k+1; вход на стороне — если он на участке этой части с
    такой наружной нормалью. Без направления крыши скат не идёт от стены, на которую крыло
    опирается более главная часть (wing.taller): кровля поднимается к этой стене и примыкает к ней
    выше карниза (пристройка «в один скат»); если скатов не осталось — вид крыши как есть. Заданное
    направление — как на чертеже, без поправки."""
    w, eaves, taller = wing
    roof = part_roof(sheet, part)
    corners = [(w.x0_m, w.y1_m), (w.x1_m, w.y1_m), (w.x1_m, w.y0_m), (w.x0_m, w.y0_m)]
    normals = [(0.0, 1.0), (1.0, 0.0), (0.0, -1.0), (-1.0, 0.0)]
    entrance = [any(_entrance_on(f, spans[i], part) for i, f in enumerate(sheet.facades)
                    if math.dist(f.side.orientation, n) <= EPS) for n in normals]
    lengths = [w.x1_m - w.x0_m, w.y1_m - w.y0_m] * 2
    on = _eave_sides(lengths, entrance, normals, roof)
    if roof.down_to is None:
        butts = {k for k in on if any(shapely.LineString([corners[k], corners[(k + 1) % 4]])
                                      .intersection(shapely.box(r.x0_m, r.y0_m, r.x1_m, r.y1_m)
                                                    ).length > EPS for r in taller)}
        on = _off_walls(on, butts, roof.kind)
    slopes = _roof_slopes(corners, normals, on, roof, eaves)
    if _ledge(corners, roof.reach):
        slopes = []
    return Roofline(corners, slopes, eaves, math.tan(math.radians(roof.pitch_deg)),
                    roof.overhang_m, roof.gable_overhang)


def _off_walls(on: set[int], butts: set[int], kind: RoofKind) -> set[int]:
    """Стены карниза без тех, на которые опирается более высокая часть. Односкатная опирается
    единственной низкой стороной на стену: низ уходит на противоположную сторону, высокая — у
    стены. Двускатная опирается длинной стеной не «в один скат» (плоскость в 1,5–2 м, что
    поднимается к стене выше карниза и читается палаткой, gf#412), а коньком от стены: скаты — от
    двух других стен, как у крыльца с щипцом наружу. У остальных видов, если опираются все
    стены, — как есть."""
    if kind is RoofKind.GABLE and on & butts:
        across = {(k + 1) % RECT_SIDES for k in on}  # другая пара стен напротив
        if not across & butts:
            return across
    if kind in (RoofKind.MANSARD, RoofKind.HALF_HIP):
        return on  # ломаная и полувальмовая держат форму: крыло под ними не «в один скат»
    free = on - butts
    if not free and kind is RoofKind.SHED:
        free = {(k + 2) % RECT_SIDES for k in on}
    return free or on


def _entrance_on(facade, spans: list[Span], part: int) -> bool:
    return any(o.kind is OpeningKind.ENTRANCE and r.x0 - EPS <= o.x_m
               and o.x_m + o.width_m <= r.x1 + EPS
               for r in spans if r.part == part for o in facade.side.openings)


def _area(house: HouseRoof, k: int) -> shapely.Geometry:
    """Площадь крыши части k: крыло со свесом по всему контуру. Ни одна крыша не режется свесом
    другой (gf#412): свес верхней нависает над нижней крышей, а нижняя обрывается на стене более
    высокой части (её крыло не вычитается из верхней) — и на линии их общей стены: за ней свес
    нижней висел бы перед стеной верхней (gf#431). Какая выше — `_outranks`."""
    me = house.parts[k]
    rect = shapely.Polygon(me.corners)
    above = [shapely.Polygon(other.corners) for j, other in enumerate(house.parts)
             if _outranks(_line_rank(other, j), _line_rank(me, k))]
    area = me.outline()
    if above:
        cut = [z for a in above if (z := _past_shared_wall(rect, a, me.reach)) is not None]
        area = area.difference(shapely.union_all([*above, *cut])).union(rect)
    zones = [e.zone for e in house.extensions if e.part == k]
    return area.union(shapely.union_all(zones)) if zones else area


def _past_shared_wall(rect: shapely.Polygon, above: shapely.Polygon,
                      overhang: float) -> shapely.Geometry | None:
    """Зона свеса верхнего крыла above за линией его общей стены с rect — там свес rect висел бы
    перед стеной above; где rect длиннее above, свес над стеной rect — дальше этой зоны. Общей
    стены нет — None."""
    shared = rect.intersection(above)
    if not isinstance(shared, shapely.LineString) or shared.length <= EPS:
        return None
    (x0, y0), (x1, y1) = shared.coords[0], shared.coords[-1]
    ux, uy = (x1 - x0) / shared.length, (y1 - y0) / shared.length
    far = rect.length + above.length  # дальше любого свеса обоих крыльев
    line = shapely.LineString([(x0 - ux * far, y0 - uy * far), (x1 + ux * far, y1 + uy * far)])
    mine = line.buffer(far, cap_style="flat", single_sided=True)
    if mine.intersection(rect).area <= EPS:  # сторона rect — с другой стороны линии
        mine = line.buffer(-far, cap_style="flat", single_sided=True)
    return above.buffer(overhang, join_style="mitre").difference(mine)


# ——— Поперечный щипец: кровля части над соседней (gf#431, `facade: Поперечный щипец`) ———


class Plane(NamedTuple):
    """Плоскость ската: высота h = a·x + b·y + c над точкой плана."""

    a: float
    b: float
    c: float


def _plane(line: Roofline, s: Slope) -> Plane:
    k = line.slope_rise(s)
    return Plane(k * s.inward[0], k * s.inward[1],
                 line.slope_base(s) - k * (s.at[0] * s.inward[0] + s.at[1] * s.inward[1]))


def _extensions(parts: list[Roofline]) -> tuple[Extension, ...]:
    """Продолжения кровель: часть упирается в соседа не ниже её по карнизу торцом щипца, и её
    кровля над общей линией где-то выше кровли соседа — она идёт над соседом до его кровли
    (ендова), а не обрывается стенкой (`_joint`)."""
    return tuple(e for k, me in enumerate(parts) for j, other in enumerate(parts)
                 if j != k and other.eaves >= me.eaves - EPS for e in _through(k, j, parts))


def _through(k: int, j: int, parts: list[Roofline]) -> list[Extension]:
    me, other = parts[k], parts[j]
    shared = shapely.Polygon(me.corners).intersection(shapely.Polygon(other.corners))
    out = []
    for seg in getattr(shared, "geoms", [shared]):
        if not isinstance(seg, shapely.LineString) or seg.length <= EPS:
            continue
        zone = _sweep(me, other, seg)
        if zone is not None and _meets(me, other, seg, zone):
            out.append(Extension(k, j, zone))
    return out


def _meets(me: Roofline, other: Roofline, seg: shapely.LineString, zone: shapely.Polygon) -> bool:
    """Кровля me у общей линии где-то выше кровли other и уходит под неё в zone, не выше её конька:
    иначе она прошла бы соседа насквозь (эркер у торца щипца — под щипцом, а не под кровлей)."""
    return _rises_over(me, other, seg) and _top(me, seg) <= _ridge(other, zone) + EPS


def _ridge(line: Roofline, zone: shapely.Geometry) -> float:
    """Верх кровли line над zone."""
    return max((z for _, face in faces(line, zone) for _, _, z in face), default=line.eaves)


def _sweep(me: Roofline, other: Roofline, seg: shapely.LineString) -> shapely.Polygon | None:
    """Площадь над соседом, куда идёт кровля me через общую линию seg: полоса шириной seg по
    скату соседа, что поднимается от этой линии, до его конька — за коньком скат соседа опускается,
    и щипец вышел бы над ним снова. None — seg не торец щипца me (от этой стены или напротив идёт
    скат) или кровля соседа от seg не поднимается (торец его щипца, плоская)."""
    (x0, y0), y1 = seg.coords[0], seg.coords[-1][1]
    centre = shapely.Polygon(me.corners).centroid
    along_x = abs(y1 - y0) <= EPS  # общая линия вдоль x — кровля идёт по y
    n = (0.0, math.copysign(1.0, y0 - centre.y)) if along_x else (
        math.copysign(1.0, x0 - centre.x), 0.0)
    # Скат от самой стены стыка (`inward == -n`): это карниз, а не торец — продления нет.
    # Передний скат вальмового крыла (`inward == +n`) поднимается к стыку и не мешает ендове.
    if any(s.inward[0] * n[0] + s.inward[1] * n[1] < -EPS for s in me.slopes):
        return None
    return _up_to_ridge(other, seg, n)


def _up_to_ridge(other: Roofline, seg: shapely.LineString, n: Point) -> shapely.Polygon | None:
    """Полоса шириной seg (вдоль оси плана) в сторону n по скату other, что поднимается от seg,
    до его конька; такого ската нет — None."""
    (x0, y0), (x1, y1) = seg.coords[0], seg.coords[-1]
    rising = [face for s, face in faces(other, shapely.Polygon(other.corners))
              if math.dist(s.inward, n) <= EPS]
    if not rising:
        return None
    reach = [x * n[0] + y * n[1] for face in rising for x, y, _ in face]
    far = max(reach) * (n[0] + n[1])  # дальняя точка ската соседа по n — линия конька
    if abs(y1 - y0) <= EPS:  # линия вдоль x — полоса идёт по y
        return shapely.box(min(x0, x1), min(y0, far), max(x0, x1), max(y0, far))
    return shapely.box(min(x0, far), min(y0, y1), max(x0, far), max(y0, y1))


def _wall_gable(house: HouseRoof, g: WallGable) -> tuple[Roofline, int, shapely.Polygon] | None:
    """Щипец над карнизной стеной (`facade: Щипец над карнизной стеной`): скаты от линий x0 и x1
    поперёк стены, карниз и свес — части под серединой участка; площадь — полоса участка от стены
    по скату части до её конька. Вершина щипца не выше конька части — иначе его конёк прошёл бы
    крышу насквозь: уклон уменьшается до щипца «до конька» (у разметки конёк ядра по уклону и
    глубине из параметров бывает ниже, чем на листе). Скат части от стены не поднимается (торец) —
    None."""
    left, u, _ = axis(house.corners, g.side)
    at, mid = _walker(left, u), (g.x0_m + g.x1_m) / 2
    host = next(s.part for s in house.spans[g.side] if s.x0 - EPS <= mid <= s.x1 + EPS)
    base = house.parts[host]
    seg = shapely.LineString([at(g.x0_m), at(g.x1_m)])
    zone = _up_to_ridge(base, seg, (-u[1], u[0]))  # внутрь дома от стены
    if zone is None:
        return None
    rise = min(math.tan(math.radians(g.pitch_deg)),
               (_ridge(base, zone) - base.eaves) / (mid - g.x0_m))
    # бокового свеса у щипца нет: скат щипца круче ската части, и за краями участка его свес
    # висел бы под кромкой свеса части (gf#431); свес вперёд совпадает с выносом части, чтобы на
    # боковом виде не было ступеньки-выреза над свесом.
    line = Roofline(list(shapely.Polygon(zone).exterior.coords)[:-1],
                    [Slope(at(g.x0_m), u), Slope(at(g.x1_m), (-u[0], -u[1]))], base.eaves,
                    rise, 0.0, base.overhang)
    if not _meets(line, base, seg, zone):
        return None
    # свес части под щипцом прерывается, как карниз на листе: перед стеной видна кровля щипца
    eave = seg.buffer(base.overhang, cap_style="flat", single_sided=True)
    return line, host, zone.union(eave if eave.intersection(zone).area <= EPS else
                                  seg.buffer(-base.overhang, cap_style="flat", single_sided=True))


def _along(seg: shapely.LineString):
    """Точка отрезка seg по расстоянию x от его начала и длина отрезка."""
    (x0, y0), (x1, y1) = seg.coords[0], seg.coords[-1]
    u = ((x1 - x0) / seg.length, (y1 - y0) / seg.length)
    return (lambda x: (x0 + u[0] * x, y0 + u[1] * x)), seg.length


def _rises_over(me: Roofline, other: Roofline, seg: shapely.LineString) -> bool:
    """Кровля me над линией seg где-то выше кровли other — иначе она уходит под неё сама."""
    at, length = _along(seg)
    xs = set(_breaks(me, at, 0.0, length)) | set(_breaks(other, at, 0.0, length))
    return any(me.height(at(x)) > other.height(at(x)) + EPS for x in xs)


def _top(line: Roofline, seg: shapely.LineString) -> float:
    """Верх кровли line над отрезком seg — конёк щипца на торце."""
    at, length = _along(seg)
    return max(line.height(at(x)) for x in _breaks(line, at, 0.0, length))


def _surface(line: Roofline, zone: shapely.Geometry) -> list[tuple[shapely.Geometry, Plane]]:
    """Кровля line над zone плоскими кусками; у плоской крыши — карниз по всей zone."""
    if not line.slopes:
        return [(zone, Plane(0.0, 0.0, line.eaves))]
    return [(shapely.Polygon([(x, y) for x, y, _ in face]), _plane(line, s))
            for s, face in faces(line, zone)]


def _higher(pieces: list[tuple[shapely.Geometry, Plane]], plane: Plane,
            strict: bool = False) -> shapely.Geometry:
    """Где кровля из кусков pieces выше (strict) или не ниже плоскости plane."""
    out = []
    for shape, q in pieces:
        n, c = (q.a - plane.a, q.b - plane.b), plane.c - q.c  # plane ≤ q ⇔ −n·p ≤ −c
        if math.hypot(*n) <= EPS:
            if (q.c > plane.c + EPS) if strict else (q.c >= plane.c - EPS):
                out.append(shape)
            continue
        out.append(shape.intersection(halfplane((-n[0], -n[1]), -c)))
    return shapely.union_all(out) if out else shapely.Polygon()


def _part_faces(house: HouseRoof, k: int) -> list[tuple[Slope, list[Point3]]]:
    """Скаты части k на её площади; где кровля продолжена над соседом (или сосед — над ней),
    остаётся только та из двух, что выше: так получаются ендовы поперечного щипца. При совпадении
    плоскостей (единый скат вальмы) грань оставляет принимающая часть `e.into` — без дыры и
    двойного наложения."""
    line = house.parts[k]
    found = faces(line, _area(house, k))
    rivals = [(e.zone, house.parts[e.into if e.part == k else e.part], k == e.into)
              for e in house.extensions if k in (e.part, e.into)]
    if not rivals:
        return found
    out = []
    for s, face in found:
        plane, shape = _plane(line, s), shapely.Polygon([(x, y) for x, y, _ in face])
        for zone, rival, strict in rivals:
            shape = shape.difference(
                _higher(_surface(rival, zone), plane, strict).intersection(zone))
        for piece in getattr(shape, "geoms", [shape]):
            if isinstance(piece, shapely.Polygon) and piece.area > EPS:
                out.append((s, [(x, y, plane.a * x + plane.b * y + plane.c)
                                for x, y in list(shapely.normalize(piece).exterior.coords)[:-1]]))
    return out


def house_above(house: HouseRoof, k: int, inset: float = 0.0) -> list[Polygon]:
    """Стена k выше карниза: по участку каждой части — фронтон или верх стены под односкатной.
    inset — линия сечения сдвинута от стены внутрь дома на inset метров (внутренняя грань
    стены толщиной inset): под односкатной крыша там ниже, чем над наружной гранью."""
    left, u, _ = axis(house.corners, k)
    left = (left[0] - u[1] * inset, left[1] + u[0] * inset)
    out = []
    for span in house.spans[k]:
        base = _above(house.parts[span.part], left, u, span.x0, span.x1)
        over = [o for e in house.extensions if e.into == span.part
                if (o := _above_zone(house.parts[e.part], e.zone, left, u, span)) is not None]
        if not over:
            out += [base] if base is not None else []
            continue
        top = shapely.box(span.x0, house.parts[span.part].eaves, span.x1, FAR)
        out += polygons(shapely.union_all([shapely.Polygon(p) for p in [base, *over] if p])
                         .intersection(top))
    return out


def _above_zone(line: Roofline, zone: shapely.Polygon, left: Point, u: Point,
                span: Span) -> Polygon | None:
    """Щипец продолженной кровли line на участке стены span: там, где её площадь zone выходит на
    линию стены (поперечный щипец проходит соседа насквозь, gf#431)."""
    at = _walker(left, u)
    on = zone.intersection(shapely.LineString([at(span.x0), at(span.x1)]))
    if on.length <= EPS:
        return None
    xs = [(p[0] - left[0]) * u[0] + (p[1] - left[1]) * u[1] for p in on.coords]
    return _above(line, left, u, min(xs), max(xs))


def house_faces(house: HouseRoof) -> list[list[Point3]]:
    """Скаты всех частей в объёме; у части с плоской крышей — плита на её карнизе по площади
    крыши части: иначе над ней в 3D и IFC дыра (sd-sit-2013: плоская часть при односкатной)."""
    if len(house.parts) == 1:
        return [face for _, face in faces(house.parts[0])]
    return [face for k in range(len(house.parts)) for face in _faces_of(house, k)]


def _face_plane(face: list[Point3]) -> Plane | None:
    """Плоскость грани по трём неколлинеарным вершинам; вертикальная — None."""
    (x0, y0, z0) = face[0]
    for (x1, y1, z1), (x2, y2, z2) in combinations(face[1:], 2):
        det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(det) > EPS:
            a = ((z1 - z0) * (y2 - y0) - (z2 - z0) * (y1 - y0)) / det
            b = ((x1 - x0) * (z2 - z0) - (x2 - x0) * (z1 - z0)) / det
            return Plane(a, b, z0 - a * x0 - b * y0)
    return None


def surface(house: HouseRoof) -> Callable[[Point], float | None]:
    """Высота настоящей кровли дома (со свесом, коньками, вальмами и ендовами — по `house_faces`)
    над точкой плана; точка вне кровли — None. Там, где грани перекрываются, — высшая."""
    prepared = []
    for face in house_faces(house):
        plane = _face_plane(face)
        if plane is not None:
            shape = shapely.Polygon([(x, y) for x, y, _ in face])
            shapely.prepare(shape)
            prepared.append((shape, plane))

    def height(p: Point) -> float | None:
        at = shapely.Point(p)
        found = [a * p[0] + b * p[1] + c for shape, (a, b, c) in prepared if shape.covers(at)]
        return max(found, default=None)
    return height


def main_faces(sheet: FacadeSheet) -> tuple[Roofline, list[tuple[Slope, list[Point3]]]] | None:
    """Скаты главной части дома — той, что старше остальных по `_outranks` (щипцы над карнизными
    стенами в счёт не идут: это не части контура); крыши нет — None. Для мансардных окон."""
    house = roofs(sheet)
    if house is None:
        return None
    base_parts = _parts_roof(sheet)
    if base_parts is None:  # части без скатов — и у `roofs` скатов нет
        return None
    best = 0
    for j in range(1, len(base_parts.parts)):
        if _outranks(_line_rank(house.parts[j], j), _line_rank(house.parts[best], best)):
            best = j
    if len(house.parts) == 1:
        return house.parts[0], faces(house.parts[0])
    return house.parts[best], _part_faces(house, best)


def _ledge(corners: list[Point], overhang: float) -> bool:
    """Крыло уже собственного свеса — уступ контура (у разметки — шум в сантиметры): крыши у него
    нет, он под соседними."""
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    return min(max(xs) - min(xs), max(ys) - min(ys)) <= overhang


def _faces_of(house: HouseRoof, k: int) -> list[list[Point3]]:
    """Грани части k. Плита плоской части — без площади крыш частей главнее неё (`_outranks`):
    под их свесом её не видно; у уступа (`_ledge`) плиты нет."""
    line = house.parts[k]
    if line.slopes:
        return [face for _, face in _part_faces(house, k)]
    if _ledge(line.corners, line.reach):
        return []
    over = [_area(house, j) for j, other in enumerate(house.parts)
            if _outranks(_line_rank(other, j), _line_rank(line, k))]
    slab = _area(house, k).difference(shapely.union_all(over)) if over else _area(house, k)
    return [[(x, y, line.eaves) for x, y in ring] for ring in polygons(slab)]


def house_view(house: HouseRoof, k: int, thickness: float) -> list[Polygon]:
    """Кровля на виде стены k: частей, что стоят на ней, и более высоких частей за примыканиями,
    видимыми с неё. Часть, которую заслоняет стена более близкой части, не видна ниже её карниза;
    видна кровля лишь в пределах стены и свеса (за ним лист не рисуется)."""
    if len(house.parts) == 1 and len(house.corners) == RECT_SIDES:
        return roof_view(house.parts[0], k, thickness)
    left, u, length = axis(house.corners, k)
    toward = (u[1], -u[0])

    def front(line: Roofline) -> float:
        return max(c[0] * toward[0] + c[1] * toward[1] for c in line.corners)

    window = shapely.box(-house.parts[0].reach, -1.0, length + house.parts[0].reach, FAR)
    shapes = []
    shown = {s.part for s in house.spans[k]} | {
        j.high for j in joints(house) if j.normal[0] * toward[0] + j.normal[1] * toward[1] > EPS}
    shown |= {e.part for e in house.extensions if e.into in shown}
    for p, line in ((p, line) for p, line in enumerate(house.parts) if p in shown):
        shape = _projected(_part_faces(house, p), left, u, thickness) if line.slopes else \
            _plate_view(house, k, p, length, thickness)
        for q in (q for q in house.parts if front(q) > front(line) + EPS):
            xs = [(c[0] - left[0]) * u[0] + (c[1] - left[1]) * u[1] for c in q.corners]
            shape = shape.difference(shapely.box(min(xs), -1.0, max(xs), q.eaves))
        shapes.append(_within_spans(shape, house, k, p))
    return polygons(shapely.union_all(shapes).intersection(window))


def whole_view(house: HouseRoof, frame: tuple[Point, Point], thickness: float) -> list[Polygon]:
    """Кровля всего дома на сводном виде (`render/svg.py`, gf#518, Этап C): frame — начало и
    направление x вида. Проекция всех граней разом, без обрезки по стене одной стороны: у Г-, Т-,
    П-дома кровля идёт над всем направлением, а не обрывается на каждом коротком отрезке стены."""
    left, u = frame
    sloped = [pair for p, line in enumerate(house.parts) if line.slopes
              for pair in _part_faces(house, p)]
    shapes = [_projected(sloped, left, u, thickness)] if sloped else []
    shapes += [shapely.box(*_slab_band(face, left, u, line.eaves, thickness))
               for p, line in enumerate(house.parts) if not line.slopes
               for face in _faces_of(house, p)]
    return polygons(shapely.union_all(shapes)) if shapes else []


def _slab_band(face: list[Point3], left: Point, u: Point, z: float, thickness: float
               ) -> tuple[float, float, float, float]:
    """Плита плоской части на виде: полоса от карниза до карниза плюс толщина в пределах грани."""
    xs = [_on_view(p, left, u)[0] for p in face]
    return min(xs), z, max(xs), z + thickness


def _plate_view(house: HouseRoof, k: int, part: int, length: float,
                thickness: float) -> shapely.Geometry:
    """Плита плоской части на виде стены k: полоса карниз — карниз плюс толщина по участкам её
    стены, со свесом у края стены (плоской крыши в 2D прежде не было — дом был ниже на толщину)."""
    line = house.parts[part]
    bands = [shapely.box(s.x0 - (line.reach if s.x0 <= EPS else 0.0), line.eaves,
                         s.x1 + (line.reach if s.x1 >= length - EPS else 0.0),
                         line.eaves + thickness)
             for s in house.spans[k] if s.part == part]
    return shapely.union_all(bands) if bands else shapely.Polygon()


def _within_spans(shape: shapely.Geometry, house: HouseRoof, k: int, part: int
                  ) -> shapely.Geometry:
    """Кровля части на виде стены k — в пределах её участков стены, свес — только у края стены:
    у стыка с соседней частью кровли смыкаются, и свес одной не висит над другой засечкой. Часть,
    что идёт над соседом (`extensions`), и часть без участка на стене — без обрезки."""
    mine = [s for s in house.spans[k] if s.part == part]
    if not mine or any(e.part == part for e in house.extensions):
        return shape
    length, over = axis(house.corners, k)[2], house.parts[part].reach
    return shape.intersection(shapely.union_all([
        shapely.box(s.x0 - (over if s.x0 <= EPS else 0.0), -1.0,
                    s.x1 + (over if s.x1 >= length - EPS else 0.0), FAR) for s in mine]))


class Joint(NamedTuple):
    """Стена более высокой части над крышей нижней: наружная нормаль стены (в сторону нижней
    части), стена в объёме кусками (x, y плана, высота) и линия примыкания кровли к ней."""

    normal: Point
    walls: list[list[Point3]]
    seam: list[Point3]
    high: int  # номер более высокой части


def joints(house: HouseRoof) -> list[Joint]:
    """Примыкания: общая стена нижней и более высокой по карнизу частей — от нижней из двух кровель
    до верхней в каждой точке линии. Стена принадлежит той части, чья кровля выше; у разреза по
    ступени карниза (gf#422) кровля нижней по карнизу части может уйти выше верхней (щипец) —
    тогда это стена нижней части, и её примыкание идёт с обратной нормалью."""
    out = []
    through = {(e.part, e.into) for e in house.extensions}
    ranks = [_line_rank(p, j) for j, p in enumerate(house.parts)]
    for n, low in enumerate(house.parts):
        for h, high in ((h, p) for h, p in enumerate(house.parts) if _outranks(ranks[h], ranks[n])):
            shared = shapely.Polygon(low.corners).intersection(shapely.Polygon(high.corners))
            for seg in getattr(shared, "geoms", [shared]):
                if isinstance(seg, shapely.LineString) and seg.length > EPS:
                    # кровля нижней продолжена над верхней — её стенки на этой линии нет
                    out += [j for j in _joint(low, high, h, list(seg.coords), n)
                            if j.high != n or (n, h) not in through]
    return out


def _crossings(low: Roofline, high: Roofline, at, xs: list[float]) -> list[float]:
    """Где между соседними изломами xs кровля нижней части пересекает кровлю верхней."""
    found = set(xs)
    for x0, x1 in zip(xs, xs[1:], strict=False):
        gap0 = high.height(at(x0)) - low.height(at(x0))
        gap1 = high.height(at(x1)) - low.height(at(x1))
        if gap0 * gap1 < -EPS and abs(gap1 - gap0) > EPS:
            found.add(x0 + gap0 / (gap0 - gap1) * (x1 - x0))
    return sorted(found)


def _joint(low: Roofline, high: Roofline, number: int, ends: list[Point],
           low_number: int) -> list[Joint]:
    (x0, y0), (x1, y1) = ends[0], ends[-1]
    length = math.dist(ends[0], ends[-1])
    u = ((x1 - x0) / length, (y1 - y0) / length)

    def at(x: float) -> Point:
        return x0 + u[0] * x, y0 + u[1] * x

    xs = sorted(set(_breaks(low, at, 0.0, length)) | set(_breaks(high, at, 0.0, length)))
    xs = _crossings(low, high, at, xs)
    mid = at(length / 2)
    centre = shapely.Polygon(high.corners).centroid
    normal = (u[1], -u[0])  # от верхней части к нижней
    if (mid[0] - centre.x) * normal[0] + (mid[1] - centre.y) * normal[1] < 0:
        normal = (-normal[0], -normal[1])
    by_owner: dict[bool, tuple[list, list]] = {True: ([], []), False: ([], [])}
    for a, b in zip(xs, xs[1:], strict=False):
        c = (a + b) / 2
        higher = high.height(at(c)) >= low.height(at(c))  # кровля чья выше: стена той части
        lo = [min(low.height(at(x)), high.height(at(x))) for x in (a, b)]
        up = [max(low.height(at(x)), high.height(at(x))) for x in (a, b)]
        if max(up[0] - lo[0], up[1] - lo[1]) <= EPS:
            continue
        walls, seam = by_owner[higher]
        walls.append([(*at(a), lo[0]), (*at(b), lo[1]), (*at(b), up[1]), (*at(a), up[0])])
        seam += [(*at(a), lo[0]), (*at(b), lo[1])]
    return [Joint(normal if higher else (-normal[0], -normal[1]), walls, seam,
                  number if higher else low_number)
            for higher, (walls, seam) in by_owner.items() if walls]


def joint_view(house: HouseRoof, k: int) -> tuple[list[Polygon], list[list[Point]]]:
    """Примыкания на виде стены k: стена верхней части над крышей нижней (многоугольники) и линия
    примыкания; видны с той стороны, куда смотрит стена k, в пределах стены."""
    left, u, length = axis(house.corners, k)
    toward = (u[1], -u[0])
    window = shapely.box(0.0, -1.0, length, FAR)
    walls, seams = [], []
    for joint in joints(house):
        if joint.normal[0] * toward[0] + joint.normal[1] * toward[1] <= EPS:
            continue

        shape = shapely.union_all([shapely.Polygon([_on_view(p, left, u) for p in w]).buffer(0)
                                   for w in joint.walls]).intersection(window)
        walls += polygons(shape)
        line = shapely.LineString([_on_view(p, left, u) for p in joint.seam]).intersection(window)
        seams += [list(g.coords) for g in getattr(line, "geoms", [line])
                  if isinstance(g, shapely.LineString) and g.length > EPS]
    return walls, seams


# ——— Запретная зона под крышей соседней нижней части (gf#412) ———


def covered(house: HouseRoof, k: int) -> list[ForbiddenZone]:
    """Участки стены k высокой части, закрытые кровлей соседней более низкой части: кровля нижней
    части (с вывесом) стоит перед стеной — по x от её края до края, по высоте от самой низкой точки
    кровли над участком (кромка вывеса) до самой высокой (у стены, у ската). Окно там на виде
    срезано кровлей. Участок стены — наружный, то есть только вывес за торцом нижней части:
    стена под самой нижней частью внутренняя и в сторону не входит."""
    left, u, _ = axis(house.corners, k)
    toward = (u[1], -u[0])
    found: list[ForbiddenZone] = []
    for span in house.spans[k]:
        high = house.parts[span.part]
        strip = shapely.box(span.x0, EPS, span.x1, FAR)  # впереди стены: x вдоль стены, d наружу
        zones: list[ForbiddenZone] = []
        for q, line in enumerate(house.parts):
            if line.eaves >= high.eaves - EPS:
                continue
            for _, face in _part_faces(house, q):
                zones += _under(face, line, left, u, toward, strip)
        found += _joined(zones)
    return found


def _under(face: list[Point3], line: Roofline, left: Point, u: Point, toward: Point,
           strip: shapely.Geometry) -> list[ForbiddenZone]:
    """Часть ската face перед стеной, в полосе strip: зона по x и высоте кровли над ней."""
    at = projector(left, u, toward)
    piece = shapely.Polygon([at(p) for p in face]).buffer(0).intersection(strip)
    out = []
    for g in getattr(piece, "geoms", [piece]):
        if not isinstance(g, shapely.Polygon) or g.area <= EPS:
            continue
        heights = [line.height((left[0] + a * u[0] + d * toward[0],
                                left[1] + a * u[1] + d * toward[1])) for a, d in g.exterior.coords]
        x0, _, x1, _ = g.bounds
        out.append(ForbiddenZone(x0_m=x0, x1_m=x1, y0_m=min(heights), y1_m=max(heights)))
    return out


def _heights(a: ForbiddenZone, b: ForbiddenZone
             ) -> tuple[tuple[float, float], tuple[float, float]]:
    """Низ и верх двух зон под кровлей: высоты у них заданы — их ставит `_under`."""
    if a.y0_m is None or a.y1_m is None or b.y0_m is None or b.y1_m is None:
        raise ValueError("зона под кровлей без высоты: их ставит только `_under`")
    return (a.y0_m, b.y0_m), (a.y1_m, b.y1_m)


def _joined(zones: list[ForbiddenZone]) -> list[ForbiddenZone]:
    """Зоны, что пересекаются по x, — одной: рамка по x и высоте всех."""
    out: list[ForbiddenZone] = []
    for z in sorted(zones, key=lambda z: z.x0_m):
        if out and z.x0_m <= out[-1].x1_m + EPS:
            last = out[-1]
            low, high = _heights(last, z)
            out[-1] = ForbiddenZone(x0_m=last.x0_m, x1_m=max(last.x1_m, z.x1_m),
                                    y0_m=min(low), y1_m=max(high))
        else:
            out.append(z)
    return out


def with_covered(sheet: FacadeSheet) -> FacadeSheet:
    """Лист с запретными зонами под кровлей соседних нижних частей у стен (`covered`) — к зонам
    плана; прежние такие зоны заменяются. Дом без скатов или не из частей — как есть."""
    house = roofs(sheet)
    if house is None or len(house.parts) == 1:
        return sheet
    facades = []
    for k, f in enumerate(sheet.facades):
        plan = [z for z in f.side.forbidden if z.y0_m is None]
        facades.append(f.model_copy(update={"side": f.side.model_copy(update={
            "forbidden": [*plan, *covered(house, k)]})}))
    return sheet.model_copy(update={"facades": facades})


def _face_plane(face: list[Point3]) -> tuple[float, float, float] | None:
    """Плоскость грани ската z = a*x + b*y + c; вертикальная или вырожденная грань — None."""
    p0 = face[0]
    for i in range(1, len(face) - 1):
        p1, p2 = face[i], face[i + 1]
        v1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
        v2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
        nx = v1[1] * v2[2] - v1[2] * v2[1]
        ny = v1[2] * v2[0] - v1[0] * v2[2]
        nz = v1[0] * v2[1] - v1[1] * v2[0]
        if abs(nz) > EPS:
            d = -(nx * p0[0] + ny * p0[1] + nz * p0[2])
            return (-nx / nz, -ny / nz, -d / nz)
    return None


def _vertical_quad(a: Point, b: Point, za0: float, za1: float,
                   zb0: float, zb1: float) -> list[Point3]:
    """Вертикальный четырёхугольник (или треугольник при смыкании на одном краю) между скатами."""
    lo_a, hi_a = (za0, za1) if za0 <= za1 else (za1, za0)
    lo_b, hi_b = (zb0, zb1) if zb0 <= zb1 else (zb1, zb0)
    pts: list[Point3] = [(a[0], a[1], lo_a), (b[0], b[1], lo_b)]
    if hi_b - lo_b > 1e-4:
        pts.append((b[0], b[1], hi_b))
    if hi_a - lo_a > 1e-4:
        pts.append((a[0], a[1], hi_a))
    return pts if len(pts) >= 3 else []


def _iter_lines(geom: shapely.Geometry) -> list[shapely.LineString]:
    if geom.is_empty:
        return []
    if isinstance(geom, shapely.LineString):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, shapely.LineString)]


def _split_seam_piece(
    a_pt: Point, b_pt: Point, plane_i: tuple[float, float, float],
    plane_j: tuple[float, float, float],
) -> list[tuple[Point, Point, float, float, float, float]]:
    ai, bi, ci = plane_i
    aj, bj, cj = plane_j
    zi0, zj0 = ai * a_pt[0] + bi * a_pt[1] + ci, aj * a_pt[0] + bj * a_pt[1] + cj
    zi1, zj1 = ai * b_pt[0] + bi * b_pt[1] + ci, aj * b_pt[0] + bj * b_pt[1] + cj
    d0, d1 = zi0 - zj0, zi1 - zj1
    if max(abs(d0), abs(d1)) <= 0.05:
        return []
    if d0 * d1 < -1e-6:
        t = d0 / (d0 - d1)
        m_pt: Point = (a_pt[0] + t * (b_pt[0] - a_pt[0]), a_pt[1] + t * (b_pt[1] - a_pt[1]))
        zm = ai * m_pt[0] + bi * m_pt[1] + ci
        return [(a_pt, m_pt, zi0, zj0, zm, zm), (m_pt, b_pt, zm, zm, zi1, zj1)]
    return [(a_pt, b_pt, zi0, zj0, zi1, zj1)]


def _wall_buffer(wall: list[Point3]) -> tuple[shapely.Geometry, float]:
    xs = [pt[0] for pt in wall]
    ys = [pt[1] for pt in wall]
    zs = [pt[2] for pt in wall]
    return shapely.LineString([(min(xs), min(ys)), (max(xs), max(ys))]).buffer(0.12), max(zs)


def _pair_seam_walls(
    poly_i: shapely.Geometry, plane_i: tuple[float, float, float],
    poly_j: shapely.Geometry, plane_j: tuple[float, float, float],
    fp: shapely.Geometry, covered_walls: list[tuple[shapely.Geometry, float]],
) -> list[list[Point3]]:
    out: list[list[Point3]] = []
    for ln in _iter_lines(poly_i.boundary.intersection(poly_j.boundary)):
        for seg in _iter_lines(ln.intersection(fp)):
            coords = list(seg.coords)
            for p, q in zip(coords[:-1], coords[1:], strict=True):
                if math.hypot(q[0] - p[0], q[1] - p[1]) < 0.05:
                    continue
                pieces = _split_seam_piece((float(p[0]), float(p[1])), (float(q[0]), float(q[1])),
                                           plane_i, plane_j)
                for pa, pb, z0a, z0b, z1a, z1b in pieces:
                    mid = shapely.Point((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
                    z_top = max(z0a, z0b, z1a, z1b)
                    if any(buf.contains(mid) and zmax >= z_top - 0.12
                           for buf, zmax in covered_walls):
                        continue
                    quad = _vertical_quad(pa, pb, z0a, z0b, z1a, z1b)
                    if quad:
                        out.append(quad)
                        covered_walls.append(_wall_buffer(quad))
    return out


def seam_walls(faces: list[list[Point3]], corners: list[Point],
               existing: list[list[Point3]]) -> list[list[Point3]]:
    """Замыкающие вертикальные стенки по всем внутренним стыкам скатов разной высоты (gf#776):
    закрывают щели на многокрылых контурах (Z, H, каскад, вертушка, мансарда, односкатные),
    которые не покрыла `joints()`."""
    if len(faces) < 2 or len(corners) < 3:
        return []
    fp = shapely.make_valid(shapely.Polygon(corners)).buffer(0.05)
    planes = [
        (poly, plane)
        for face in faces if len(face) >= 3
        if (poly := shapely.make_valid(shapely.Polygon([(p[0], p[1]) for p in face]))).area > 1e-4
        and (plane := _face_plane(face)) is not None
    ]
    covered_walls = [_wall_buffer(w) for w in existing if len(w) >= 3]
    out: list[list[Point3]] = []
    for i, (poly_i, plane_i) in enumerate(planes):
        for poly_j, plane_j in planes[i + 1:]:
            out += _pair_seam_walls(poly_i, plane_i, poly_j, plane_j, fp, covered_walls)
    return out
