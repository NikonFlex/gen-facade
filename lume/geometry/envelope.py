"""Прямоугольные крылья. Локальный X вдоль конька, Y поперёк, Z от карниза."""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from enum import StrEnum
from itertools import pairwise

import shapely
from pydantic import Field, model_validator

from lume.contracts import RoofKind, WingSpec
from lume.geometry.terrain import MM, GeometryModel, TerrainProfile, WallAxis

type XYZ = tuple[float, float, float]
type Vertex = tuple[int, int, int]
type Polygon = tuple[XYZ, ...]
type Face = tuple[Vertex, ...]
type Section = tuple[tuple[float, float], ...]
ATTIC_RISE_MM = 2000


class RoofOptions(GeometryModel):
    kind: RoofKind = RoofKind.GABLE
    pitch_deg: float | None = Field(default=None, ge=0, lt=90)
    upper_pitch_deg: float = Field(default=20, gt=0, lt=90)
    break_fraction: float = Field(default=0.45, gt=0, lt=1)
    hip_fraction: float = Field(default=0.4, gt=0, lt=1)
    overhang_m: float = Field(default=0.4, ge=0)
    fascia_m: float = Field(default=0.15, ge=0.001)

    @property
    def slope(self) -> float:
        if self.pitch_deg is None:
            raise ValueError("Для построения сечения требуется уклон ската")
        return math.tan(math.radians(self.pitch_deg))

    @model_validator(mode="after")
    def _check_slopes(self) -> RoofOptions:
        minimum = self.upper_pitch_deg if self.kind is RoofKind.MANSARD else 0
        if (
            self.kind is not RoofKind.FLAT
            and self.pitch_deg is not None
            and self.pitch_deg <= minimum
        ):
            raise ValueError(f"Уклон нижнего ската должен быть больше {minimum}°")
        return self


# Уклон основных скатов по порядку профилей в реестре. У Prairie и вилл
# силуэт пологий, у барнхауса и фахверка высокий.
_PITCH = (
    18,
    15,
    21,
    38,
    31,
    33,
    29,
    25,
    39,
    36,
    29,
    30,
    27,
    24,
    37,
    32,
    34,
    36,
    23,
    16,
    20,
    26,
    22,
    19,
)


def profile_roof(roof: RoofOptions, span: float, style: int, attic: bool) -> RoofOptions:
    """Общий уклон крыльев выбираем по главному пролёту до раскроя ендов."""
    if roof.kind is RoofKind.FLAT or roof.pitch_deg is not None:
        return roof
    angle = _PITCH[style - 1]
    if roof.kind is RoofKind.SHED:
        # Полный пролёт. При мансарде на высокой стороне нужно место под окно.
        rise = 2.45 if attic else min(1.6, span * math.tan(math.radians(8)))
        return roof.model_copy(update={"pitch_deg": math.degrees(math.atan(rise / span))})

    minimum = 0.0
    if attic:
        minimum = 2.85 if roof.kind is RoofKind.HALF_HIP else 2.4
    if roof.kind is RoofKind.MANSARD:
        angle = 42 + angle / 5
    elif roof.kind is RoofKind.HIP:
        angle = min(30, angle)
    candidate = roof.model_copy(update={"pitch_deg": angle})
    rise = max(z for _, z in _section(span, candidate, 0))
    scale = min(3.5, max(minimum, rise)) / rise

    def scaled(degrees: float) -> float:
        return math.degrees(math.atan(scale * math.tan(math.radians(degrees))))

    # У ломаного ската масштабируем обе части, сохраняя излом.
    return candidate.model_copy(
        update={
            "pitch_deg": scaled(angle),
            "upper_pitch_deg": scaled(roof.upper_pitch_deg),
        }
    )


class SurfaceKind(StrEnum):
    WALL = "wall"
    GABLE = "gable"
    ROOF = "roof"
    EAVE = "eave"


class Surface(GeometryModel):
    element_id: str
    wing_id: str
    wall_id: str | None = None
    kind: SurfaceKind
    vertices_mm: tuple[Vertex, ...] = Field(min_length=3)


class WingRoof(GeometryModel):
    wing_id: str
    kind: RoofKind
    rise_mm: int
    has_attic: bool


class _Box(GeometryModel):
    wing: WingSpec
    ux: float
    uy: float
    x0: float
    y0: float
    length: float
    span: float = Field(ge=0.001)

    def vertex(self, point: XYZ) -> Vertex:
        x, y, z = point
        u, v = self.x0 + x, self.y0 + y
        return (
            round((self.ux * u - self.uy * v) * MM),
            round((self.uy * u + self.ux * v) * MM),
            round((self.wing.eave_height_m + z) * MM),
        )


