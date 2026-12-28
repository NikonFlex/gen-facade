"""Размеры в метрах от чистого пола. Касание границы не считается наложением."""

from dataclasses import dataclass
from itertools import combinations

import shapely

from lume import contracts
from lume.contracts.detailing import CORNER_MARGIN_M, PANE_MIN_M
from lume.contracts.results import FLAT_ROOF_MIN_CHIMNEY_M

from .inputs import MetricsEvaluationInput

EPS = 1e-8


@dataclass(frozen=True, slots=True)
class GeometryRulesMetrics:
    valid_ratio: float
    overlap_count: int
    corner_margin_violations: int
    door_norm_violations: int
    window_bounds_violations: int
    pane_size_violations: int
    forbidden_zone_violations: int
    chimney_violations: int
    rule_messages: tuple[str, ...]


def _hits(a: contracts.PlanOpening, b: contracts.PlanOpening) -> bool:
    return (
        a.wall_id == b.wall_id
        and a.offset_m < b.offset_m + b.width_m - EPS
        and b.offset_m < a.offset_m + a.width_m - EPS
        and a.sill_m < b.sill_m + b.height_m - EPS
        and b.sill_m < a.sill_m + a.height_m - EPS
    )


def _decor(o: contracts.PlanOpening, d: contracts.DecorPlacement) -> bool:
    """Пересечение многоугольника с прямоугольником по горизонтальным сечениям."""
    points = d.polygon_m
    edges = list(zip(points, points[1:] + points[:1], strict=True))
    left, right = o.offset_m, o.offset_m + o.width_m
    levels = {p.y for p in points} | {o.sill_m, o.sill_m + o.height_m}
    levels.update(
        a.y + (b.y - a.y) * (x - a.x) / (b.x - a.x)
        for a, b in edges
        for x in (left, right)
        if min(a.x, b.x) < x < max(a.x, b.x)
    )
    cuts = sorted(levels)
    for low, high in zip(cuts[:-1], cuts[1:], strict=True):
        y = (low + high) / 2
        spans = sorted(
            a.x + (b.x - a.x) * (y - a.y) / (b.y - a.y)
            for a, b in edges
            if min(a.y, b.y) < y < max(a.y, b.y)
        )
        if o.sill_m < y < o.sill_m + o.height_m and any(
            x < right - EPS and z > left + EPS for x, z in zip(spans[::2], spans[1::2], strict=True)
        ):
            return True
    return False


def _overlaps(data: MetricsEvaluationInput) -> list[str]:
    ops = data.plan.openings
    pairs = [f"{a.opening_id}/{b.opening_id}" for a, b in combinations(ops, 2) if _hits(a, b)]
    pairs.extend(
        f"{o.opening_id}/{d.decor_id}"
        for o in ops
        for d in data.details.decor_placements
        if o.wall_id == d.wall_id and _decor(o, d)
    )
    return pairs


def _bad_door(data: MetricsEvaluationInput, o: contracts.PlanOpening) -> bool:
    platform = any(
        v.kind in (contracts.AttachedKind.PORCH, contracts.AttachedKind.TERRACE_DECK)
        and v.wall_id == o.wall_id
        and v.anchor_opening_id in (None, o.opening_id)
        and v.offset_m <= o.offset_m
        and v.offset_m + v.width_m >= o.offset_m + o.width_m
        and abs(v.floor_z_m - o.sill_m) <= EPS
        for v in data.details.attached_volumes
    )
    floor = (data.level(o) - 1) * data.pitch(o.wall_id)
    return o.width_m < 0.85 or o.height_m < 2 or (abs(o.sill_m - floor) > EPS and not platform)


def _stacks(data: MetricsEvaluationInput) -> list[str]:
    limit = FLAT_ROOF_MIN_CHIMNEY_M if data.sheet.roof_kind is contracts.RoofKind.FLAT else 0.5
    return sorted(
        {
            s.stack_id
            for s in (*data.sheet.roof_stacks, *data.details.roof_stacks_3d)
            if s.kind is contracts.RoofStackKind.CHIMNEY and s.height_above_roof_m < limit
        }
    )


def _window_bad(data: MetricsEvaluationInput, o: contracts.PlanOpening) -> bool:
    wall = next(w for w in data.sheet.walls_2d if w.wall_id == o.wall_id)
    wing_id = next(w.wing_id for w in data.plan.walls if w.wall_id == o.wall_id)
    wing = next(w for w in data.plan.wings if w.wing_id == wing_id)
    if wing.has_attic and o.sill_m >= wing.eave_height_m - EPS:
        frame = shapely.box(o.offset_m, o.sill_m, o.offset_m + o.width_m, o.sill_m + o.height_m)
        fields = [
            shapely.Polygon([(p.x, p.y) for p in z.polygon_m])
            for z in data.details.finish_zones
            if z.wall_id == o.wall_id and z.role is contracts.WallZoneRole.GABLE_FIELD
        ]
        return not shapely.union_all(fields).buffer(EPS).covers(frame)
    cornice = min(
        (
            p.y
            for d in data.details.decor_placements
            if d.wall_id == o.wall_id and d.kind is contracts.DecorElementKind.EAVE_CORNICE
            for p in d.polygon_m
        ),
        default=wall.height_m,
    )
    level = data.level(o)
    pitch = data.pitch(o.wall_id)
    return (
        o.sill_m < (level - 1) * pitch - EPS
        or o.sill_m + o.height_m > min(wall.height_m, cornice, level * pitch) + EPS
    )


def _blocked(data: MetricsEvaluationInput) -> list[str]:
    return [
        o.opening_id
        for o in data.plan.openings
        if data.level(o) == 1
        and any(
            z.wall_id == o.wall_id and z.start_m < o.offset_m + o.width_m and z.end_m > o.offset_m
            for z in data.plan.forbidden_zones_floor1
        )
    ]


def geometry_rules(data: MetricsEvaluationInput) -> GeometryRulesMetrics:
    ops = data.plan.openings
    dims = {w.wall_id: w.width_m for w in data.sheet.walls_2d}
    parts = {d.opening_id: d for d in data.details.opening_details}
    windows = {s.slot_id: s.opening for s in data.windows()}
    violations = {
        "Пересечение": _overlaps(data),
        "Угол": [
            o.opening_id
            for o in ops
            if min(o.offset_m, dims[o.wall_id] - o.offset_m - o.width_m) < CORNER_MARGIN_M - EPS
        ],
        "Дверь": [o.opening_id for o in ops if o.opening_id not in windows and _bad_door(data, o)],
        "Границы окна": [k for k, o in windows.items() if _window_bad(data, o)],
        "Ячейка": [
            k
            for k, o in windows.items()
            if k in parts
            and min(
                o.width_m / (parts[k].muntin_cols * parts[k].sash_count),
                o.height_m / parts[k].muntin_rows,
            )
            < PANE_MIN_M - EPS
        ],
        "Запретная зона": _blocked(data),
        "Дымоход": _stacks(data),
    }
    messages = tuple(f"{name}: {key}" for name, ids in violations.items() for key in ids)
    valid = 1 / (1 + len(messages) / max(1, len(ops)))
    return GeometryRulesMetrics(valid, *map(len, violations.values()), messages)
