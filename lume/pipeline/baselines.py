"""Сравнимые раскладки без обучения. Трассировка только после фиксации геометрии."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from math import ceil

import numpy

from lume import compiler, contracts, geometry, metrics_core
from lume.compiler.bindings import wall_lengths
from lume.compiler.drawing import draw
from lume.metrics_core.rules import CORNER_MARGIN_M

from .generation import Lighting
from .physics import _trace


class Method(StrEnum):
    RULE = "rule_based"
    RANDOM = "random_valid"
    RASTER = "raster_vectorize"


@dataclass(frozen=True, slots=True)
class BaselineRunResult:
    method_id: Method
    plan_with_openings: contracts.PlanIR
    sheet: contracts.FacadeSheet
    details: contracts.FacadeDetailPlan
    metrics: metrics_core.FiveGroupMetricsReport
    evaluation: metrics_core.MetricsEvaluationInput


type Box = tuple[int, int, int, int]
PIXELS_PER_M = 16


def _component(grid: numpy.ndarray, x: int, y: int) -> Box:
    h, w = grid.shape
    pending = [(x, y)]
    left = right = x
    low = high = y
    grid[y, x] = 0
    while pending:
        a, b = pending.pop()
        left, right = min(left, a), max(right, a)
        low, high = min(low, b), max(high, b)
        for i, j in ((a - 1, b), (a + 1, b), (a, b - 1), (a, b + 1)):
            if 0 <= i < w and 0 <= j < h and grid[j, i]:
                grid[j, i] = 0
                pending.append((i, j))
    return left, low, right + 1, high + 1


def component_boxes(mask: numpy.ndarray) -> Iterator[Box]:
    """Полуоткрытые рамки четырёхсвязных компонент, Y вверх от пола."""
    grid = mask.copy()
    for y, x in numpy.argwhere(grid):
        if grid[y, x]:
            yield _component(grid, int(x), int(y))


def _raster(
    wall: str, length: float, windows: list[contracts.PlanOpening]
) -> Iterator[contracts.PlanOpening]:
    scale = PIXELS_PER_M
    top = max((o.sill_m + o.height_m for o in windows), default=0.0)
    mask = numpy.zeros((ceil(top * scale), ceil(length * scale)), dtype=numpy.uint8)
    for o in windows:
        x, y = round(o.offset_m * scale), round(o.sill_m * scale)
        mask[
            y : round((o.sill_m + o.height_m) * scale), x : round((o.offset_m + o.width_m) * scale)
        ] = 1
    for i, (x, y, r, t) in enumerate(component_boxes(mask)):
        yield contracts.PlanOpening(
            opening_id=f"pixel:{wall}:{i}",
            wall_id=wall,
            width_m=(r - x) / scale,
            height_m=(t - y) / scale,
            offset_m=x / scale,
            sill_m=y / scale,
            is_main_entrance=False,
        )


@dataclass(frozen=True, slots=True)
class _Case:
    plan: contracts.PlanIR
    site: contracts.SiteIR
    spec: contracts.HouseSpec
    method: Method

    @property
    def style(self) -> contracts.StyleArchitecturalRule:
        return contracts.get_style_rule(self.spec.style_profile_id)


def _fits(plan: contracts.PlanIR, frame: geometry.SlotFrame, width: float, length: float) -> bool:
    start, end = frame.center_m - width / 2, frame.center_m + width / 2
    pier = min(start, length - end)
    blocked = any(
        z.wall_id == frame.wall_id and start < z.end_m and end > z.start_m
        for z in plan.forbidden_zones_floor1
    )
    return pier >= CORNER_MARGIN_M and (frame.storey > 1 or not blocked)


def _windows(
    case: _Case, shell: geometry.SceneBuild, rng: contracts.Rng
) -> Iterator[contracts.PlanOpening]:
    widths = (1.2, 0.9, 1.5)
    options = geometry.LatticeOptions(
        spacing_m=3,
        cap=len(widths),
        exact_sizes=tuple(geometry.ExactSize(width_m=w, height_m=1.2) for w in widths),
    )
    grid = geometry.build_candidate_lattice(case.plan, shell, case.spec, options)
    fixed = {p.slot_id for p in grid.fixed_openings}
    # В режиме 2 существующий ряд окон задаёт раскладку стены целиком.
    furnished = {o.wall_id for o in case.plan.openings if not o.is_main_entrance}
    lengths = wall_lengths(case.plan)
    for frame, slot in zip(grid.slot_frames, grid.lattice.slots, strict=True):
        if slot.slot_id in fixed or frame.wall_id in furnished:
            continue
        valid = [
            c for c in slot.candidates if _fits(case.plan, frame, c.width_m, lengths[frame.wall_id])
        ]
        if valid:
            choice = (
                valid[int(rng.random() * len(valid))]
                if case.method is Method.RANDOM
                else min(valid, key=lambda c: abs(c.width_m - widths[0]))
            )
            placement = geometry.Placement(slot_id=slot.slot_id, candidate_id=choice.candidate_id)
            yield geometry.decode_openings(grid, (placement,))[0]


def _layout(case: _Case, shell: geometry.SceneBuild, rng: contracts.Rng) -> contracts.PlanIR:
    generated = list(_windows(case, shell, rng))
    if case.method is Method.RASTER:
        generated = [
            opening
            for key, length in wall_lengths(case.plan).items()
            for opening in _raster(key, length, [o for o in generated if o.wall_id == key])
        ]
    return case.plan.model_copy(
        update=dict(
            mode=contracts.PlanMode.WITH_OPENINGS, openings=(*case.plan.openings, *generated)
        )
    )


def _selected(
    plan: contracts.PlanIR, shell: geometry.SceneBuild, spec: contracts.HouseSpec
) -> geometry.LatticeBuild:
    grid = geometry.build_candidate_lattice(plan, shell, spec, geometry.LatticeOptions(cap=1))
    keys = {p.slot_id for p in grid.fixed_openings}
    slots = tuple(s for s in grid.lattice.slots if s.slot_id in keys)
    frames = tuple(f for f in grid.slot_frames if f.slot_id in keys)
    return grid.model_copy(
        update=dict(slot_frames=frames, lattice=grid.lattice.model_copy(update=dict(slots=slots)))
    )


def _compile(
    case: _Case, shell: geometry.SceneBuild, plan: contracts.PlanIR
) -> compiler.Compilation:
    grid = _selected(plan, shell, case.spec)
    lighting = Lighting()
    measurements = _trace(case.site, shell, grid, lighting)
    rays = contracts.RayTable(
        delta_ulx=lighting.delta_ulx,
        entries=tuple(contracts.RayEntry.model_validate(m.entry) for m in measurements),
    )
    empty = {s.slot_id: frozenset[str]() for s in grid.slot_frames}
    rooms = contracts.RoomGraph(rooms=(), adjacencies=())
    context = compiler.CompileContext(
        plan, shell, grid, rays, rooms, case.spec, case.site.provenance, {}, empty, empty
    )
    return compiler.compile_constraints(context)


def _opening(
    o: contracts.PlanOpening, style: contracts.StyleArchitecturalRule
) -> contracts.OpeningDetail:
    door = o.is_main_entrance
    return contracts.OpeningDetail(
        opening_id=o.opening_id,
        wall_id=o.wall_id,
        shape=contracts.OpeningShape.RECTANGULAR,
        is_door=door,
        door_kind=style.main_door_kind if door else None,
        sash_count=1,
        muntin_cols=style.texture.muntin_cols or 1,
        muntin_rows=style.texture.muntin_rows or 1,
        frame_width_m=0.06,
        frame_color=style.frame_color,
        trim_kind=style.trim_kind,
        casing_width_m=0.08,
        sill_projection_m=0.05,
        sill_thickness_m=0.04,
        shutter_kind=style.shutter_kind,
        shutter_leaf_width_m=min(1.2, o.width_m / 2),
        pediment_kind=style.pediment_kind,
        pediment_rise_m=0.12,
        trim_color=style.trim_color,
        shutter_color=style.shutter_color,
    )


type _Line = tuple[tuple[float, float], ...]
type _Band = tuple[
    contracts.WallZoneRole, _Line, float, contracts.MaterialKind, contracts.OklchColor
]


def _bands(case: _Case, wing: contracts.WingSpec, ground: _Line) -> Iterator[_Band]:
    role = contracts.WallZoneRole
    palette = case.spec.palette
    pitch = wing.eave_height_m / wing.full_storeys
    width = ground[-1][0]
    base = ((0.0, 0.0), (width, 0.0))
    upper = ((0.0, pitch), (width, pitch))
    main = (palette.primary_material, palette.primary_color)
    accent = (palette.accent_material, palette.accent_color)
    yield role.PLINTH, ground, 0.0, case.style.plinth_material, case.style.plinth_color
    yield role.GROUND_STOREY, base, pitch, *main
    if wing.full_storeys == 2:
        yield role.UPPER_STOREY, upper, wing.eave_height_m, *main
        yield role.ACCENT_BAND, upper, pitch + 0.1, *accent


def _zones(case: _Case, shell: geometry.SceneBuild) -> Iterator[contracts.WallFinishZone]:
    wings = {w.wing_id: w for w in case.plan.wings}
    profiles = {p.wall_id: p for p in shell.profiles}
    texture = case.spec.texture
    for wall in case.plan.walls:
        knots = profiles[wall.wall_id].knots
        width = knots[-1][0]
        ground = tuple((x, z - shell.scene.z_floor0_abs_m) for x, z in knots)
        bands = _bands(case, wings[wall.wing_id], ground)
        for kind, bottom, top, material, color in bands:
            points = (*bottom, (width, top), (0.0, top))
            yield contracts.WallFinishZone(
                zone_id=f"{wall.wall_id}:{kind}",
                wall_id=wall.wall_id,
                role=kind,
                polygon_m=tuple(contracts.Point2D(x=x, y=y) for x, y in points),
                material=material,
                color=color,
                pitch_m=texture.pitch_m,
                orientation=texture.orientation,
                corner_phase_m=texture.corner_phase_m,
            )


def _details(
    case: _Case, shell: geometry.SceneBuild, plan: contracts.PlanIR
) -> contracts.FacadeDetailPlan:
    style = case.style
    return contracts.FacadeDetailPlan(
        house_id=case.spec.house_id,
        style_profile_id=style.profile_id,
        style_label=style.label,
        roof_material=style.roof_material,
        roof_color=style.roof_color,
        plinth_material=style.plinth_material,
        plinth_color=style.plinth_color,
        finish_zones=tuple(_zones(case, shell)),
        opening_details=tuple(_opening(o, style) for o in plan.openings),
        decor_placements=(),
        attached_volumes=(),
        roof_stacks_3d=(),
        removed_decor=(),
    )


def _observations(
    compiled: compiler.Compilation, plan: contracts.PlanIR
) -> tuple[tuple[metrics_core.WindowSample, ...], metrics_core.RoomTarget]:
    samples = tuple(
        metrics_core.WindowSample(k, o, s.frame.storey, frozenset(), frozenset())
        for (k, s), o in zip(compiled.slots.items(), plan.openings, strict=True)
    )
    target = metrics_core.RoomTarget(
        "house",
        tuple(s.slot_id for s in samples if not s.opening.is_main_entrance),
        Lighting().threshold_ulx,
        0,
    )
    return samples, target


def _run(case: _Case, seed: int) -> BaselineRunResult:
    roof = case.style.preferred_roofs[0]
    options = geometry.SceneOptions(roof=geometry.RoofOptions(kind=roof))
    shell = geometry.build_scene(case.plan, case.site, case.spec, options)
    layout = _layout(case, shell, contracts.make_rng(seed))
    compiled = _compile(case, shell, layout)
    drawing = draw(compiled, dict.fromkeys(compiled.domains, 0), compiler.SheetOptions())
    plan = drawing.plan.model_copy(update=dict(mode=case.plan.mode))
    details = _details(case, shell, plan)
    samples, target = _observations(compiled, plan)
    data = metrics_core.MetricsEvaluationInput(
        plan=plan,
        spec=case.spec,
        sheet=drawing.sheet,
        details=details,
        reference_plan=case.plan,
        requested_roof=roof,
        samples=samples,
        rays=compiled.context.rays,
        targets=(target,),
    )
    return BaselineRunResult(
        case.method,
        plan,
        drawing.sheet,
        details,
        metrics_core.evaluate_five_metric_groups(data),
        data,
    )


def _runner(method: Method):
    def run(
        plan: contracts.PlanIR, site: contracts.SiteIR, spec: contracts.HouseSpec, seed: int = 0
    ) -> BaselineRunResult:
        return _run(_Case(plan, site, spec, method), seed)

    return run


run_rule_based_baseline = _runner(Method.RULE)
run_random_valid_baseline = _runner(Method.RANDOM)
run_raster_vectorize_baseline = _runner(Method.RASTER)


def compare_methods_on_case(
    variants: Mapping[str, BaselineRunResult | metrics_core.MetricsEvaluationInput],
) -> dict[str, metrics_core.FiveGroupMetricsReport]:
    return {
        name: v.metrics
        if isinstance(v, BaselineRunResult)
        else metrics_core.evaluate_five_metric_groups(v)
        for name, v in variants.items()
    }