def _bounds(wing: WingSpec, axes: Sequence[WallAxis]) -> _Box:
    reference = max(axes, key=lambda a: abs(a.dx))
    ux, uy = reference.dx, reference.dy
    points = [p for a in axes for p in (a.wall.start, a.wall.end)]
    x = [ux * p.x + uy * p.y for p in points]
    y = [ux * p.y - uy * p.x for p in points]
    if max(y) - min(y) > max(x) - min(x):
        ux, uy, x, y = -uy, ux, y, [-v for v in x]
    return _Box(
        wing=wing,
        ux=ux,
        uy=uy,
        x0=min(x),
        y0=min(y),
        length=max(x) - min(x),
        span=max(y) - min(y),
    )


def _section(span: float, roof: RoofOptions, extra: float) -> Section:
    """Сечение по Y. Для фронтона extra=0, для кровли скаты продлены за стену."""
    if roof.kind is RoofKind.FLAT:
        return ((-extra, 0), (span + extra, 0))
    slope = roof.slope
    half = span / 2
    low = (-extra, -extra * slope)
    high = (span + extra, low[1])
    if roof.kind is RoofKind.SHED:
        return (low, (high[0], high[0] * slope))
    if roof.kind is RoofKind.MANSARD:
        bend = half * roof.break_fraction
        top = bend * slope + (half - bend) * math.tan(math.radians(roof.upper_pitch_deg))
        return (low, (bend, bend * slope), (half, top), (span - bend, bend * slope), high)
    return (low, (half, half * slope), high)


def _gable_faces(box: _Box, roof: RoofOptions, section: Section) -> Iterator[Polygon]:
    if roof.kind in (RoofKind.HIP, RoofKind.FLAT):
        return
    if roof.kind is RoofKind.HALF_HIP:
        half, rise = section[1]
        cut = 1 - roof.hip_fraction
        a, h = half * cut, rise * cut
        section = (section[0], (a, h), (box.span - a, h), section[-1])
    if roof.kind is RoofKind.SHED:
        y, z = section[-1]
        section = (*section, (y, 0))
        yield ((0, y, 0), (0, y, z), (box.length, y, z), (box.length, y, 0))
    for x in (0.0, box.length):
        yield tuple((x, y, z) for y, z in section)


def _hip_panels(box: _Box, roof: RoofOptions, section: Section) -> Iterator[Polygon]:
    """Плоскость торцевого ската пересекает боковые вдоль двух диагоналей."""
    half, rise = section[1]
    inset = half * roof.hip_fraction if roof.kind is RoofKind.HALF_HIP else half
    outside = -roof.overhang_m
    start = half - inset + outside
    height = rise * start / half
    left, right = (inset, half, rise), (box.length - inset, half, rise)
    for x, tip in ((outside, left), (box.length - outside, right)):
        yield ((x, start, height), tip, (x, box.span - start, height))
    for (y, z), edge in ((section[0], start), (section[-1], box.span - start)):
        end = box.length - outside
        yield (
            (outside, y, z),
            (end, y, z),
            (end, edge, height),
            right,
            left,
            (outside, edge, height),
        )


def _panels(box: _Box, roof: RoofOptions) -> Iterator[Polygon]:
    section = _section(box.span, roof, roof.overhang_m)
    if roof.kind in (RoofKind.HIP, RoofKind.HALF_HIP):
        yield from _hip_panels(box, roof, section)
        return
    start, end = -roof.overhang_m, box.length + roof.overhang_m
    for (y, z), (v, h) in zip(section[:-1], section[1:], strict=True):
        yield ((start, y, z), (end, y, z), (end, v, h), (start, v, h))


def _fascias(panels: Sequence[Face], depth: int) -> Iterator[Face]:
    """Лобовая доска только на свободных рёбрах, без перемычек под коньком."""
    border: set[tuple[Vertex, Vertex]] = set()
    for panel in panels:
        for a, b in zip(panel, (*panel[1:], panel[0]), strict=True):
            border.symmetric_difference_update([(min(a, b), max(a, b))])
    for a, b in sorted(border):
        yield (a, b, (b[0], b[1], b[2] - depth), (a[0], a[1], a[2] - depth))


def _skin(box: _Box, roof: RoofOptions, section: Section) -> Iterator[tuple[SurfaceKind, Face]]:
    def vertices(panel: Polygon) -> Face:
        return tuple(dict.fromkeys(box.vertex(p) for p in panel))

    panels = [vertices(panel) for panel in _panels(box, roof)]
    for face in panels:
        yield SurfaceKind.ROOF, face
    for end in _gable_faces(box, roof, section):
        yield SurfaceKind.GABLE, vertices(end)
    for edge in _fascias(panels, round(roof.fascia_m * MM)):
        yield SurfaceKind.EAVE, edge


