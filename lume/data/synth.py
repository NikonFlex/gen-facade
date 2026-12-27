"""Сертификат одной фиксированной раскладки для диффузного света на свободном участке."""

from collections.abc import Callable
from itertools import pairwise

from pydantic import BaseModel

from lume import geometry, inference, rays
from lume.contracts import (
    RayEntry,
    RayTable,
    Rng,
    ShadingClass,
    ShadingElement,
)
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.migration_registry import ProvenanceMark
from lume.data.cottages import cottage_plan, flat_site, house_spec
from lume.data.records import Example, Recipe
from lume.geometry.terrain import MM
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


_CANOPY = ShadingElement(
    element_id="entrance-canopy", shading_class=ShadingClass.ATTACHED, attenuation_permille=FULL
)


def _with_canopy(shell: geometry.SceneBuild) -> geometry.SceneBuild:
    scene = shell.scene
    shaded = scene.model_copy(update={"shading_elements": (*scene.shading_elements, _CANOPY)})
    return shell.model_copy(update={"scene": shaded})


def _mesh(surface: geometry.Surface) -> rays.ShadeMesh:
    # Грани прямоугольных крыльев выпуклы. Смена единиц без переноса начала по Z.
    a, *rim = [(x / MM, y / MM, z / MM) for x, y, z in surface.vertices_mm]
    return rays.ShadeMesh(
        element_id=surface.element_id, triangles_floor_m=tuple((a, b, c) for b, c in pairwise(rim))
    )


def _options(
    shell: geometry.SceneBuild, grid: geometry.LatticeBuild, recipe: Recipe
) -> rays.RayOptions:
    a, b, c, d = (-1.0, 0.0, 2.4), (1.0, 0.0, 2.4), (1.0, -1.5, 2.4), (-1.0, -1.5, 2.4)
    canopy = rays.ShadeMesh(element_id=_CANOPY.element_id, triangles_floor_m=((a, b, c), (a, c, d)))
    frames = tuple(
        rays.SlotFrame(
            slot_id=f.slot_id,
            origin_floor_m=f.point_m,
            outward=f.normal[:2],
            threshold_ulx=recipe.threshold_ulx,
            local=rays.LocalShade(cols=2, bar_width_permille=45),
        )
        for f in grid.slot_frames
    )
    return rays.RayOptions(
        frames=frames,
        meshes=(*map(_mesh, shell.surfaces), canopy),
        z_floor0_abs_m=shell.scene.z_floor0_abs_m,
        ground_abs_m=0,
        fence_height_m=0,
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
    windows = {f.slot_id for f in grid.slot_frames if f.slot_id in fixed and not f.is_main_entrance}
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


def _certified(
    inputs: Example,
    shell: geometry.SceneBuild,
    grid: geometry.LatticeBuild,
    metric: Callable[[RayTable], int],
) -> SyntheticCase:
    options = _options(shell, grid, inputs.recipe)
    traces = rays.trace_slots(shell.scene, grid.lattice, inputs.site, options)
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
    config = geometry.SceneOptions(roof=geometry.RoofOptions(kind=recipe.roof))
    shell = _with_canopy(geometry.build_scene(plan, site, spec, config))
    grid = geometry.build_candidate_lattice(plan, shell, spec, geometry.LatticeOptions(spacing_m=4))
    inputs = Example(
        seed=case_seed,
        mark=ProvenanceMark.CODE,
        lattice_hash=grid.lattice.lattice_hash,
        plan=plan,
        site=site,
        spec=spec,
        recipe=recipe,
    )
    return _certified(inputs, shell, grid, total_flux_ulx)
