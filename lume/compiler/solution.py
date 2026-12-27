"""Проверка меры, выбранного пути и физики перед выдачей листа."""

from dataclasses import dataclass
from math import isfinite

from lume import contracts, inference
from lume.compiler.drawing import Drawing, SheetOptions, draw
from lume.compiler.graph import Compilation
from lume.metrics_core import SheetScore, WindowSample, score_sheet

_EVENTS = {
    inference.Decision.COMPLETED: contracts.SearchEvent.COMPLETE,
    inference.Decision.CERTIFICATE_INCONCLUSIVE: contracts.SearchEvent.INCONCLUSIVE,
    inference.Decision.INFEASIBLE: contracts.SearchEvent.PROVE_INFEASIBLE,
    inference.Decision.BUDGET_EXHAUSTED: contracts.SearchEvent.CANCEL,
}


@dataclass(frozen=True, slots=True)
class Solution:
    result: contracts.GenerationResult
    decision: inference.Decision
    z_plus_mask: float
    plan: contracts.PlanIR | None = None
    sheet: contracts.FacadeSheet | None = None
    score: SheetScore | None = None
    json_bytes: bytes | None = None
    svg_bytes: bytes | None = None
    details: contracts.FacadeDetailPlan | None = None


def _result(
    compiled: Compilation,
    outcome: inference.SearchOutcome,
    decision: inference.Decision,
    portfolio: tuple[str, ...],
) -> contracts.GenerationResult:
    running = contracts.advance_search_status(
        contracts.SearchStatus.QUEUED, contracts.SearchEvent.START
    )
    ctx = compiled.context
    return contracts.GenerationResult(
        search_status=contracts.advance_search_status(running, _EVENTS[decision]),
        site_provenance=ctx.provenance,
        insolation_certified=False,
        z_minus=outcome.certificates.z_minus,
        z_plus_max=outcome.certificates.z_plus_max,
        portfolio_sheet_ids=portfolio,
        uncertainty_kinds=frozenset(),
        lattice_hash=ctx.lattice.lattice.lattice_hash,
        quickxplain_core=outcome.core,
    )


def _selected(compiled: Compilation, batch: contracts.SampleBatch, index: int) -> dict[str, int]:
    cert = compiled.problem.certificates
    if (
        not 0 <= index < len(batch.trajectories)
        or len(batch.log_weights) != len(batch.trajectories)
        or not isfinite(batch.log_weights[index])
        or (batch.z_minus, batch.z_plus_mask, batch.z_plus_max)
        != (cert.z_minus, cert.z_plus_mask, cert.z_plus_max)
    ):
        raise ValueError("Нет частицы с положительным конечным весом и данным сертификатом")
    return batch.trajectories[index]


def _verify(compiled: Compilation, drawing: Drawing) -> SheetScore:
    ctx = compiled.context
    windows = tuple(
        WindowSample(k, opening, s.frame.storey, ctx.observers[k], ctx.views[k])
        for (k, s), opening in zip(compiled.slots.items(), drawing.plan.openings, strict=True)
    )
    return score_sheet(drawing.sheet, ctx.rays, windows, compiled.targets)


_DEFAULT_SHEET = SheetOptions()


def compile_solution(
    compiled: Compilation,
    outcome: inference.SearchOutcome,
    index: int = 0,
    options: SheetOptions = _DEFAULT_SHEET,
) -> Solution:
    cert = outcome.certificates
    proof = compiled.problem.conflict
    if cert != compiled.problem.certificates or (
        outcome.status is inference.Decision.INFEASIBLE
        and (cert.z_plus_mask != 0 or proof is None or proof.feasible(outcome.core))
    ):
        raise ValueError("Сертификаты поиска не соответствуют графу")
    decision = outcome.status
    batch = outcome.batch
    if decision is not inference.Decision.COMPLETED or batch is None:
        # Независимый положительный сертификат может опередить прекращённую выборку.
        if decision is inference.Decision.COMPLETED:
            decision = inference.Decision.BUDGET_EXHAUSTED
        return Solution(_result(compiled, outcome, decision, ()), decision, cert.z_plus_mask)
    path = _selected(compiled, batch, index)
    return _completed(compiled, outcome, path, options)


def _require_valid(valid: bool, reason: str) -> None:
    if not valid:
        raise ValueError(reason)


def _completed(
    compiled: Compilation,
    outcome: inference.SearchOutcome,
    path: dict[str, int],
    options: SheetOptions,
) -> Solution:
    _require_valid(compiled.problem.log_potential(3, path) == 0, "Недопустимая траектория")
    drawing = draw(compiled, path, options)
    score = _verify(compiled, drawing)
    _require_valid(score.full, "Не прошла физическая сверка готового листа")
    result = _result(compiled, outcome, outcome.status, (drawing.sheet.sheet_id,))
    return Solution(
        result,
        outcome.status,
        outcome.certificates.z_plus_mask,
        drawing.plan,
        drawing.sheet,
        score,
        drawing.model_dump_json().encode(),
        drawing.svg(),
        drawing.details,
    )
