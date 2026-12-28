"""Итеративная отделка на метрическом плане. Изменения публикуются после проверки."""

from dataclasses import dataclass, replace
from typing import cast

from lume import compiler, contracts, data, inference, ingest, intent, model, rays
from lume.compiler.bindings import wall_lengths
from lume.contracts import detailing, style_registry
from lume.contracts.style_palettes import get_style_rule
from lume.pipeline import corpus, physics
from lume.pipeline.generation import GenerationRequest, Inpainting, Lighting, ProviderMode
from lume.pipeline.run import _compile
from lume.pipeline.selection import select_portfolio


@dataclass(frozen=True)
class RestyleResult:
    compiled: compiler.Compilation
    result: contracts.GenerationResult
    detail_plan: detailing.FacadeDetailPlan
    site: contracts.SiteIR | None
    lighting: Lighting
    sheet: contracts.FacadeSheet
    solution: compiler.Solution

    @property
    def plan(self) -> contracts.PlanIR:
        return self.compiled.context.plan

    @property
    def spec(self) -> contracts.HouseSpec:
        return self.compiled.context.spec

    @property
    def removed_decor_reasons(self) -> tuple[str, ...]:
        return self.sheet.removed_decor_reasons


@dataclass(frozen=True)
class LockedEditResult(RestyleResult):
    pinned_slot_ids: frozenset[str]
    pinned_catalog_ids: frozenset[int]


@dataclass(frozen=True, kw_only=True)
class LockedEditRequest:
    source: RestyleResult
    pinned_slot_ids: frozenset[str] = frozenset()
    pinned_catalog_ids: frozenset[int] = frozenset()
    roof_kind: contracts.RoofKind | None = None
    wing_storeys: tuple[tuple[str, int], ...] = ()
    opening: contracts.PlanOpening | None = None
    overrides: tuple[contracts.UserOverride, ...] = ()
    site: contracts.SiteIR | None = None
    wall: contracts.WallSegment | None = None


def _resolve(plan, rooms, profile, changes):
    rule = get_style_rule(profile)
    parsed = intent.ParsedBrief(
        style_profile_id=profile,
        texture=rule.texture,
        palette=rule.palette,
        wing_storeys=tuple((w.wing_id, w.full_storeys) for w in plan.wings),
        has_attic=any(w.has_attic for w in plan.wings),
        user_overrides=changes,
        clauses=(),
        roof_request=None,
        photo_reference_sha256="",
    )
    context = intent.IntentContext(graph=rooms, north_azimuth_deg=None)
    resolved = intent.resolve_house_spec(parsed, plan, context)
    if isinstance(resolved, intent.IntentRefusal):
        raise ValueError(resolved)
    return resolved


def _solve(ctx):
    compiled = _compile(ctx, compiler.CompileLimits())
    grid = ctx.lattice
    condition = model.build_condition(
        compiled.graph, grid.lattice, compiled.domains, grid.fixed_openings
    )
    outcome = inference.search_trajectories(
        model.AnalyticPrior(condition),
        contracts.make_rng(0),
        inference.SMCOptions(16, 0),
        compiled.problem,
    )
    selected = select_portfolio(compiled, outcome, 1)
    _require(
        bool(selected) and outcome.certificates.z_minus > 0,
        f"Нет подтверждённого решения: {outcome.status}",
    )
    return compiled, selected[0][1]


def _rect(x, y, width, height):
    return tuple(
        contracts.Point2D(x=a, y=b)
        for a, b in ((x, y), (x + width, y), (x + width, y + height), (x, y + height))
    )


def _layers(wing, rule):
    role = detailing.WallZoneRole
    palette = rule.palette
    level = wing.eave_height_m / wing.full_storeys
    layers = [
        (role.PLINTH, 0, 0.35, rule.plinth_material, rule.plinth_color),
        (role.GROUND_STOREY, 0.35, level, palette.primary_material, palette.primary_color),
    ]
    if wing.full_storeys == 2:
        tone = "secondary" if rule.upper_storey_distinct_material else "primary"
        layers.append(
            (
                role.UPPER_STOREY,
                level,
                wing.eave_height_m,
                getattr(palette, tone + "_material"),
                getattr(palette, tone + "_color"),
            )
        )
    return layers


