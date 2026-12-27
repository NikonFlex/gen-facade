"""Сверка выборки предков и оценок SMC с полным двухстенным перебором."""

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise, repeat
from math import fsum, isfinite, log
from operator import itemgetter
from types import MappingProxyType

from lume.contracts.inference_core import LogitProvider, SampleBatch
from lume.contracts.rng import Rng, make_rng

from .micro import Case, Path, exact

MIN_DRAWS = 20_000
TV_LIMIT = 0.02
PARTICLES = (64, 256, 1024)
REPETITIONS = 6
type Draw = Callable[[Rng], Mapping[str, int]]


@dataclass(frozen=True, slots=True)
class SamplingReport:
    draws: int
    violations: int
    tv: float


def tv_distance[P: Path](joint: Mapping[P, Fraction], counts: Mapping[P, int]) -> float:
    total = sum(counts.values())
    # Для двух вероятностных мер полусумма модулей равна единице минус общая масса.
    common = sum(min(joint[p], Fraction(counts[p], total)) for p in joint.keys() & counts.keys())
    return float(1 - common)


def check_tv(draw: Draw, rng: Rng, draws: int = MIN_DRAWS) -> SamplingReport:
    if draws < MIN_DRAWS:
        raise ValueError("Для TV требуется не менее 20 000 выборок")
    case = Case.BALANCE
    law = exact(case)
    path = itemgetter(*case.variable_ids)
    counts = Counter(map(path, map(draw, repeat(rng, draws))))
    violations = sum(counts[p] for p in counts.keys() - law.joint.keys())
    tv = tv_distance(law.joint, counts)
    if violations or tv > TV_LIMIT:
        raise ValueError(f"Выборка предков дала TV={tv}, нарушений {violations}")
    return SamplingReport(draws, violations, tv)


class _PrefixLogits:
    """Таблица семи префиксов. Выбор строки выполняется заново на каждом такте."""

    def __init__(self, case: Case):
        self.variable_ids = case.variable_ids
        self.rows: dict[Path, Mapping[str, tuple[float, ...]]] = {}
        for step, name in enumerate(self.variable_ids):
            for prefix in {path[:step] for path in case.paths()}:
                logits = tuple(map(log, case.weights(prefix)))
                self.rows[prefix] = MappingProxyType({name: logits})

    def score_step(self, _assignments: Mapping[str, int]) -> Mapping[str, tuple[float, ...]]:
        keys = self.variable_ids[: len(_assignments)]
        return self.rows[tuple(_assignments[name] for name in keys)]


@dataclass(frozen=True, slots=True)
class Estimate:
    batch: SampleBatch | None
    log_means: tuple[float, ...]


type Search = Callable[[LogitProvider, Rng, int, int], Estimate]


def _estimate(run: Estimate, particles: int, seed: int) -> float:
    batch = run.batch
    if (
        batch is None
        or batch.seed != seed
        or not 0 < batch.ess <= particles
        or len(batch.trajectories) != particles
        or len(batch.log_weights) != particles
        or not any(map(isfinite, batch.log_weights))
        or len(run.log_means) != 3
        or not all(map(isfinite, run.log_means))
    ):
        raise ValueError(f"Неполный или вырожденный прогон SMC при N={particles}, seed={seed}")
    return run.log_means[-1]


def check_smc(search: Search) -> dict[int, float]:
    """Серия независимых запусков для каждого бюджета с общим точным ориентиром."""
    case = Case.BALANCE
    target = log(exact(case).z)
    provider = _PrefixLogits(case)
    mse = {}
    for index, particles in enumerate(PARTICLES):
        errors = []
        for trial in range(REPETITIONS):
            seed = index * REPETITIONS + trial
            run = search(provider, make_rng(seed), particles, seed)
            errors.append((_estimate(run, particles, seed) - target) ** 2)
        mse[particles] = fsum(errors) / REPETITIONS
    if not all(mse[a] > mse[b] for a, b in pairwise(PARTICLES)):
        raise ValueError(f"MSE не убывает строго по бюджетам SMC {mse}")
    return mse
