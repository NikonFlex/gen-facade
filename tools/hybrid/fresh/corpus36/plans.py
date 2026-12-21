"""gf#858 · Наружные стены первого этажа и проверка обоих режимов GenPlan."""

import math
from dataclasses import replace

from genfacade.datasets import genplan_writer
from genfacade.datasets.synthetic import contour
from genfacade.plan.gaps import Axis
from genfacade.plan.genplan_svg import WALL_FILL, PlanError
from genfacade.plan.preprocess import ENTRANCE_WIDTH_M, SEALED_IN_BLIND, preprocess
from genfacade.schema import EPS, Mode, OpeningKind, Plan, Side, Source
from tools.hybrid.fresh import bridge32, bundle32_sides, transfer32
from tools.hybrid.fresh.pilot33.check import Reject, require


class _Pixels(genplan_writer._Pixels):
    """Двоичная доля пикселя сохраняет касание полос после сложения x + width."""

    def point(self, p):
        x, y = self.pad + p[0] * self.k, self.pad + (self.top - p[1]) * self.k
        units = 1 << 20
        return round(x * units) / units, round(y * units) / units


def _run(wall, start, end, side):
    axis = 0 if wall.run.axis is Axis.X else 1
    require(abs(start[1 - axis] - end[1 - axis]) <= EPS, "plan_diagonal")
    holes = []
    for obj in side.openings:
        if obj.kind is OpeningKind.ENTRANCE:
            require(abs(obj.width_m - ENTRANCE_WIDTH_M) <= EPS, "plan_entrance")
        kind = (
            genplan_writer.Hole.WINDOW
            if obj.kind is OpeningKind.WINDOW
            else genplan_writer.Hole.ENTRANCE
        )
        origin = start[axis]
        left = origin + obj.x_m if end[axis] > origin else origin - obj.x_m - obj.width_m
        holes.append(genplan_writer.Opening(left, obj.width_m, kind))
    return replace(wall.run, openings=tuple(sorted(holes, key=lambda o: o.at_m)))


def _draft(house, sides, cfg):
    pts = house["storeys"][0]["pts"]
    t = house["r"]["thickness"]
    params = cfg.synthetic.model_copy(
        update={"house": cfg.synthetic.house.model_copy(update={"wall_m": t})}
    )
    walls = contour._walls(pts, [], params)
    # Обход студии противоположен контуру Plan, но обе нумерации начинаются с входа.
    runs = tuple(_run(w, pts[i], pts[(i + 1) % len(pts)], sides[-i]) for i, w in enumerate(walls))
    xs, ys = zip(*pts, strict=True)
    require(min(xs) == min(ys) == 0, "plan_origin")
    return genplan_writer.PlanDraft(max(xs), max(ys), t, runs)


def _svg(draft, canvas):
    pixels = _Pixels(draft, canvas)
    w, h = pixels.size
    rows = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
    ]
    for run in draft.runs:
        edge = run.start_m
        for o in run.openings:
            end = o.at_m + o.width_m
            require(edge < o.at_m and end < run.end_m, "plan_overlap")
            rows.append(pixels.rect(genplan_writer._band(draft, run, edge, o.at_m), WALL_FILL))
            if o.hole is genplan_writer.Hole.WINDOW:
                rows.append(pixels.rect(genplan_writer._band(draft, run, o.at_m, end)))
            else:
                rows.extend(genplan_writer._door(draft, run, o, pixels))
            edge = end
        rows.append(pixels.rect(genplan_writer._band(draft, run, edge, run.end_m), WALL_FILL))
    return "\n".join([*rows, "</svg>"])


def _verify(plan, reference, mode, canvas):
    require(abs(plan.scale_m_per_px - 1 / canvas.px_per_m) <= EPS, "plan_scale")
    require(len(plan.outline) == len(reference["outline"]), "plan_vertices")
    for p, q in zip(plan.outline, reference["outline"], strict=True):
        expected = (q[0] + canvas.margin_m, q[1] + canvas.margin_m)
        require(math.dist(p, expected) <= EPS, "plan_outline")
    sides = [Side.model_validate(s) for s in reference["sides"]]
    require(not transfer32.condition_error(sides, plan.sides, mode), "plan_sides")
    require(len(plan.openings) == sum(len(s.openings) for s in sides), "plan_count")
    for obj in plan.openings:
        sealed = mode is Mode.BLIND and obj.kind in SEALED_IN_BLIND
        require(obj.external and obj.sealed == sealed, "plan_mask")
    bridge32.verify_gaps(plan)


def make(house, cfg) -> tuple[str, dict[Mode, Plan]]:
    """Проверить масштаб, обход с входа, видимые проёмы и разрывы в обоих режимах."""
    try:
        level = bundle32_sides.storey_sides(house, house["storeys"][0])
        sides = [Side.model_validate(s) for s in level["sides"]]
        count = sum(
            0 <= obj["b"] < house["c"]["level"]
            for wall in house["walls"]
            for obj in wall["openings"]
        )
        require(count == sum(len(s.openings) for s in sides), "plan_count")
        svg = _svg(_draft(house, sides, cfg), cfg.synthetic.canvas)
        parsed = {}
        for mode in Mode:
            plan = preprocess(svg, mode, cfg.plan)
            _verify(plan, level, mode, cfg.synthetic.canvas)
            parsed[mode] = plan.model_copy(update={"source": Source.SYNTHETIC})
    except Reject:
        raise
    except (PlanError, ValueError) as exc:
        raise Reject("plan_geometry") from exc
    return svg, parsed
