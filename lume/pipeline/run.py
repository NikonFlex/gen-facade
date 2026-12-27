"""Сборка ветви решётки, поиск с явным источником логитов и выпуск портфеля."""

from dataclasses import replace
from typing import cast

from lume import cad, compiler, contracts, geometry, inference, ingest, intent, model, rays
from lume.compiler import graph
from lume.compiler.factors import factors_for

from .generation import GenerationRequest, Portfolio, ProviderMode
from .physics import Assessment, House, assess, triangles
from .selection import select_portfolio

type Refusal = ingest.InputRefusal | intent.IntentRefusal


def _read(request: GenerationRequest) -> House | Refusal:
    source = ingest.ingest_plan_input(
        request.plan, request.input_format, request.mode, request.plan_options
    )
    if isinstance(source, ingest.InputRefusal):
        return source
    site = ingest.ingest_site(request.site)
    if isinstance(site, ingest.InputRefusal):
        return site
    plan = source.plan
    parsed = intent.parse_brief(request.brief, plan, request.dialogue)
    if isinstance(parsed, intent.IntentRefusal):
        return parsed
    context = intent.IntentContext(
        graph=source.room_graph, north_azimuth_deg=site.north_azimuth_deg
    )
    resolved = intent.resolve_house_spec(parsed, plan, context)
    if isinstance(resolved, intent.IntentRefusal):
        return resolved
    floors = {w.wing_id: w.full_storeys for w in plan.wings}
    if floors != dict(resolved.wing_storeys) or resolved.spec.has_attic != any(
        w.has_attic for w in plan.wings
    ):
        return intent.IntentRefusal(reason=intent.Reason.STOREYS, fields=("wings",))
    return House(source, site, resolved, request.lighting)


def _provider(
    request: GenerationRequest, compiled: compiler.Compilation
) -> contracts.LogitProvider:
    grid = compiled.context.lattice
    condition = model.build_condition(
        compiled.graph, grid.lattice, compiled.domains, grid.fixed_openings
    )
    if request.provider_mode is ProviderMode.ANALYTIC_PRIOR:
        return model.AnalyticPrior(condition)
    if request.checkpoint is None:
        raise model.CheckpointError(model.CheckpointReason.MISSING)
    network = model.load_checkpoint(request.checkpoint, request.expected_sha256)
    if network.config.architecture.value != request.provider_mode.value:
        raise model.CheckpointError(model.CheckpointReason.FORMAT)
    return network.to(request.device).bind(condition)


def _stop(house: House, assessment: Assessment, event: contracts.SearchEvent) -> Portfolio:
    running = contracts.advance_search_status(
        contracts.SearchStatus.QUEUED, contracts.SearchEvent.START
    )
    ctx = assessment.context
    result = contracts.GenerationResult(
        search_status=contracts.advance_search_status(running, event),
        site_provenance=ctx.provenance,
        insolation_certified=False,
        z_minus=0,
        z_plus_max=1,
        portfolio_sheet_ids=(),
        quickxplain_core=(),
        uncertainty_kinds=frozenset(
            a.uncertainty for a in assessment.light if a.uncertainty is not None
        ),
        lattice_hash=ctx.lattice.lattice.lattice_hash,
    )
    return Portfolio(result=result, resolved=house.resolved, assessments=assessment.light)


def roof_triangles(shell: geometry.SceneBuild):
    return tuple(
        face
        for surface in shell.surfaces
        if surface.kind is geometry.SurfaceKind.ROOF
        for face in triangles(surface)
    )


