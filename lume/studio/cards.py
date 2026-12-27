"""Неизменяемые снимки поиска. Студия не управляет переходами конвейера."""

from html import escape
from math import isfinite
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from lume.contracts import (
    TERMINAL_SEARCH_STATUSES,
    GenerationResult,
    RefusalCode,
    SearchStatus,
    StyleEvidence,
)
from lume.contracts.style_registry import CellEvidenceCode, RecipeOrigin, ResolvedRecipeEntry
from lume.inference import Decision


class Snapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)


class Waiting(Snapshot):
    status: SearchStatus

    @model_validator(mode="after")
    def check_wait(self) -> Self:
        if self.status in TERMINAL_SEARCH_STATUSES:
            raise ValueError("Ожидался нетерминальный статус")
        return self


class HeightQuery(Snapshot):
    neighbor_id: str = Field(min_length=1)
    critical_height_m: float = Field(ge=0)


class RunCard(Snapshot):
    result: GenerationResult
    z_plus_mask: float
    decision: Decision | None = None
    detail: str = ""
    query: HeightQuery | None = None
    recipe: tuple[ResolvedRecipeEntry, ...] = ()

    @model_validator(mode="after")
    def check_card(self) -> Self:
        status = self.result.search_status
        upper = self.result.z_plus_max
        if not isfinite(upper) or not self.result.z_minus <= self.z_plus_mask <= upper:
            raise ValueError("Нарушен порядок сертификатов")
        if status is SearchStatus.CERTIFICATE_INCONCLUSIVE and self.z_plus_mask == 0:
            raise ValueError("Нулевая маска исключает неопределённый сертификат")
        if status is SearchStatus.INFEASIBLE_ON_LATTICE and self.z_plus_mask > 0:
            raise ValueError("Нет доказательства неразрешимости")
        if self.query is not None and status is not SearchStatus.NEEDS_INPUT:
            raise ValueError("Запрос данных вне NEEDS_INPUT")
        if self.decision is not None and (
            self.decision is not Decision.BUDGET_EXHAUSTED or status is not SearchStatus.CANCELLED
        ):
            raise ValueError("Допустима только причина исчерпания бюджета при отмене")
        _check_recipe(self.recipe)
        return self


def _check_recipe(recipe: tuple[ResolvedRecipeEntry, ...]) -> None:
    if len({item.item_id for item in recipe}) != len(recipe):
        raise ValueError("Повтор позиции рецепта")
    for item in recipe:
        confirmed = item.evidence in (CellEvidenceCode.ATTESTED_E, CellEvidenceCode.ATTESTED_V)
        if item.origin is not RecipeOrigin.DIRECT_USER_OVERRIDE and (
            confirmed != (item.origin is RecipeOrigin.ATTESTED_SOURCE)
        ):
            raise ValueError("Источник не соответствует подтверждению позиции")


def _style(item: ResolvedRecipeEntry) -> str:
    match item.origin:
        case RecipeOrigin.ATTESTED_SOURCE:
            label = item.evidence.name
        case RecipeOrigin.DETERMINISTIC_FALLBACK:
            label = item.origin.name
        case RecipeOrigin.DIRECT_USER_OVERRIDE:
            label = StyleEvidence.USER_OVERRIDE.name
    return f"<li>#{item.item_id} · {label} · {item.evidence.value}</li>"


_EXPLANATIONS = {
    RefusalCode.INVALID_PLAN: "Ошибка плана",
    RefusalCode.INVALID_SITE: "Ошибка участка",
    RefusalCode.INVALID_SPEC: "Ошибка параметров дома",
    RefusalCode.INFEASIBLE: "На решётке нет решения",
    RefusalCode.CERTIFICATE_INCONCLUSIVE: "Сертификат не определён",
    RefusalCode.NEEDS_INPUT: "Нужно уточнить входные данные",
    RefusalCode.BUDGET_EXCEEDED: "Исчерпан бюджет поиска",
}


def _refusal(code: RefusalCode) -> str:
    return f"<p>{code.value} · {_EXPLANATIONS[code]}</p>"