def _zones(plan, rule):
    texture = rule.texture
    widths = wall_lengths(plan)
    wings = {w.wing_id: w for w in plan.wings}
    for wall in plan.walls:
        wing = wings[wall.wing_id]
        for kind, bottom, top, material, color in _layers(wing, rule):
            yield detailing.WallFinishZone(
                corner_phase_m=texture.corner_phase_m,
                orientation=texture.orientation,
                pitch_m=texture.pitch_m,
                color=color,
                material=material,
                polygon_m=_rect(0, bottom, widths[wall.wall_id], top - bottom),
                role=kind,
                wall_id=wall.wall_id,
                zone_id=f"{wall.wall_id}:{kind}",
            )


def _shutter_leaf_width(opening: contracts.PlanOpening) -> float:
    return min(1.2, opening.width_m / 2)


def _probe(plan, opening):
    wall = opening.wall_id
    wing = next(w.wing_id for w in plan.walls if w.wall_id == wall)
    top = next(w.eave_height_m for w in plan.wings if w.wing_id == wing)
    left = opening.offset_m
    right = left + opening.width_m
    others = [
        o
        for o in plan.openings
        if o.wall_id == wall
        and o != opening
        and o.sill_m < opening.sill_m + opening.height_m
        and opening.sill_m < o.sill_m + o.height_m
    ]
    start = max((o.offset_m + o.width_m for o in others if o.offset_m < left), default=0)
    end = min((o.offset_m for o in others if o.offset_m >= left), default=wall_lengths(plan)[wall])
    head = top - opening.sill_m - opening.height_m
    if min(left - start, end - right, head) < 0:
        raise ValueError(f"Проём вне стены или пересекается: {opening.opening_id}")
    return style_registry.SlotGeometryProbe(
        left_pier_m=left - start,
        right_pier_m=end - right,
        required_shutter_m=_shutter_leaf_width(opening),
        head_clearance_m=head,
        required_head_m=0.3,
        sill_height_m=opening.sill_m,
        required_sill_m=0.15,
        span_width_m=end - start,
        required_span_m=opening.width_m + 0.3,
    )


def _capacity(plan, spec):
    items = style_registry.load_style_registry().items
    chosen = set(spec.selected_catalog_item_ids)
    for opening in plan.openings:
        probe = _probe(plan, opening)
        for item in items:
            if item.item_id not in chosen or opening.is_main_entrance:
                continue
            predicate = item.geometry_predicate_id
            fits, reason = style_registry.evaluate_capacity_predicate(predicate, probe)
            if not fits:
                yield detailing.RemovedDecorRecord(
                    catalog_item_id=item.item_id,
                    wall_id=opening.wall_id,
                    target_id=opening.opening_id,
                    predicate_id=predicate.value,
                    reason=reason,
                )


_SHUTTERS = {
    45: detailing.ShutterKind.PANELED,
    46: detailing.ShutterKind.LOUVERED,
    47: detailing.ShutterKind.BOARD_BATTEN,
    48: detailing.ShutterKind.BOARD_BATTEN,
}
_HOODS = {39: detailing.PedimentKind.TRIANGULAR, 40: detailing.PedimentKind.SEGMENTAL_ARCH}


def _joinery(opening, rule, ids, blocked):
    door = opening.is_main_entrance
    shutters = next((_SHUTTERS[i] for i in ids if i in _SHUTTERS), rule.shutter_kind)
    hood = next((_HOODS[i] for i in ids if i in _HOODS), rule.pediment_kind)
    if door or blocked.intersection(_SHUTTERS):
        shutters = detailing.ShutterKind.NONE
    hood = detailing.PedimentKind.NONE if blocked.intersection(_HOODS) else hood
    return detailing.OpeningDetail(
        opening_id=opening.opening_id,
        wall_id=opening.wall_id,
        shape=contracts.OpeningShape.RECTANGULAR,
        is_door=door,
        door_kind=rule.main_door_kind if door else None,
        sash_count=1 if door else 2,
        muntin_cols=rule.texture.muntin_cols,
        muntin_rows=rule.texture.muntin_rows,
        frame_width_m=0.065,
        frame_color=rule.frame_color,
        trim_kind=rule.trim_kind,
        casing_width_m=0.09,
        sill_projection_m=0.12,
        sill_thickness_m=0.05,
        shutter_kind=shutters,
        shutter_leaf_width_m=0
        if shutters == detailing.ShutterKind.NONE
        else _shutter_leaf_width(opening),
        pediment_kind=hood,
        pediment_rise_m=0.25,
        trim_color=rule.trim_color,
        shutter_color=rule.shutter_color,
    )