def _export(
    request: GenerationRequest,
    house: House,
    shell: geometry.SceneBuild,
    solutions: tuple[compiler.Solution, ...],
) -> tuple[contracts.ExportManifest, ...]:
    if request.export_dir is None:
        return ()
    manifests = []
    for solution in solutions:
        sheet = cast(contracts.FacadeSheet, solution.sheet)
        inputs = cad.ExportInputs(
            plan=cast(contracts.PlanIR, solution.plan),
            door_opening_ids=house.source.door_opening_ids,
            terrain_profiles={p.wall_id: p.knots for p in shell.profiles},
            wall_thickness_m=request.wall_thickness_m,
            roof_triangles=roof_triangles(shell),
            stack_bases=dict(request.sheet_options.stack_bases),
            details=solution.details,
            lighting_mode=request.lighting_mode,
            yard=request.yard,
            font_bytes=request.font_bytes,
        )
        folder = request.export_dir / sheet.sheet_id
        manifests.append(cad.export_package(sheet, shell.scene, inputs, folder))
    return tuple(manifests)


def _finish(
    request: GenerationRequest, house: House, assessment: Assessment, compiled: compiler.Compilation
) -> Portfolio:
    options = inference.SMCOptions(request.particles, request.seed, budget=request.budget)
    outcome = inference.search_trajectories(
        _provider(request, compiled), contracts.make_rng(request.seed), options, compiled.problem
    )
    selected = select_portfolio(compiled, outcome, request.k, request.sheet_options)
    solutions = tuple(solution for _, solution in selected)
    manifests = ()
    if solutions:
        first = solutions[0].result
        ids = tuple(s.result.portfolio_sheet_ids[0] for s in solutions)
        result = contracts.GenerationResult.model_validate(
            first.model_dump() | {"portfolio_sheet_ids": ids}
        )
        manifests = _export(request, house, compiled.context.scene, solutions)
    else:
        # Без прошедших проверку частиц положительная оценка ДП не даёт листа.
        stopped = replace(outcome, batch=None)
        result = compiler.compile_solution(compiled, stopped, options=request.sheet_options).result
    return Portfolio(
        result=result,
        resolved=house.resolved,
        assessments=assessment.light,
        compiled=compiled,
        outcome=outcome,
        solutions=solutions,
        manifests=manifests,
    )


def _compile(ctx: compiler.CompileContext, limits: compiler.CompileLimits) -> compiler.Compilation:
    compiled = compiler.compile_constraints(ctx, limits)
    # Невместимый кандидат остаётся в пуле третьего такта, но не может быть
    # свидетелем минимального горизонта крыла в первом такте.
    reachable = {
        (slot.frame.wing_id, slot.rise(i))
        for slot in compiled.slots.values()
        if slot.fixed is None
        for i, allowed in enumerate(slot.allowed)
        if allowed
    }
    horizons = {}
    for wing, levels in compiled.horizons.items():
        live = tuple(z for z in levels if (wing, z) in reachable)
        horizons[wing] = live if live else levels
    if horizons == compiled.horizons:
        return compiled
    domains = compiled.domains | {key: len(v) for key, v in horizons.items()}
    factors = factors_for(compiled.context, compiled.slots, compiled.targets)
    narrowed = replace(factors, domains=domains, horizons=horizons)
    problem = graph._problem(compiled.context, compiled.targets, narrowed, limits)
    return replace(compiled, domains=domains, horizons=horizons, problem=problem)


def generate_portfolio(request: GenerationRequest) -> Portfolio | Refusal:
    """Результат включает исходную трассу поиска. Экспорт — в export_dir/<sheet_id>/."""
    house = _read(request)
    if not isinstance(house, House):
        return house
    assessment = assess(request, house)
    if not isinstance(assessment, Assessment):
        return assessment
    if any(a.status is rays.LightStatus.QUERY for a in assessment.light):
        return _stop(house, assessment, contracts.SearchEvent.REQUEST_INPUT)
    try:
        compiled = _compile(assessment.context, request.limits)
    except MemoryError:
        return _stop(house, assessment, contracts.SearchEvent.CANCEL)
    except ValueError as exc:
        return ingest.InputRefusal(code=contracts.RefusalCode.INVALID_PLAN, reason=str(exc))
    return _finish(request, house, assessment, compiled)
