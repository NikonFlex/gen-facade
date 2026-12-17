"""Descriptive context, independent of generator labels and model weights."""

from itertools import pairwise

from shapely import LineString, Polygon, box, union_all
from shapely.affinity import translate
from shapely.geometry.base import BaseGeometry

from .core import Check, Context, Issue, Outcome, Status, Wall

# строим.дом.рф, 4088 public project cards, local snapshot counted on 2026-12-17.
# https://github.com/NikonFlex/gen-facade/blob/fe5e6da8947399e60ed5e2540ade5c262d244183/tools/style_probe.py
# Count payload.realization (architecturalStyle, roofType, facadeMaterial)
# grouped by STYLE_MAP, ROOF_TYPE_MAP, FACADE_MAP. 18 unclassified styles excluded.
# Rows follow _ROOFS, columns follow _WALLS, last column = unmapped wall (10).
_ROOFS = ("flat", "shed", "gable", "hip")
_WALLS = ("wood", "stone", "siding", "brick", "metal", "plaster")
_CATALOG = {
    "barnhouse": (
        (2, 0, 0, 0, 0, 0, 0),
        (1, 0, 1, 0, 0, 0, 0),
        (234, 0, 21, 3, 150, 12, 2),
        (1, 0, 1, 0, 0, 0, 0),
    ),
    "chalet": (
        (0, 0, 0, 0, 0, 1, 0),
        (0, 0, 0, 0, 0, 0, 0),
        (18, 1, 6, 8, 1, 13, 0),
        (1, 0, 0, 5, 0, 3, 0),
    ),
    "classic": (
        (1, 0, 1, 7, 0, 21, 0),
        (7, 0, 1, 1, 2, 15, 0),
        (479, 16, 169, 337, 16, 448, 4),
        (42, 23, 43, 888, 1, 471, 4),
    ),
    "modern": (
        (24, 5, 0, 15, 1, 63, 0),
        (11, 0, 0, 1, 1, 15, 0),
        (6, 2, 5, 2, 0, 24, 0),
        (2, 3, 1, 13, 0, 18, 0),
    ),
    "russian": (
        (0, 0, 0, 0, 0, 0, 0),
        (1, 0, 0, 0, 0, 0, 0),
        (15, 0, 4, 7, 0, 12, 0),
        (4, 0, 1, 18, 0, 6, 0),
    ),
    "scandinavian": (
        (7, 0, 2, 1, 1, 4, 0),
        (6, 0, 0, 0, 0, 1, 0),
        (169, 2, 30, 26, 1, 37, 0),
        (3, 0, 3, 5, 0, 10, 0),
    ),
}
_FAMILIES = {
    "wood": {
        "wood",
        "log",
        "blockhouse",
        "imitation_timber",
        "board_batten",
        "board_batten_narrow",
    },
    "brick": {"brick", "brick_1_5", "brick_long", "clinker"},
    "stone": {"stone", "ashlar"},
    "plaster": {"plaster"},
    "siding": {"siding", "siding_narrow", "siding_wide", "siding_dutch"},
    "metal": {"metal", "profiled_sheet", "metal_roof"},
}


def _unknown(message: str) -> Outcome:
    return Outcome(Status.UNKNOWN, issues=(Issue(message),))


def _frequency(context: Context, *, joint: bool = False) -> Outcome:
    style, roof = context.task.style, context.house.roof
    if style not in _CATALOG or roof not in _ROOFS:
        return _unknown("Нужны стиль задания и тип крыши из справочника каталога.")
    group = _CATALOG[style]
    row = group[_ROOFS.index(roof)]
    count, total = sum(row), sum(map(sum, group))
    if joint:
        materials = {
            z.material for w in context.house.walls for z in w.zones or [] if z.role == "main"
        }
        family = next((name for name, kinds in _FAMILIES.items() if materials <= kinds), None)
        if not materials or not family:
            return _unknown("Нужна одна известная группа основной отделки (main).")
        count = row[_WALLS.index(family)]
        total = sum(sum(values[:-1]) for values in group)
    return Outcome(
        Status.INFO,
        count / total,
        (Issue(f"строим.дом.рф, стиль {style}, совпадений {count} из {total}."),),
    )


def _pitch(context: Context) -> Outcome:
    pitch = context.house.pitch
    if pitch is None:
        return _unknown("Нет уклона крыши.")
    if not 0 <= pitch < 90:
        return Outcome(Status.FAIL, pitch, (Issue("Уклон вне диапазона [0°, 90°)."),))
    return Outcome(Status.INFO, pitch)


def _color_count(context: Context) -> Outcome:
    house = context.house
    colors = [house.roof_color, *house.palette.values()]
    for wall in house.walls:
        colors.extend(zone.color for zone in wall.zones or [])
        colors.extend(element.color for element in wall.elements or [])
    count = len({color.lower() for color in colors if color})
    return Outcome(Status.INFO, count) if count else _unknown("Нет данных о цвете.")


def _luminance(color: str) -> float:
    # Linear sRGB relative luminance, https://www.w3.org/TR/WCAG22/#dfn-relative-luminance
    def linear(channel: int) -> float:
        value = channel / 255
        return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

    r, g, b = map(linear, bytes.fromhex(color[1:]))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(context: Context) -> Outcome:
    house = context.house
    roof = house.roof_color or house.palette.get("roof")
    colors = {
        zone.color.lower()
        for wall in house.walls
        for zone in wall.zones or []
        if zone.role == "main" and zone.color
    }
    if not colors and "main" in house.palette:
        colors.add(house.palette["main"])
    if not roof or not colors:
        return _unknown("Нужны цвета крыши и основной отделки.")
    y = _luminance(roof) + 0.05
    ratios = [(_luminance(color) + 0.05) / y for color in colors]
    return Outcome(Status.INFO, min(max(ratio, 1 / ratio) for ratio in ratios))


