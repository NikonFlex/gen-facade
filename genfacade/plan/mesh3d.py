"""Шаг 2 для 3D-модели дома: OBJ → Plan (gf#393, `plan-input`).

Егор 09.11: на входе не только SVG-план, а готовая 3D-модель дома. Здесь с неё снимается то же,
что препроцессор снимает с плана GenPlan: наружный контур, стороны и длина каждой, высота
карниза. Проёмы меша не читаются: шаг 2 принимает их из плана, а окна/двери в компонентах `o` —
отдельная задача. Контур — объединение проекций вертикальных граней на горизонтальную плоскость:
грани стен образуют замкнутые петли, `polygonize` даёт помещения, их объединение — пятно дома.
Дальше контур выпрямляется как контур плана (`outline.straighten`): ступеньки в стену — не сторона.

Оси: OBJ бывает Y-вверх (BuildingNet) и Z-вверх (Blender, Three.js) — `Up.AUTO` берёт вертикалью
ось, под которой горизонтальных граней (пол, крыша) больше по площади; высокий дом — `Up.Y`/`Up.Z`
руками. Контур должен быть осевым: повёрнутый дом — отказ (PlanError), а не молча кривой план.
Платные модели не нужны: только NumPy и Shapely.
"""

import math
from enum import StrEnum
from pathlib import Path
from typing import NamedTuple

import numpy
import shapely
from shapely import ops

from genfacade.datasets.buildingnet import mesh
from genfacade.plan import wings
from genfacade.plan.genplan_svg import PlanError
from genfacade.plan.outline import straighten
from genfacade.schema import EPS, Plan, Point, Side, Source, signed_area

FLAT_COS = 0.2     # |косинус| нормали с вертикалью: до него грань вертикальная — стена
JOG_M = 0.25       # ступенька контура уже этого — та же стена, а не новая сторона
SNAP = 6           # знаков после запятой, до которых округляются углы контура, метры


class Up(StrEnum):
    """Какая ось OBJ смотрит вверх."""

    AUTO = "auto"
    Y = "y"
    Z = "z"


class Mesh(NamedTuple):
    """Меш дома: вершины (n × 3), треугольники (m × 3) и ось вверх."""

    vertices: numpy.ndarray
    triangles: numpy.ndarray
    up: Up


def load(path: Path, up: Up = Up.AUTO) -> Mesh:
    """OBJ → вершины, треугольники и вертикаль; ось вверх — явная или та, что даёт план."""
    vertices, groups = mesh.parse(path)
    triangles = numpy.vstack(list(groups.values())) if groups else numpy.empty((0, 3), dtype=int)
    if len(triangles) == 0:
        raise PlanError(f"в меше {path.name} нет ни одной грани")
    axis = up if up is not Up.AUTO else _detect(vertices, triangles)
    return Mesh(vertices, triangles, axis)


def mesh_to_plan(obj_path: Path, up: Up = Up.AUTO) -> tuple[Plan, float]:
    """Меш дома → план со сторонами (метры, y вверх) и высота карниза.

    Сторона 0 — сторона входа: самая длинная, как у передней стены дома. Вход на ней отмечен
    (`has_entrance`), проёмов нет — их место занимает модель шага 4.
    """
    return plan_from_mesh(load(obj_path, up))


def plan_from_mesh(house: Mesh) -> tuple[Plan, float]:
    """Уже прочитанный меш → план и высота карниза (без повторного разбора файла)."""
    i_along, i_across, i_up = axes(house.up)
    eaves = _eaves(house, (i_along, i_across, i_up))
    ring = _ring(house, (i_along, i_across, i_up))
    return _plan(ring), eaves


def floor_count(eaves_m: float, floor_height_m: float) -> int:
    """Этажей по высоте карниза: дом на столько полных этажей, ближайшее целое, не меньше одного."""
    return max(1, round(eaves_m / floor_height_m))


def _detect(vertices: numpy.ndarray, triangles: numpy.ndarray) -> Up:
    """Вертикаль меша — та, при которой горизонтальных граней (пол, крыша) больше по площади.

    Дом ниже, чем широк, и ось видна по AABB, но у щипцовой крыши конёк поднимает высоту выше
    глубины — сравнение промахивается. Пол и крыша под настоящей вертикалью — самые большие
    горизонтальные грани; под чужой осью горизонтальными становятся стены, их площадь меньше.
    Ничья — Y, соглашение BuildingNet. Кандидат без замкнутого осевого контура не годится.
    """
    house = Mesh(vertices, triangles, Up.AUTO)
    found = {}
    for candidate in (Up.Y, Up.Z):
        try:
            _ring(house, axes(candidate))
        except PlanError:
            continue
        found[candidate] = _horizontal_area(house, axes(candidate))
    if not found:
        raise PlanError("вертикаль меша не определить: ни Y, ни Z не дают замкнутый осевой "
                        "контур; укажите up явно")
    return max(found, key=lambda candidate: (found[candidate], candidate is Up.Y))


def _horizontal_area(house: Mesh, axes: tuple[int, int, int]) -> float:
    """Площадь горизонтальных граней: пол, перекрытия, скаты — под своей вертикалью их больше."""
    size, cosine = _vertical_cosines(house, axes[2])
    return float((size / 2)[(size > EPS) & (cosine >= FLAT_COS)].sum())


def axes(up: Up) -> tuple[int, int, int]:
    """Номера координат OBJ: x плана, y плана, вертикаль."""
    return (0, 2, 1) if up is Up.Y else (0, 1, 2)