def _outcome(card: RunCard) -> str:
    result = card.result
    match result.search_status:
        case SearchStatus.COMPLETED:
            return escape(", ".join(result.portfolio_sheet_ids))
        case SearchStatus.CERTIFICATE_INCONCLUSIVE:
            return _refusal(RefusalCode.CERTIFICATE_INCONCLUSIVE)
        case SearchStatus.INFEASIBLE_ON_LATTICE:
            core = escape(", ".join(result.quickxplain_core))
            return (
                _refusal(RefusalCode.INFEASIBLE) + f"QuickXPlain · {core} · {result.lattice_hash}"
            )
        case SearchStatus.NEEDS_INPUT:
            kinds = ", ".join(sorted(result.uncertainty_kinds))
            return _refusal(RefusalCode.NEEDS_INPUT) + kinds
    if card.decision is Decision.BUDGET_EXHAUSTED:
        return card.decision.name + _refusal(RefusalCode.BUDGET_EXCEEDED)
    return "Поиск отменён"


type Run = RunCard | Waiting | RefusalCode


def render_run(run: Run) -> str:
    if isinstance(run, RefusalCode):
        return _refusal(run)
    if isinstance(run, Waiting):
        label = "PENDING · " if run.status is SearchStatus.QUEUED else ""
        return f"<article>{label}{run.status.name}</article>"
    result = run.result
    query = ""
    if run.query is not None:
        name = escape(run.query.neighbor_id)
        query = f"<p>Active Height Query · {name} · {run.query.critical_height_m} м</p>"
    evidence = "".join(_style(item) for item in run.recipe)
    return (
        f"<article><h2>{result.search_status.name}</h2>{_outcome(run)}"
        f"<p>{escape(run.detail)}</p><p>Z- = {result.z_minus} · Z+_mask = {run.z_plus_mask}"
        f" · Z+_max = {result.z_plus_max}</p>{query}<ul>{evidence}</ul></article>"
    )


def _neural(item, compiled, arch):
    from lume import contracts, inference, model
    from lume.pipeline.selection import select_portfolio

    grid = compiled.context.lattice
    condition = model.build_condition(
        compiled.graph, grid.lattice, compiled.domains, grid.fixed_openings
    )
    network = model.build_model(model.ModelConfig.compact(arch), contracts.make_rng(item.seed))
    provider = network.eval().bind(condition)
    options = inference.SMCOptions(particles=4, seed=item.seed)
    outcome = inference.search_trajectories(
        provider, contracts.make_rng(item.seed), options, compiled.problem
    )
    return select_portfolio(compiled, outcome, 1)[0][1]


def _facade(item, plan, sheet, details):
    from lume.cad import drawing
    from lume.cad.model import Lighting, elevations
    from lume.pipeline import showcase

    rich = item.rich_case
    snapshot = item.model_copy(update=dict(plan=plan, details=details))
    inputs = showcase._inputs(rich, snapshot, Lighting.DAY).model_copy(
        update=dict(
            stack_bases={},
            door_opening_ids=frozenset(o.opening_id for o in details.opening_details if o.is_door),
        )
    )
    views = elevations(sheet, rich.case.shell.scene, inputs)
    return drawing.svg(drawing.pages(sheet, inputs, views)[0])


def _lab_input(item):
    """Фиксируем входной фасад. На остальных стенах методы сами размещают окна."""
    from lume import metrics_core
    from lume.data.synth import certify_plan
    from lume.pipeline import showcase

    rich = item.rich_case
    source = rich.case.inputs
    front = source.plan.walls[0].wall_id
    fixed = tuple(o for o in source.plan.openings if o.wall_id == front)
    plan = source.plan.model_copy(update=dict(openings=fixed))
    case = certify_plan(
        item.seed, (plan, source.site, source.spec), source.recipe, metrics_core.total_flux_ulx
    )
    doors = {
        o.opening_id: rich.door_kinds[o.opening_id]
        for o in fixed
        if o.opening_id in rich.door_kinds
    }
    rich = rich.model_copy(update=dict(case=case, door_kinds=doors))
    compiled = showcase._compile(rich)
    solution = showcase._solve(rich, compiled)
    return snapshot(rich, compiled, solution), compiled


def lab_results(item):
    from lume import model
    from lume.pipeline import baselines, showcase

    item, compiled = _lab_input(item)
    for name, arch in (
        ("Multi-Wall MaskGIT", model.Architecture.MASKGIT),
        ("AR", model.Architecture.AR),
    ):
        sol = _neural(item, compiled, arch)
        yield (
            name,
            _facade(item, sol.plan, sol.sheet, sol.details),
            showcase._metrics(compiled, sol),
        )
    views = showcase.render_showcase_views(item)
    yield "AnalyticPrior", views["facade.svg"], item.metrics
    source = item.rich_case.case.inputs
    for name, method in (
        ("Rule-based", baselines.run_rule_based_baseline),
        ("Random valid", baselines.run_random_valid_baseline),
        ("Raster+Vectorize", baselines.run_raster_vectorize_baseline),
    ):
        r = method(source.plan, source.site, source.spec, item.seed)
        yield name, _facade(item, r.plan_with_openings, r.sheet, r.details), r.metrics