def _shape(wall: Wall) -> Polygon:
    if wall.outline is None:
        return box(0, 0, wall.width, wall.height)
    return Polygon(wall.outline)


def _uncertain_top(wall, polygon):
    x, y, end, top = polygon.bounds
    return (
        not wall.outline_complete and x >= 0 and y >= 0 and end <= wall.width and top > wall.height
    )


def _inspect_zones(wall, shape, failures, missing):
    for index, zone in enumerate(wall.zones):
        polygon = Polygon(zone.polygon)
        if not polygon.is_valid:
            failures.append(Issue(f"Зона {index}: некорректный полигон.", wall.id))
        elif polygon.difference(shape).area > 1e-9 * shape.area:
            if _uncertain_top(wall, polygon):
                missing.append(Issue(f"Зона {index}: неизвестна граница фронтона.", wall.id))
            else:
                failures.append(Issue(f"Зона {index} выходит за контур стены.", wall.id))


def _zone_geometry(context: Context) -> Outcome:
    failures, missing = [], []
    for wall in context.house.walls:
        shape = _shape(wall)
        if not shape.is_valid:
            failures.append(Issue("Некорректный контур стены.", wall.id))
            continue
        if wall.zones is None:
            missing.append(Issue("Нет разметки отделки.", wall.id))
            continue
        _inspect_zones(wall, shape, failures, missing)
    if failures:
        return Outcome(Status.FAIL, len(failures), tuple(failures + missing))
    if all(w.zones is None for w in context.house.walls):
        return Outcome(Status.NOT_APPLICABLE)
    if missing:
        return Outcome(Status.UNKNOWN, issues=tuple(missing))
    return Outcome(Status.PASS, 0)


def _coverage(context: Context) -> Outcome:
    """Clip the union to gross wall area. Decorative overlays may overlap."""
    area = covered = 0.0
    for wall in context.house.walls:
        shape = _shape(wall)
        polygons = [Polygon(z.polygon) for z in wall.zones or []]
        if (
            not wall.outline_complete
            or wall.zones is None
            or not all(p.is_valid for p in (shape, *polygons))
        ):
            reason = Issue("Нужны валидные контуры стены и разметка отделки.", wall.id)
            return Outcome(Status.UNKNOWN, issues=(reason,))
        area += shape.area
        covered += shape.intersection(union_all(polygons)).area
    return Outcome(Status.INFO, min(covered / area, 1.0))


def _edge(wall: Wall, line: LineString) -> dict[str, BaseGeometry]:
    """Visible finish, last zone on top. Compare only observed shared edges."""
    edge = {}
    remaining = line.intersection(_shape(wall))
    for zone in reversed(wall.zones or []):
        polygon = Polygon(zone.polygon)
        visible = remaining.intersection(polygon)
        if visible.length:
            material = zone.material
            edge[material] = visible if material not in edge else visible.union(edge[material])
            remaining = remaining.difference(visible)
    return edge


def _corners(context: Context) -> Outcome:
    walls = context.house.walls
    if not context.house.closed or len(walls) < 2:
        return _unknown("Нужен известный замкнутый порядок стен.")
    geometry = _zone_geometry(context)
    if geometry.status == Status.NOT_APPLICABLE:
        return _unknown("Нет разметки отделки.")
    if geometry.status != Status.PASS:
        return Outcome(Status.UNKNOWN, issues=geometry.issues)
    issues = []
    observed = changed = 0.0
    for first, second in pairwise([*walls, walls[0]]):
        height, x = min(first.height, second.height), second.width
        left = _edge(first, LineString([(0, 0), (0, height)]))
        right = _edge(second, LineString([(x, 0), (x, height)]))
        length = difference = 0.0
        for material, a in left.items():
            for other, b in right.items():
                common = a.intersection(translate(b, xoff=-x)).length
                length += common
                if material != other:
                    difference += common
        if difference:
            issues.append(Issue(f"Смена отделки на стыке со стеной {second.id}.", first.id))
        observed += length
        changed += difference
    if not observed:
        return _unknown("Нет общих границ с разметкой отделки с обеих сторон.")
    return Outcome(Status.INFO, changed / observed, tuple(issues))


CHECKS = (
    Check("roof_pitch", "roof", "Уклон крыши", "°", _pitch),
    Check(
        "style_roof_frequency",
        "style",
        "Частота крыши в проектах заданного стиля",
        "доля",
        _frequency,
    ),
    Check(
        "style_wall_roof_frequency",
        "style",
        "Частота пары отделка–крыша в заданном стиле",
        "доля",
        lambda context: _frequency(context, joint=True),
    ),
    Check("color_count", "color", "Уникальные указанные цвета", "шт.", _color_count),
    Check(
        "roof_wall_contrast",
        "color",
        "Минимальный контраст крыши и основной отделки",
        "отношение",
        _contrast,
    ),
    Check(
        "zone_geometry", "materials", "Ошибки контуров отделки", "шт.", _zone_geometry, hard=True
    ),
    Check("zone_coverage", "materials", "Покрытие полной площади стен зонами", "доля", _coverage),
    Check(
        "corner_material_change",
        "consistency",
        "Длина смены отделки на известных стыках",
        "доля",
        _corners,
    ),
)