def _normals(house: Mesh) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Нормаль каждого треугольника и удвоенная площадь — её длина (векторное произведение)."""
    corners = house.vertices[house.triangles]
    normal = numpy.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    return normal, numpy.linalg.norm(normal, axis=1)


def _vertical_cosines(house: Mesh, i_up: int) -> tuple[numpy.ndarray, numpy.ndarray]:
    """Удвоенная площадь треугольника и |косинус| его нормали с вертикалью."""
    normal, size = _normals(house)
    with numpy.errstate(invalid="ignore", divide="ignore"):
        cosine = numpy.abs(normal[:, i_up] / size)
    return size, cosine


def _is_wall(house: Mesh, axes: tuple[int, int, int]) -> numpy.ndarray:
    """Треугольник — вертикальная грань: его нормаль почти перпендикулярна вертикали."""
    size, cosine = _vertical_cosines(house, axes[2])
    return (size > EPS) & (cosine < FLAT_COS)


def _wall_faces(house: Mesh, axes: tuple[int, int, int]) -> numpy.ndarray:
    """Вершины треугольников вертикальных граней; стен нет — отказ плана, а не пустой контур."""
    walls = house.vertices[house.triangles[_is_wall(house, axes)]]
    if len(walls) == 0:
        raise PlanError("в меше нет вертикальных граней: нечего принять за стены")
    return walls


def _eaves(house: Mesh, axes: tuple[int, int, int]) -> float:
    """Высота карниза — самый длинный верхний горизонтальный край вертикальных граней.

    Верх стены и основание щипца горизонтальны, диагонали щипца — нет; верхний край крыши
    (конёк) лежит уже на гранях скатов, а не стен, поэтому за карниз не сходит.
    """
    walls = _wall_faces(house, axes)
    levels: dict[float, float] = {}
    for triangle in walls:
        found = _top_edge(triangle, axes)
        if found is not None:
            level, length = found
            levels[level] = levels.get(level, 0.0) + length
    if not levels:
        return float(numpy.round(walls[:, :, axes[2]].max(), SNAP))
    level = max(levels, key=lambda value: (levels[value], value))
    return float(numpy.round(level, SNAP))


def _top_edge(triangle: numpy.ndarray, axes: tuple[int, int, int]) -> tuple[float, float] | None:
    """Самый высокий горизонтальный край треугольника и его длина в плане; нет такого — None."""
    i_along, i_across, i_up = axes
    top = None
    for a, b in ((0, 1), (1, 2), (2, 0)):
        if abs(triangle[a, i_up] - triangle[b, i_up]) > EPS:
            continue
        level = float(triangle[a, i_up])
        length = math.hypot(triangle[b, i_along] - triangle[a, i_along],
                            triangle[b, i_across] - triangle[a, i_across])
        if top is None or level > top[0]:
            top = (level, length)
    return top


def _ring(house: Mesh, axes: tuple[int, int, int]) -> list[Point]:
    """Наружный контур плана по часовой: петли вертикальных граней → пятно дома → выпрямление."""
    i_along, i_across, _ = axes
    lines = [shapely.LineString(triangle[:, (i_along, i_across)])
             for triangle in _wall_faces(house, axes)]
    shape = _footprint(ops.polygonize([shapely.unary_union(lines)]))
    ring = straighten([(round(x, SNAP), round(y, SNAP)) for x, y in shape.exterior.coords[:-1]],
                      JOG_M)
    if signed_area(ring) > 0:
        ring.reverse()
    if not _orthogonal(ring):
        raise PlanError("контур меша не ортогонален: дом повёрнут или стены не по осям")
    return ring


def _footprint(faces: list[shapely.Polygon]) -> shapely.Polygon:
    """Пятно дома из петель стен: комнаты делят стену линией, их объединение — контур дома."""
    if not faces:
        raise PlanError("вертикальные грани не образуют замкнутого контура: стен нет")
    shape = shapely.unary_union(faces)
    if isinstance(shape, shapely.MultiPolygon):  # отдельная постройка на участке — не дом
        shape = max(shape.geoms, key=lambda part: part.area)
    if not shape.is_valid or shape.area <= EPS:
        raise PlanError("контур меша вырожден: пятно дома пустое")
    return shape


def _orthogonal(ring: list[Point]) -> bool:
    """Каждая сторона параллельна оси: план шага 2 строит стороны только по осям."""
    return all(abs(a[0] - b[0]) <= EPS or abs(a[1] - b[1]) <= EPS
               for a, b in zip(ring, ring[1:] + ring[:1], strict=True))


def _plan(ring: list[Point]) -> Plan:
    """Plan из контура: стороны от стороны входа, крылья непрямоугольного контура."""
    start = max(range(len(ring)), key=lambda k: math.dist(ring[k], ring[(k + 1) % len(ring)]))
    ring = ring[start:] + ring[:start]
    return Plan(
        walls=[],  # у меша нет прямоугольников стен плана: контур и стороны — из граней
        outline=ring,
        wings=wings.wings(ring),
        openings=[],  # проёмов меша шаг 2 не читает: окна ставит модель шага 4
        sides=_sides(ring),
        scale_m_per_px=1.0,  # координаты меша уже в метрах; поле формата — для источников в px
        source=Source.BUILDINGNET,  # 3D-модель — вход BuildingNet (gf#393)
    )


def _sides(ring: list[Point]) -> list[Side]:
    """Стороны по обходу по часовой; сторона 0 — вход (самая длинная)."""
    sides = []
    for i, (start, end) in enumerate(zip(ring, ring[1:] + ring[:1], strict=True)):
        length = math.dist(start, end)
        direction = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
        sides.append(Side(
            index=i,
            length_m=length,
            orientation=(float(round(-direction[1])), float(round(direction[0]))),
            has_entrance=i == 0,
        ))
    return sides