def roof_shell(
    wing: WingSpec, axes: Sequence[WallAxis], roof: RoofOptions, attic_requested: bool
) -> tuple[WingRoof, list[Surface]]:
    box = _bounds(wing, axes)
    section = _section(box.span, roof, 0)
    rise = round(MM * max(h for _, h in section))
    summary = WingRoof(
        wing_id=wing.wing_id,
        kind=roof.kind,
        rise_mm=rise,
        has_attic=attic_requested and wing.has_attic and rise >= ATTIC_RISE_MM,
    )
    faces = [
        Surface(
            element_id=f"roof:{wing.wing_id}:{i}",
            wing_id=wing.wing_id,
            kind=kind,
            vertices_mm=panel,
        )
        for i, (kind, panel) in enumerate(_skin(box, roof, section))
    ]
    return summary, faces


def wall_shell(axis: WallAxis, profile: TerrainProfile, level: float, eave: float) -> Surface:
    def vertex(s: float, height: float) -> Vertex:
        x, y = axis.xy(s)
        return round(x * MM), round(y * MM), round(height * MM)

    bottom = [vertex(s, z - level) for s, z in profile.knots]
    top = [vertex(axis.length, eave), vertex(0, eave)]
    return Surface(
        element_id=f"wall:{profile.wall_id}",
        wing_id=axis.wall.wing_id,
        wall_id=profile.wall_id,
        kind=SurfaceKind.WALL,
        vertices_mm=tuple(dict.fromkeys([*bottom, *top])),
    )


def cross_box(wing: WingSpec, axes: Sequence[WallAxis]) -> _Box:
    """У северного крыла конёк перпендикулярен основному даже на коротком эркере."""
    points = [p for a in axes for p in (a.wall.start, a.wall.end)]
    x = [p.x for p in points]
    y = [p.y for p in points]
    return _Box(
        wing=wing, ux=0, uy=1, x0=min(y), y0=-max(x), length=max(y) - min(y), span=max(x) - min(x)
    )


