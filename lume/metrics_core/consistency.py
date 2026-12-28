"""Стыки по вершинам контура, независимо от порядка и направления стен."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations

from lume import contracts

from .inputs import MetricsEvaluationInput


@dataclass(frozen=True, slots=True)
class PlanConsistencyMetrics:
    corner_eave_mismatch_m: float
    corner_plinth_mismatch_m: float
    corner_belt_mismatch_m: float
    corner_phase_coherent: bool
    mode2_max_drift_m: float
    mode2_missing_count: int
    consistency_score: float


def _fixed(data: MetricsEvaluationInput) -> tuple[float, int]:
    ref = data.reference_plan
    fixed = ref.openings if ref and ref.mode is contracts.PlanMode.WITH_OPENINGS else ()
    pairs = [
        (a, b)
        for a in fixed
        for b in data.plan.openings
        if (a.wall_id, a.opening_id, a.is_main_entrance)
        == (b.wall_id, b.opening_id, b.is_main_entrance)
    ]
    errors = (
        max(
            abs(a.offset_m - b.offset_m),
            abs(a.width_m - b.width_m),
            abs(a.height_m - b.height_m),
            abs(a.sill_m - b.sill_m),
        )
        for a, b in pairs
    )
    return max(errors, default=0.0), len(fixed) - len({a.opening_id for a, _ in pairs})


@dataclass(frozen=True, slots=True)
class _Edge:
    eave: float
    plinth: tuple[float, float]
    belt: float
    phases: frozenset[tuple[contracts.WallZoneRole, float]]


def _segment(zone, x, eave):
    # Фронтон может касаться угла в одной вершине, без общей линии отделки.
    points = zone.polygon_m
    return any(
        abs(a.x - x) < 1e-8 and abs(b.x - x) < 1e-8 and abs(min(eave, a.y) - min(eave, b.y)) > 1e-8
        for a, b in zip(points, points[1:] + points[:1], strict=True)
    )


def _edge(data: MetricsEvaluationInput, wall: contracts.Wall2DRecord, x: float) -> _Edge:
    role = contracts.WallZoneRole
    zones = [z for z in data.details.finish_zones if z.wall_id == wall.wall_id]
    heights = [(z.role, p.y) for z in zones for p in z.polygon_m if abs(p.x - x) < 1e-8]
    ends = [y for r, y in heights if r is role.PLINTH] or [0.0]
    plinth = (min(ends), max(ends))
    belts = [y for r, y in heights if r is role.ACCENT_BAND]
    belts.extend(
        p.y
        for d in data.details.decor_placements
        if d.wall_id == wall.wall_id and d.kind is contracts.DecorElementKind.BELT_COURSE
        for p in d.polygon_m
        if abs(p.x - x) < 1e-8
    )
    phases = frozenset((z.role, z.corner_phase_m) for z in zones if _segment(z, x, wall.height_m))
    return _Edge(wall.height_m, plinth, min(belts, default=0.0), phases)


def consistency(data: MetricsEvaluationInput) -> PlanConsistencyMetrics:
    walls = {w.wall_id: w for w in data.sheet.walls_2d}
    corners: defaultdict[tuple[str, contracts.Point2D], list[_Edge]] = defaultdict(list)
    for segment in data.plan.walls:
        wall = walls[segment.wall_id]
        for vertex, x in ((segment.start, 0.0), (segment.end, wall.width_m)):
            corners[segment.wing_id, vertex].append(_edge(data, wall, x))
    pairs = [pair for edges in corners.values() for pair in combinations(edges, 2)]
    eave = max((abs(a.eave - b.eave) for a, b in pairs), default=0.0)
    plinth = max(
        (abs(x - y) for a, b in pairs for x, y in zip(a.plinth, b.plinth, strict=True)), default=0.0
    )
    belt = max((abs(a.belt - b.belt) for a, b in pairs), default=0.0)
    phase = all(a.phases == b.phases for a, b in pairs)
    drift, missing = _fixed(data)
    loss = eave + plinth + belt + int(not phase) + missing + max(0.0, drift - 1e-8)
    return PlanConsistencyMetrics(eave, plinth, belt, phase, drift, missing, 1 / (1 + loss))
