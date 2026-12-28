"""Сертификат одной фиксированной раскладки для диффузного света."""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import pairwise

from pydantic import BaseModel

from lume import geometry, inference, rays
from lume.contracts import (
    CandidateLattice,
    HouseSpec,
    OpeningShape,
    PlanIR,
    RayEntry,
    RayTable,
    Rng,
    SceneIR,
    ShadingClass,
    ShadingElement,
    SiteIR,
    SiteProvenance,
)
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.detailing import CORNER_MARGIN_M, head_shape
from lume.contracts.migration_registry import ProvenanceMark
from lume.contracts.style_palettes import get_style_rule
from lume.data.cottages import cottage_plan, flat_site, house_spec
from lume.data.records import Example, Recipe
from lume.geometry.terrain import MM, WallAxis
from lume.geometry.window_heads import gable_polygon, head_profile
from lume.rays.light import FULL


class UncertifiedCase(ValueError):
    """Фиксированные окна не прошли проверку. Другие раскладки не исследованы."""


class SyntheticCase(BaseModel):
    model_config = FROZEN_CONFIG

    inputs: Example
    shell: geometry.SceneBuild
    grid: geometry.LatticeBuild
    options: rays.RayOptions
    table: RayTable
    total_flux_ulx: int
    windows: tuple[rays.HeightAssessment, ...]
    certificates: inference.Certificates

    @property
    def recipe(self) -> Recipe:
        return self.inputs.recipe


def _canopies(grid: geometry.LatticeBuild) -> tuple[rays.ShadeMesh, ...]:
    meshes = []
    for f in grid.slot_frames:
        if f.is_main_entrance or f.opening_id == "terrace":
            meshes.append(_canopy(f))
    return tuple(meshes)


def _canopy(f: geometry.SlotFrame) -> rays.ShadeMesh:
    x, y, z = f.point_m
    u, v, _ = f.normal

    def corner(s: float, d: float) -> tuple[float, float, float]:
        return x + u * d - v * s, y + v * d + u * s, 2 * z + 0.3

    a, b, c, d = corner(-1, 0), corner(1, 0), corner(1, 1.5), corner(-1, 1.5)
    name = "entrance" if f.is_main_entrance else "terrace"
    return rays.ShadeMesh(element_id=f"{name}-canopy", triangles_floor_m=((a, b, c), (a, c, d)))


def _with_canopy(shell: geometry.SceneBuild, grid: geometry.LatticeBuild) -> geometry.SceneBuild:
    scene = shell.scene
    extra = tuple(
        ShadingElement(
            element_id=m.element_id, shading_class=ShadingClass.ATTACHED, attenuation_permille=FULL
        )
        for m in _canopies(grid)
    )
    shaded = scene.model_copy(update={"shading_elements": (*scene.shading_elements, *extra)})
    return shell.model_copy(update={"scene": shaded})


def _mesh(surface: geometry.Surface) -> rays.ShadeMesh:
    # Грани прямоугольных крыльев выпуклы. Смена единиц без переноса начала по Z.
    *rim, a = [(x / MM, y / MM, z / MM) for x, y, z in surface.vertices_mm]
    return rays.ShadeMesh(
        element_id=surface.element_id, triangles_floor_m=tuple((a, b, c) for b, c in pairwise(rim))
    )


def _options(
    shell: geometry.SceneBuild, grid: geometry.LatticeBuild, inputs: Example
) -> rays.RayOptions:
    frames = tuple(
        rays.SlotFrame(
            slot_id=f.slot_id,
            origin_floor_m=(round(f.point_m[0], 3), round(f.point_m[1], 3), f.point_m[2]),
            outward=f.normal[:2],
            threshold_ulx=inputs.recipe.threshold_ulx,
            local=rays.LocalShade(cols=2, bar_width_permille=45),
        )
        for f in grid.slot_frames
    )
    return rays.RayOptions(
        frames=frames,
        meshes=(*map(_mesh, shell.surfaces), *_canopies(grid)),
        z_floor0_abs_m=shell.scene.z_floor0_abs_m,
        ground_abs_m=0,
        fence_height_m=1.6 if inputs.site.fence_segments else 0,
        azimuths=4,
        elevations=3,
    )


def _effective(row: RayEntry) -> int:
    return (row.flux_ulx - row.class3_shade_ulx) * (FULL - row.local_attenuation_permille) // FULL


def _measure(
    traces: tuple[rays.SlotTrace, ...], delta: int, metric: Callable[[RayTable], int]
) -> tuple[RayTable, int]:
    table = RayTable(delta_ulx=delta, entries=tuple(trace.entry() for trace in traces))
    total = metric(table)
    if type(total) is not int or total != sum(map(_effective, table.entries)):
        raise ValueError("total_flux_ulx расходится с эффективным потоком")
    return table, total