def _valley(box: _Box, main: _Box, roof: RoofOptions) -> Polygon:
    """Ломаная равенства высот. Узлы на изломах обоих мансардных скатов."""
    section = _section(box.span, roof, roof.overhang_m)
    parent = _section(main.span, roof, roof.overhang_m)
    # При пересечении верхней панели с переломом основного ската
    # добавляем в ендову две точки на высоте перелома.
    levels = set(section)
    for (x, z), (u, v) in pairwise(section):
        for _, h in parent[1 : len(parent) // 2]:
            if min(z, v) < h < max(z, v):
                levels.add((x + (u - x) * (h - z) / (v - z), h))
    result = []
    for y, h in sorted(levels):
        (a, z), (b, v) = next((a, b) for a, b in pairwise(parent) if a[1] <= h <= b[1])
        inset = a + (b - a) * (h - z) / (v - z)
        result.append((-inset, y, h))
    return tuple(result)


def _joint(box: _Box, main: _Box, roof: RoofOptions) -> Polygon:
    low = box.wing.eave_height_m < main.wing.eave_height_m
    if low or roof.kind in (RoofKind.FLAT, RoofKind.SHED):
        offset = 0 if low else roof.overhang_m
        if roof.kind is RoofKind.SHED:
            height = box.length * 0.25 if low else _section(main.span, roof, offset)[-1][1]
            return (
                (offset, -roof.overhang_m, height),
                (offset, box.span + roof.overhang_m, height),
            )
        return tuple((offset, y, h) for y, h in _section(box.span, roof, roof.overhang_m))
    return _valley(box, main, roof)


def _shed_height(box: _Box, roof: RoofOptions, joint: Polygon, x: float) -> float:
    # На коротком выступе поднимаем дальний карниз, сохраняя общую
    # кромку с главным скатом. Уклон обратного ската не круче 1:2.
    start, _, height = joint[0]
    run = box.length + roof.overhang_m - start
    return height - min(0.5, height / run) * (x - start)


def _panels_to_joint(box: _Box, joint: Polygon, roof: RoofOptions) -> Iterator[Face]:
    end = box.length + roof.overhang_m
    for a, b in pairwise(joint):

        def tip(point: XYZ) -> Vertex:
            h = _shed_height(box, roof, joint, end) if roof.kind is RoofKind.SHED else point[2]
            return box.vertex((end, point[1], h))

        yield box.vertex(a), box.vertex(b), tip(b), tip(a)


def _end_faces(box: _Box, roof: RoofOptions, joint: Polygon) -> Iterator[Face]:
    if roof.kind is RoofKind.FLAT:
        return
    if roof.kind is RoofKind.SHED:
        start, _, h = joint[0]
        near = h - start * roof.slope
        far = _shed_height(box, roof, joint, box.length)
        for y in (0.0, box.span):
            profile = [(0, y, 0), (0, y, near)]
            if 0 < start < box.length:
                profile.append((start, y, h))
            profile.extend(((box.length, y, far), (box.length, y, 0)))
            yield tuple(dict.fromkeys(box.vertex(p) for p in profile))
        if far >= 1 / MM:
            yield tuple(
                box.vertex((box.length, y, z))
                for y, z in ((0, 0), (0, far), (box.span, far), (box.span, 0))
            )
        return
    yield tuple(box.vertex((box.length, y, z)) for y, z in _section(box.span, roof, 0))


def _surface(box: _Box, kind: SurfaceKind, face: Face, index: int) -> Surface:
    name = box.wing.wing_id
    return Surface(element_id=f"joint:{name}:{index}", wing_id=name, kind=kind, vertices_mm=face)


def _cross_faces(box: _Box, joint: Polygon, roof: RoofOptions) -> list[Surface]:
    panels = list(_panels_to_joint(box, joint, roof))
    result = [_surface(box, SurfaceKind.ROOF, p, i) for i, p in enumerate(panels)]
    for face in _end_faces(box, roof, joint):
        result.append(_surface(box, SurfaceKind.GABLE, face, len(result)))
    seam = {box.vertex(p) for p in joint}
    for edge in _fascias(panels, round(roof.fascia_m * MM)):
        if not seam.issuperset(edge[:2]):
            result.append(_surface(box, SurfaceKind.EAVE, edge, len(result)))
    return result


def _project(face: Face, x: float, y: float) -> Vertex:
    """Высота выпуклой панели по трём неколлинеарным вершинам."""
    u, v, w = face[0]

    def determinant(pair: tuple[Vertex, Vertex]) -> int:
        (a, b, _), (d, e, _) = pair
        return (a - u) * (e - v) - (b - v) * (d - u)

    pair = max(pairwise(face[1:]), key=lambda p: abs(determinant(p)))
    (a, b, c), (d, e, f) = pair
    det = determinant(pair)
    s = ((x - u) * (e - v) - (y - v) * (d - u)) / det
    t = ((a - u) * (y - v) - (b - v) * (x - u)) / det
    return round(x), round(y), round(w + s * (c - w) + t * (f - w))


def _trim(panel: Surface, cut: shapely.Geometry) -> Iterator[Surface]:
    face = panel.vertices_mm
    outline = shapely.Polygon([(x, y) for x, y, _ in face])
    if not outline.intersects(cut):
        yield panel
        return
    rest = shapely.difference(outline, cut, grid_size=1)
    triangles = shapely.constrained_delaunay_triangles(rest)
    for i, part in enumerate(triangles.geoms):
        vertices = tuple(_project(face, x, y) for x, y in list(part.exterior.coords)[:-1])
        yield panel.model_copy(
            update={"vertices_mm": vertices, "element_id": f"{panel.element_id}:{i}"}
        )


def _trim_eave(panel: Surface, cut: shapely.Geometry) -> Iterator[Surface]:
    a, b, c, d = panel.vertices_mm
    line = shapely.LineString([a[:2], b[:2]])
    for i, part in enumerate(shapely.get_parts(line.difference(cut))):
        (x, y), (u, v) = part.coords
        face = (
            (round(x), round(y), a[2]),
            (round(u), round(v), b[2]),
            (round(u), round(v), c[2]),
            (round(x), round(y), d[2]),
        )
        yield panel.model_copy(
            update={"vertices_mm": face, "element_id": f"{panel.element_id}:{i}"}
        )


def joined_roofs(
    main: _Box, branches: Sequence[_Box], roof: RoofOptions, faces: list[Surface]
) -> list[Surface]:
    result = []
    cuts = []
    for box in branches:
        joint = _joint(box, main, roof)
        result.extend(_cross_faces(box, joint, roof))
        if box.wing.eave_height_m == main.wing.eave_height_m:
            points = [box.vertex(p)[:2] for p in joint]
            far = round((box.x0 + box.length + roof.overhang_m) * MM)
            cuts.append(shapely.Polygon([*points, (points[-1][0], far), (points[0][0], far)]))
    cut = shapely.union_all(cuts)
    for panel in faces:
        if panel.wing_id != main.wing.wing_id:
            continue
        if panel.kind is SurfaceKind.ROOF:
            result.extend(_trim(panel, cut))
        elif panel.kind is SurfaceKind.EAVE and panel.vertices_mm[0][1] == panel.vertices_mm[1][1]:
            result.extend(_trim_eave(panel, cut))
        else:
            result.append(panel)
    return result