_KIND = detailing.DecorElementKind
_DECOR = {
    1: _KIND.TIMBER_BEAM_V,
    2: _KIND.TIMBER_BEAM_H,
    3: _KIND.TIMBER_BRACE,
    5: _KIND.PILASTER,
    8: _KIND.QUOIN_RUST,
    9: _KIND.CORNER_BOARD,
    10: _KIND.BELT_COURSE,
    11: _KIND.EAVE_CORNICE,
    16: _KIND.CORBEL_BRACKET,
    18: _KIND.FRIEZE_PANEL,
    54: _KIND.FLOWER_BOX,
}


def _evidence(resolved):
    kinds = {
        style_registry.RecipeOrigin.DIRECT_USER_OVERRIDE: contracts.StyleEvidence.USER_OVERRIDE,
        style_registry.RecipeOrigin.ATTESTED_SOURCE: contracts.StyleEvidence.ATTESTED,
        style_registry.RecipeOrigin.DETERMINISTIC_FALLBACK: contracts.StyleEvidence.INFERRED,
    }
    return {entry.item_id: kinds[entry.origin] for entry in resolved.recipe}


def _placements(plan, resolved, removed):
    evidence = _evidence(resolved)
    p = resolved.spec.palette
    heights = {w.wing_id: w.eave_height_m for w in plan.wings}
    widths = wall_lengths(plan)
    for wall in plan.walls:
        excluded = {r.catalog_item_id for r in removed if r.wall_id == wall.wall_id}
        for item in resolved.spec.selected_catalog_item_ids:
            if item not in _DECOR or item in excluded:
                continue
            height = heights[wall.wing_id]
            vertical = item in (1, 3, 5, 8, 9)
            polygon = (
                _rect(0, 0, 0.18, height)
                if vertical
                else _rect(0, height - 0.15, widths[wall.wall_id], 0.15)
            )
            yield detailing.DecorPlacement(
                decor_id=f"{wall.wall_id}:{item}",
                catalog_item_id=item,
                wall_id=wall.wall_id,
                kind=_DECOR[item],
                polygon_m=polygon,
                projection_m=0.06,
                material=p.accent_material,
                color=p.accent_color,
                style_evidence=evidence[item],
            )


def _details(plan, resolved):
    spec = resolved.spec
    rule = get_style_rule(spec.style_profile_id)
    removed = tuple(_capacity(plan, spec))
    details = tuple(
        _joinery(
            o,
            rule,
            resolved.hard_catalog_ids,
            {r.catalog_item_id for r in removed if r.target_id == o.opening_id},
        )
        for o in plan.openings
    )
    return detailing.FacadeDetailPlan(
        finish_zones=tuple(_zones(plan, rule)),
        opening_details=details,
        decor_placements=tuple(_placements(plan, resolved, removed)),
        removed_decor=removed,
        attached_volumes=(),
        roof_stacks_3d=(),
        plinth_color=rule.plinth_color,
        plinth_material=rule.plinth_material,
        roof_color=rule.roof_color,
        roof_material=rule.roof_material,
        style_label=rule.label,
        style_profile_id=rule.profile_id,
        house_id=spec.house_id,
    )


def _publish(ctx, details, site, lighting):
    compiled, solution = _solve(ctx)
    reasons = tuple(f"{r.catalog_item_id}/{r.target_id}: {r.reason}" for r in details.removed_decor)
    sheet = solution.sheet.model_copy(update={"removed_decor_reasons": reasons})
    return RestyleResult(compiled, solution.result, details, site, lighting, sheet, solution)


def restyle_house(
    compiled_or_case: compiler.Compilation | data.SyntheticCase,
    target_profile_id: int,
    overrides: tuple[contracts.UserOverride, ...] = (),
) -> RestyleResult:
    """У Compilation уже есть таблица лучей, но участок хранится только в исходном примере."""
    source = compiled_or_case
    site = None
    lighting = Lighting()
    if isinstance(source, data.SyntheticCase):
        ctx = corpus._context(source)
        site = source.inputs.site
        options = source.options
        lighting = Lighting(
            threshold_ulx=source.recipe.threshold_ulx,
            attached=options.meshes[len(source.shell.surfaces) :],
            local=options.frames[0].local,
            azimuths=options.azimuths,
            elevations=options.elevations,
        )
    else:
        ctx = source.context
    resolved = _resolve(ctx.plan, ctx.rooms, target_profile_id, overrides)
    details = _details(ctx.plan, resolved)
    return _publish(replace(ctx, spec=resolved.spec), details, site, lighting)