def _check_windows(
    inputs: Example, grid: geometry.LatticeBuild, traces: tuple[rays.SlotTrace, ...]
) -> tuple[rays.HeightAssessment, ...]:
    fixed = {p.slot_id for p in grid.fixed_openings}
    windows = {f.slot_id for f in grid.slot_frames if f.slot_id in fixed and f.sill_m > 0}
    assessments = tuple(
        rays.evaluate_neighbor_uncertainty(t.events, t.threshold_ulx, t.request)
        for t in traces
        if t.request.slot_id in windows
    )
    decoded = geometry.decode_openings(grid, grid.fixed_openings)
    if (
        decoded != inputs.plan.openings
        or not assessments
        or len(assessments) != len(windows)
        or any(a.status is not rays.LightStatus.PASS for a in assessments)
    ):
        raise UncertifiedCase(f"Проверка окон при {inputs.recipe.threshold_ulx} мклк")
    return assessments


@dataclass(frozen=True)
class _Bindings:
    # trace_slots читает из решётки только порядок и ID слотов. Геометрия всех
    # кадров, сеток, пороги и затенение входят в ключ RayOptions целиком.
    ids: tuple[str, ...]
    lattice: CandidateLattice = field(compare=False)


@lru_cache(maxsize=2)
def _trace(
    scene: SceneIR, bindings: _Bindings, site: SiteIR, options: rays.RayOptions
) -> tuple[rays.SlotTrace, ...]:
    return rays.trace_slots(scene, bindings.lattice, site, options)


def _certified(
    inputs: Example,
    shell: geometry.SceneBuild,
    grid: geometry.LatticeBuild,
    metric: Callable[[RayTable], int],
) -> SyntheticCase:
    options = _options(shell, grid, inputs)
    bindings = _Bindings(tuple(s.slot_id for s in grid.lattice.slots), grid.lattice)
    traces = _trace(shell.scene, bindings, inputs.site, options)
    table, total = _measure(traces, options.delta_ulx, metric)
    windows = _check_windows(inputs, grid, traces)
    # Единичная масса единственного проверенного варианта, без оценки остальных кандидатов.
    proof = inference.certify([inference.MassTerm(inference.Region.INNER, 0.0)])
    return SyntheticCase(
        inputs=inputs,
        shell=shell,
        grid=grid,
        options=options,
        table=table,
        total_flux_ulx=total,
        windows=windows,
        certificates=proof,
    )


DEFAULT_RECIPE = Recipe()


def synthesize_case(
    case_seed: int,
    rng: Rng,
    total_flux_ulx: Callable[[RayTable], int],
    recipe: Recipe = DEFAULT_RECIPE,
) -> SyntheticCase:
    """Для повтора передайте свежий make_rng(case_seed) и тот же рецепт."""
    plan = cottage_plan(recipe, rng)
    site = flat_site()
    spec = house_spec(recipe, rng)
    return certify_plan(case_seed, (plan, site, spec), recipe, total_flux_ulx)


def _grid_options(
    plan: PlanIR, site: SiteIR, spec: HouseSpec, shell: geometry.SceneBuild
) -> geometry.LatticeOptions:
    shapes = {}
    rule = get_style_rule(spec.style_profile_id)
    family = ()
    if site.provenance is SiteProvenance.GEOJSON_EXPLICIT:
        family = rule.preferred_window_shapes[:1]
        walls = {w.wall_id: w for w in plan.walls}
        eaves = {w.wing_id: w.eave_height_m for w in plan.wings}
        for o in plan.openings:
            if o.sill_m > 0:
                wall = walls[o.wall_id]
                if o.sill_m >= eaves[wall.wing_id]:
                    shapes[o.opening_id] = _attic_shape(wall, shell, o, rule)
                else:
                    shapes[o.opening_id] = _window_shape(o.sill_m, rule)
    return geometry.LatticeOptions(
        spacing_m=4, shapes=family, fixed_shapes=shapes, corner_margin_m=CORNER_MARGIN_M
    )


def _attic_shape(wall, shell, opening, rule) -> OpeningShape:
    if rule.profile_id in (1, 3, 4, 5, 12):
        profile = head_profile(gable_polygon(WallAxis.along(wall), shell), opening)
        return head_shape(profile) or OpeningShape.RECTANGULAR
    return OpeningShape.OVAL if rule.profile_id == 13 else rule.accent_window_shape


def _window_shape(sill: float, rule) -> OpeningShape:
    if sill < 0.5:
        return OpeningShape.FRENCH
    if sill < 1:
        return rule.preferred_window_shapes[0]
    return OpeningShape.RECTANGULAR


def certify_plan(
    case_seed: int,
    context: tuple[PlanIR, SiteIR, HouseSpec],
    recipe: Recipe,
    total_flux_ulx: Callable[[RayTable], int],
) -> SyntheticCase:
    plan, site, spec = context
    config = geometry.SceneOptions(roof=geometry.RoofOptions(kind=recipe.roof))
    shell = geometry.build_scene(plan, site, spec, config)
    grid = geometry.build_candidate_lattice(
        plan, shell, spec, _grid_options(plan, site, spec, shell)
    )
    inputs = Example(
        seed=case_seed,
        mark=ProvenanceMark.CODE,
        lattice_hash=grid.lattice.lattice_hash,
        plan=plan,
        site=site,
        spec=spec,
        recipe=recipe,
    )
    return _certified(inputs, _with_canopy(shell, grid), grid, total_flux_ulx)
