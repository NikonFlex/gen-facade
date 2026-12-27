"""Три последовательных обновления меры по префиксу каждой частицы."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from math import fsum, inf, log
from types import MappingProxyType

from lume.contracts.inference_core import LogitProvider, SampleBatch
from lume.contracts.rng import Rng

from .certificates import Certificates, Conflict, find_quickxplain_core
from .weights import check_log, draw_indices, shifted

type Logits = tuple[float, ...]
type Proposal = Callable[[str, Mapping[str, int], Logits], Logits]
type LogPotential = Callable[[int, Mapping[str, int]], float]
_ROUNDS = 3


@dataclass(frozen=True, slots=True)
class TrajectoryProblem:
    """Логиты модели фиксируются на такт, q может зависеть от выбора внутри группы.

    log_potential(t, prefix) возвращает log psi_t для t=1,2 и логарифм
    финального множителя с индикатором допустимости для t=3.
    """

    groups: tuple[tuple[str, ...], ...]
    proposal: Proposal
    log_potential: LogPotential
    certificates: Certificates
    conflict: Conflict | None = None


@dataclass(frozen=True, slots=True)
class Budget:
    """Число одновременных частиц, число полных тактов и внешний опрос дедлайна."""

    max_particles: int
    max_steps: int
    expired: Callable[[], bool]

    def __post_init__(self) -> None:
        if min(self.max_particles, self.max_steps) < 0:
            raise ValueError("Отрицательный бюджет")


@dataclass(frozen=True, slots=True)
class SMCOptions:
    particles: int
    seed: int
    alpha: float = 0.5
    budget: Budget | None = None

    def __post_init__(self) -> None:
        if self.particles <= 0 or not 0 <= self.alpha <= 1:
            raise ValueError("Неверный размер ансамбля или порог ESS")

    def exhausted(self, step: int) -> bool:
        limit = self.budget
        return limit is not None and (
            self.particles > limit.max_particles or step > limit.max_steps or limit.expired()
        )


class Decision(StrEnum):
    COMPLETED = "completed"
    CERTIFICATE_INCONCLUSIVE = "certificate_inconclusive"
    BUDGET_EXHAUSTED = "budget_exhausted"
    INFEASIBLE = "infeasible"


@dataclass(frozen=True, slots=True)
class StepStats:
    """ESS и log Z до отбора. Пустая последовательность означает отсутствие отбора."""

    ess: float
    log_mean: float
    ancestors: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    status: Decision
    certificates: Certificates
    batch: SampleBatch | None
    steps: tuple[StepStats, ...]
    core: tuple[str, ...]


class NoBatch(RuntimeError):
    def __init__(self, result: SearchOutcome):
        super().__init__(result.status)
        self.outcome = result


@dataclass(frozen=True, slots=True)
class _Particle:
    path: dict[str, int]
    weight: float
    twist: float


def _distribution(logits: Logits) -> tuple[float, Logits]:
    for value in logits:
        check_log(value)
    peak, weights = shifted(logits)
    if peak == -inf:
        raise ValueError("Пустой носитель распределения")
    return peak, weights


def _propose(scores: Logits, proposal: Logits, rng: Rng) -> tuple[int, float]:
    """Достаточное условие доминирования — покрывать весь носитель модели."""
    if len(scores) != len(proposal):
        raise ValueError("Размеры алфавитов модели и предложения различаются")
    q_peak, weights = _distribution(proposal)
    if 0 in weights and any(p > -inf and q == 0 for p, q in zip(scores, weights, strict=True)):
        raise ValueError("Предложение не покрывает носитель модели")
    (index,) = draw_indices(weights, 1, rng)
    if proposal is scores:
        return index, 0.0
    p_peak, model = _distribution(scores)
    log_p = scores[index] - p_peak - log(fsum(model))
    log_q = proposal[index] - q_peak - log(fsum(weights))
    return index, log_p - log_q


@dataclass(frozen=True, slots=True)
class _Kernel:
    provider: LogitProvider
    rng: Rng
    problem: TrajectoryProblem

    def advance(self, particle: _Particle, step: int) -> _Particle:
        path = particle.path.copy()
        scores = self.provider.score_step(MappingProxyType(particle.path))
        weight = particle.weight
        for name in self.problem.groups[step - 1]:
            logits = scores[name]
            proposal = self.problem.proposal(name, MappingProxyType(path), logits)
            path[name], correction = _propose(logits, proposal, self.rng)
            weight += correction
        twist = self.problem.log_potential(step, MappingProxyType(path))
        check_log(twist)
        # Ветка нулевой массы не оживает и не даёт -inf - (-inf).
        if weight != -inf:
            weight = fsum((weight, twist, -particle.twist))
        return _Particle(path, weight, twist)


type Ensemble = tuple[_Particle, ...]


def _select(particles: Ensemble, rng: Rng, alpha: float) -> tuple[Ensemble, StepStats]:
    peak, weights = shifted(tuple(p.weight for p in particles))
    if peak == -inf:
        return particles, StepStats(0.0, -inf, ())
    count = len(particles)
    total = fsum(weights)
    ess = total**2 / fsum(w * w for w in weights)
    mean = peak + log(total / count)
    if ess >= alpha * count:
        return particles, StepStats(ess, mean, ())
    indices = draw_indices(weights, count, rng)
    selected = tuple(replace(particles[i], weight=mean) for i in indices)
    return selected, StepStats(ess, mean, indices)


def _batch(particles: Ensemble, final: StepStats, cert: Certificates, seed: int) -> SampleBatch:
    return SampleBatch(
        trajectories=tuple(p.path for p in particles),
        log_weights=tuple(p.weight for p in particles),
        ess=float(len(particles)) if final.ancestors else final.ess,
        z_minus=cert.z_minus,
        z_plus_max=cert.z_plus_max,
        z_plus_mask=cert.z_plus_mask,
        seed=seed,
    )


def _decision(problem: TrajectoryProblem, exhausted: bool) -> tuple[Decision, tuple[str, ...]]:
    cert = problem.certificates
    if cert.z_minus > 0:
        return Decision.COMPLETED, ()
    if cert.z_plus_mask == 0:
        conflict = problem.conflict
        if conflict is None:
            raise ValueError("При нулевой верхней оценке нужны ограничения и оракул")
        core = find_quickxplain_core(conflict.constraints, conflict.feasible)
        if not core:
            raise ValueError("Нулевая оценка противоречит оракулу")
        return Decision.INFEASIBLE, core
    if exhausted:
        return Decision.BUDGET_EXHAUSTED, ()
    return Decision.CERTIFICATE_INCONCLUSIVE, ()


def _simulate(
    kernel: _Kernel, options: SMCOptions, stats: list[StepStats]
) -> tuple[SampleBatch | None, bool]:
    if options.exhausted(1):
        return None, True
    particles = (_Particle({}, 0.0, 0.0),) * options.particles
    for step in range(1, _ROUNDS + 1):
        updated = []
        for particle in particles:
            if options.exhausted(step):
                return None, True
            updated.append(kernel.advance(particle, step))
        particles, info = _select(tuple(updated), kernel.rng, options.alpha)
        stats.append(info)
        if info.ess == 0:
            break
    batch = None
    if len(stats) == _ROUNDS:
        batch = _batch(particles, stats[-1], kernel.problem.certificates, options.seed)
    return batch, options.exhausted(len(stats))


def search_trajectories(
    provider: LogitProvider, rng: Rng, options: SMCOptions, problem: TrajectoryProblem
) -> SearchOutcome:
    """Одна неизменяемая запись результата. Решение опирается на независимые оценки."""
    groups = problem.groups
    names = tuple(name for group in groups for name in group)
    if (
        len(groups) != _ROUNDS
        or not all(groups)
        or len(set(names)) != len(names)
        or sorted(names) != sorted(provider.variable_ids)
    ):
        raise ValueError("Требуется разбиение переменных на три непустые группы")
    stats: list[StepStats] = []
    batch, exhausted = _simulate(_Kernel(provider, rng, problem), options, stats)
    status, core = _decision(problem, exhausted)
    return SearchOutcome(status, problem.certificates, batch, tuple(stats), core)


def run_trajectory_smc(
    provider: LogitProvider, rng: Rng, options: SMCOptions, problem: TrajectoryProblem
) -> SampleBatch:
    """Только полные траектории. Для остановленного запуска доступен NoBatch.outcome."""
    result = search_trajectories(provider, rng, options, problem)
    if result.batch is None:
        raise NoBatch(result)
    return result.batch
