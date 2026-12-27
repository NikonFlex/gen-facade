"""Общий отбор для выдачи листов и E-шага Portfolio ReST-EM."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from math import isfinite

from lume import compiler, contracts, inference, metrics_core

type Layout = tuple[tuple[float, float, contracts.OpeningShape], ...]
type Selection = tuple[tuple[int, compiler.Solution], ...]


def _quality(score: metrics_core.SheetScore) -> tuple[float, ...]:
    # Отклонение отсутствует, если на стене нет сравнимых рядов или осей.
    return (
        0.0 if score.horizon_error_m is None else -score.horizon_error_m,
        0.0 if score.axis_error_m is None else -score.axis_error_m,
        -score.exposure,
        score.view_count,
        score.flux_ulx,
    )


@dataclass(frozen=True)
class _Candidate:
    index: int
    solution: compiler.Solution
    layout: Layout
    rank: tuple[float, ...]

    def separation(self, chosen: list[_Candidate]) -> int:
        return min(
            (sum(a != b for a, b in zip(self.layout, c.layout, strict=True)) for c in chosen),
            default=0,
        )


def _verified(
    compiled: compiler.Compilation,
    outcome: inference.SearchOutcome,
    batch: contracts.SampleBatch,
    options: compiler.SheetOptions,
) -> Iterator[_Candidate]:
    for i, weight in enumerate(batch.log_weights):
        if not isfinite(weight):
            continue
        try:
            solution = compiler.compile_solution(compiled, outcome, i, options)
        except ValueError:
            # Даже положительный вес не заменяет проверку пути и повторный score_sheet.
            continue
        if solution.score is not None and solution.score.full:
            path = batch.trajectories[i]
            # В пределах одной компиляции слот фиксирует стену, центр и подоконник.
            items = (slot.pool[path[name]] for name, slot in compiled.slots.items())
            layout = tuple((c.width_m, c.height_m, c.shape) for c in items)
            yield _Candidate(i, solution, layout, (*_quality(solution.score), weight, -i))


_DEFAULT_OPTIONS = compiler.SheetOptions()


def select_portfolio(
    compiled: compiler.Compilation,
    outcome: inference.SearchOutcome,
    k: int,
    options: compiler.SheetOptions = _DEFAULT_OPTIONS,
) -> Selection:
    """Первый лист по качеству, следующие по max-min расстоянию и затем качеству."""
    batch = outcome.batch
    if (
        batch is None
        or not 1 <= k <= 3
        or outcome.status is not inference.Decision.COMPLETED
        or not (
            outcome.certificates.z_minus > 0
            and outcome.certificates == compiled.problem.certificates
        )
    ):
        return ()
    pool = list(_verified(compiled, outcome, batch, options))
    chosen: list[_Candidate] = []
    while pool and len(chosen) < k:
        best = max(pool, key=lambda item: (item.separation(chosen), item.rank))
        chosen.append(best)
        pool = [item for item in pool if item.layout != best.layout]
    return tuple((item.index, item.solution) for item in chosen)
