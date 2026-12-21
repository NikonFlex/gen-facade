"""Research projection of a single rectangular storey in metres, gf#854."""

import math

from genfacade.datasets.genplan_writer import Hole, Opening, PlanDraft, Run
from genfacade.plan.gaps import Axis
from genfacade.plan.preprocess import SEALED_IN_BLIND
from genfacade.plan.sides import Edge
from genfacade.schema import EPS, Mode, OpeningKind, Plan, PlanOpening, Rect, Source


def compare(reference, parsed):
    if reference != parsed:
        raise ValueError("Изменена геометрия сторон или проёмов")


def _hole(side, obj):
    # Both external doors need leaves. GenPlan infers which one is the entrance.
    hole = Hole.WINDOW if obj.kind is OpeningKind.WINDOW else Hole.ENTRANCE
    start = obj.x_m
    if side.index in (1, 2):
        start = side.length_m - obj.x_m - obj.width_m
    return Opening(start, obj.width_m, hole)


def draft(sides, thickness):
    directions = [(0, -1), (-1, 0), (0, 1), (1, 0)]
    if [(s.index, s.orientation) for s in sides] != list(enumerate(directions)):
        raise ValueError("Требуется прямоугольник с входом на нижней стороне")
    width, depth = sides[0].length_m, sides[1].length_m
    offsets = (0, 0, depth - thickness, width - thickness)
    runs = []
    for side, across in zip(sides, offsets, strict=True):
        horizontal = side.runs_along_x
        length = width if horizontal else depth
        if not math.isclose(side.length_m, length, abs_tol=EPS):
            raise ValueError("Не совпадают противоположные стороны")
        left = 0 if horizontal else thickness
        holes = tuple(_hole(side, obj) for obj in side.openings)
        runs.append(Run(Axis.X if horizontal else Axis.Y, across, left, length - left, holes))
    return PlanDraft(width, depth, thickness, tuple(runs))


def _strip(run, thickness, start, end):
    lo, hi = run.across_m, run.across_m + thickness
    if run.axis is Axis.X:
        return Rect(x0_m=start, y0_m=lo, x1_m=end, y1_m=hi)
    return Rect(x0_m=lo, y0_m=start, x1_m=hi, y1_m=end)


def _pieces(run, side, thickness, mode):
    start = run.start_m
    walls, openings = [], []
    holes = zip(run.openings, side.openings, strict=True)
    for hole, obj in sorted(holes, key=lambda pair: pair[0].at_m):
        end = hole.at_m + hole.width_m
        if hole.at_m <= start or end >= run.end_m:
            raise ValueError("Пересечение проёмов или угла")
        walls.append(_strip(run, thickness, start, hole.at_m))
        sealed = mode is Mode.BLIND and obj.kind in SEALED_IN_BLIND
        gap = _strip(run, thickness, hole.at_m, end)
        openings.append(PlanOpening(kind=obj.kind, rect=gap, sealed=sealed))
        if sealed:
            walls.append(gap)
        start = end
    walls.append(_strip(run, thickness, start, run.end_m))
    return walls, openings


def _matches(edge, obj, gap):
    rect = gap.rect
    points = [(rect.x0_m, rect.y0_m), (rect.x1_m, rect.y1_m)]
    left, right = sorted(edge.length - edge.t(p) for p in points)
    return (
        obj.kind is gap.kind
        and abs(min(edge.depth(p) for p in points)) <= EPS
        and abs(left - obj.x_m) <= EPS
        and abs(right - left - obj.width_m) <= EPS
    )


def verify_gaps(plan):
    unpaired = [g for g in plan.openings if not g.sealed]
    for side in plan.sides:
        edge = Edge(plan.outline, side.index)
        for obj in side.openings:
            matches = [g for g in unpaired if _matches(edge, obj, g)]
            if len(matches) != 1:
                raise ValueError("Не совпадают стороны и разрывы")
            unpaired.remove(matches[0])
    if unpaired:
        raise ValueError("Лишние разрывы")


def metric_plan(data, sides, mode):
    """Use actual metres. In the direct Plan one source unit is one metre."""
    w, d = data.width_m, data.depth_m
    result = Plan(
        walls=[],
        outline=[(w, 0), (0, 0), (0, d), (w, d)],
        scale_m_per_px=1,
        source=Source.SYNTHETIC,
    )
    for run, side in zip(data.runs, sides, strict=True):
        walls, openings = _pieces(run, side, data.wall_m, mode)
        result.walls.extend(walls)
        result.openings.extend(openings)
        copy = side.model_copy(deep=True)
        if mode is Mode.BLIND:
            copy.openings = [o for o in copy.openings if o.kind not in SEALED_IN_BLIND]
        result.sides.append(copy)
    verify_gaps(result)
    return Plan.model_validate(result.model_dump())