def _walls(request):
    walls = request.source.plan.walls
    patch = request.wall
    _require(patch is None or patch.wall_id in {w.wall_id for w in walls}, "Неизвестная стена")
    revised = tuple(patch if patch is not None and w.wall_id == patch.wall_id else w for w in walls)
    locked = {request.source.compiled.slots[key].frame.wall_id for key in request.pinned_slot_ids}
    _require(
        all(a == b or a.wall_id not in locked for a, b in zip(walls, revised, strict=True)),
        "Перемещение стены с закреплённым слотом",
    )
    return revised


def _updated_plan(request):
    base = request.source
    plan = base.plan
    floors = dict(request.wing_storeys)
    frames = {f.slot_id: f.opening_id for f in base.compiled.context.lattice.slot_frames}
    if not request.pinned_slot_ids <= frames.keys() or not request.pinned_catalog_ids.issubset(
        base.spec.selected_catalog_item_ids
    ):
        raise ValueError("Неизвестный замок")
    if floors.keys() - {w.wing_id for w in plan.wings} or len(floors) != len(request.wing_storeys):
        raise ValueError("Неизвестное или повторное крыло")
    wings = []
    for w in plan.wings:
        n = floors[w.wing_id] if w.wing_id in floors else w.full_storeys
        wings.append(
            contracts.WingSpec.model_validate(
                w.model_dump()
                | dict(full_storeys=n, eave_height_m=w.eave_height_m * n / w.full_storeys)
            )
        )
    openings = {o.opening_id: o for o in plan.openings}
    replacement = request.opening
    if replacement is not None:
        key = replacement.opening_id
        if key not in openings or key in {frames[s] for s in request.pinned_slot_ids}:
            raise ValueError("Проём отсутствует или заблокирован")
        openings[key] = contracts.PlanOpening.model_validate(replacement.model_dump())
    return plan.model_copy(
        update=dict(wings=tuple(wings), openings=tuple(openings.values()), walls=_walls(request))
    )


def _pinned(request, details):
    ids = request.pinned_catalog_ids
    previous = request.source.detail_plan
    if any(
        r.catalog_item_id in ids and r not in previous.removed_decor for r in details.removed_decor
    ):
        raise ValueError("Заблокированный декор больше не помещается")
    preserved = tuple(p for p in previous.decor_placements if p.catalog_item_id in ids)
    fresh = tuple(p for p in details.decor_placements if p.catalog_item_id not in ids)
    return details.model_copy(update={"decor_placements": fresh + preserved})


def _require(condition: bool, message: str):
    if not condition:
        raise ValueError(message)


def _rebuild(request, plan, resolved):
    base = request.source
    site = request.site if request.site is not None else base.site
    _require(site is not None, "Для новой трассировки необходим исходный участок")
    ctx = base.compiled.context
    source = ingest.PlanInput(
        plan=plan,
        room_graph=ctx.rooms,
        warnings=(),
        door_opening_ids=frozenset(o.opening_id for o in plan.openings if o.is_main_entrance),
    )
    roof = request.roof_kind if request.roof_kind is not None else ctx.scene.scene.roof_kind
    house = physics.House(
        source, site, resolved.model_copy(update={"roof_request": roof}), base.lighting
    )
    run = GenerationRequest(
        plan=plan.model_dump_json().encode(),
        mode=plan.mode,
        provider_mode=ProviderMode.ANALYTIC_PRIOR,
        mask=Inpainting(reference=base.solution, slots=request.pinned_slot_ids),
        brief="",
        seed=0,
    )
    assessed = physics.assess(run, house)
    _require(
        isinstance(assessed, physics.Assessment)
        and all(a.status is not rays.LightStatus.QUERY for a in assessed.light),
        str(assessed) if not isinstance(assessed, physics.Assessment) else "Неопределённый свет",
    )
    return cast(physics.Assessment, assessed).context, site


def edit_house_locked(request: LockedEditRequest) -> LockedEditResult:
    """Пересчитать сцену и сертификаты после локальной правки."""
    base = request.source
    plan = _updated_plan(request)
    changes = base.spec.user_overrides + request.overrides
    resolved = _resolve(plan, base.compiled.context.rooms, base.spec.style_profile_id, changes)
    _require(
        request.pinned_catalog_ids.issubset(resolved.spec.selected_catalog_item_ids),
        "Правка исключает закреплённый элемент",
    )
    details = _pinned(request, _details(plan, resolved))
    ctx, site = _rebuild(request, plan, resolved)
    result = _publish(ctx, details, site, base.lighting)
    return LockedEditResult(
        result.compiled,
        result.result,
        details,
        site,
        base.lighting,
        result.sheet,
        result.solution,
        request.pinned_slot_ids,
        request.pinned_catalog_ids,
    )
