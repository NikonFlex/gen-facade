"""Portfolio ReST-EM. Единица веса и знаменатель сертификации — дом."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from lume import contracts, inference, model
from lume.model.condition import Scores

from .corpus import Houses
from .jobs import JobRefusal, TrainingJob, TrainingOptions, TrainingRejected
from .learning import Batch, History, examples, optimize

if TYPE_CHECKING:
    from lume.model.network import WallTransformer


@dataclass(frozen=True, slots=True)
class PortfolioSet:
    paths: tuple[Houses, ...]
    selected: tuple[str, ...]
    z_minus: tuple[float, ...]
    houses: int

    @property
    def fraction(self) -> float:
        return len(self.paths) / self.houses


class _EnsembleProvider:
    """Равные префиксы частиц внутри одного E-шага имеют одинаковые логиты."""

    def __init__(self, net: WallTransformer, condition: model.ModelCondition):
        self.model = net.eval().bind(condition)
        self.variable_ids = condition.variable_ids
        self.prefixes: dict[tuple[tuple[str, int], ...], Scores] = {}

    def score_step(self, _assignments: Mapping[str, int]) -> Scores:
        key = tuple(_assignments.items())
        if key not in self.prefixes:
            self.prefixes[key] = self.model.score_step(_assignments)
        return self.prefixes[key]


def _generate(net: WallTransformer, houses: Houses, options: TrainingOptions) -> PortfolioSet:
    from .selection import select_portfolio

    groups, ids, masses = [], [], []
    for offset, house in enumerate(houses):
        seed = options.seed + offset
        result = inference.search_trajectories(
            _EnsembleProvider(net, house.condition),
            contracts.make_rng(seed),
            inference.SMCOptions(options.particles, seed),
            house.compiled.problem,
        )
        batch = result.batch
        if batch is not None and result.certificates.z_minus > 0:
            kept = select_portfolio(house.compiled, result, options.k)
            if kept:
                groups.append(tuple(replace(house, target=batch.trajectories[i]) for i, _ in kept))
                ids.extend(s.result.portfolio_sheet_ids[0] for _, s in kept)
                masses.append(result.certificates.z_minus)
    return PortfolioSet(tuple(groups), tuple(ids), tuple(masses), len(houses))


@dataclass(frozen=True, slots=True)
class Iteration:
    before: float
    after: float
    houses: int
    selected: tuple[str, ...]
    z_minus: tuple[float, ...]
    losses: tuple[float, ...]
    validation: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class Trainer:
    job: TrainingJob
    options: TrainingOptions
    rng: contracts.Rng | None
    validation: Batch

    def improve(
        self, net: WallTransformer, houses: Houses, base: Batch
    ) -> tuple[History, list[Iteration]]:
        records = []
        initial = _generate(net, houses, self.options)
        for _ in range(self.options.iterations):
            if not initial.paths:
                raise TrainingRejected(self.job, JobRefusal.NO_PORTFOLIO)
            share = (1 - self.options.base_fraction) / len(initial.paths)
            samples = tuple(x for group in initial.paths for x in examples(group, self.rng, share))
            history = optimize(net, base + samples, self.validation, self.options)
            updated = _generate(net, houses, self.options)
            records.append(
                Iteration(
                    initial.fraction,
                    updated.fraction,
                    initial.houses,
                    initial.selected,
                    initial.z_minus,
                    history.losses,
                    history.validation,
                )
            )
            initial = updated
        return history, records