def snapshot(rich, compiled, solution):
    from uuid import uuid4

    from lume.pipeline import showcase

    spec = compiled.context.spec
    yard = rich.yard
    return showcase.ShowcaseHouse(
        house_id=uuid4().hex,
        seed=rich.case.inputs.seed,
        rich_case=rich,
        result=solution.result,
        z_plus_mask=solution.z_plus_mask,
        style_label=solution.details.style_label,
        style_profile_id=spec.style_profile_id,
        has_attic=spec.has_attic,
        full_storeys=spec.full_storeys,
        plan=solution.plan,
        contour_shape=solution.plan.contour_shape,
        sheet=solution.sheet,
        roof_kind=solution.sheet.roof_kind,
        details=solution.details,
        yard_priority=yard.priority,
        terrain_mode=yard.terrain_mode,
        parcel_shape=yard.parcel_shape,
        metrics=showcase._metrics(compiled, solution),
        passports=showcase._passports(rich, solution),
    )


def build_custom(seed, options):
    from lume import contracts, data, metrics_core
    from lume.pipeline import showcase

    rich = data.synthesize_rich_house(
        seed, contracts.make_rng(seed), metrics_core.total_flux_ulx, options
    )
    compiled = showcase._compile(rich)
    return snapshot(rich, compiled, showcase._solve(rich, compiled))


def revised(item, style, locks):
    from dataclasses import replace

    from lume.data.houses import _stacks
    from lume.pipeline import editing, showcase

    rich = item.rich_case
    ctx = showcase._compile(rich).context
    case = rich.case.model_copy(update=dict(grid=ctx.lattice, table=ctx.rays))
    base = editing.restyle_house(case, style)
    if locks:
        base = editing.edit_house_locked(editing.LockedEditRequest(source=base, **locks))
    compiled = base.compiled
    ctx = compiled.context
    inputs = case.inputs.model_copy(update=dict(spec=ctx.spec, plan=ctx.plan))
    case = case.model_copy(
        update=dict(inputs=inputs, shell=ctx.scene, grid=ctx.lattice, table=ctx.rays)
    )
    stacks, bases = _stacks(case)
    updated = rich.model_copy(update=dict(case=case, roof_stacks=stacks, stack_bases=bases))
    sol = showcase._solve(updated, compiled)
    if locks:
        sol = replace(
            sol,
            details=sol.details.model_copy(
                update=dict(decor_placements=base.detail_plan.decor_placements)
            ),
        )
    return snapshot(updated, compiled, sol)


def measure(item, svg):
    from hashlib import sha256

    from lume import contracts, data

    rich = item.rich_case
    height = item.plan.wings[0].eave_height_m
    ridge = height + rich.case.shell.roofs[0].rise_mm / 1000
    contour = tuple(contracts.Point2D(x=x, y=y) for x, y in ((0, height), (4, ridge), (8, height)))
    return data.FacadeMarkupSheet(
        sheet_id=item.house_id,
        image_sha256=sha256(svg).hexdigest(),
        style_profile_id=item.style_profile_id,
        walls=item.plan.walls,
        openings=_marks(item),
        stacks=_stack_marks(item),
        full_storeys=item.full_storeys,
        has_attic=item.has_attic,
        eave_height_m=height,
        ridge_height_m=ridge,
        roof_kind=item.roof_kind,
        roof_contour=contour,
        wall_color=rich.case.inputs.spec.palette.primary_color,
    )


def _marks(item):
    from lume import data

    rich = item.rich_case
    details = {d.opening_id: d for d in item.details.opening_details}
    return tuple(
        data.OpeningMark(
            **o.model_dump(),
            storey=1 + int(o.sill_m >= 3),
            shape=details[o.opening_id].shape,
            is_door=o.opening_id in rich.door_kinds,
            trim_kind=details[o.opening_id].trim_kind,
        )
        for o in item.plan.openings
    )


def _stack_marks(item):
    from lume import data

    return tuple(
        data.StackMark(
            x_m=s.center_xy_m.x,
            y_m=s.base_z_m,
            width_m=s.width_m,
            height_m=s.height_above_roof_m,
            kind=s.kind,
        )
        for s in item.details.roof_stacks_3d
    )
