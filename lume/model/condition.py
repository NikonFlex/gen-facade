"""Общий порядок тактов, индексов и точных кандидатов для всех поставщиков."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from math import isfinite, log1p
from types import MappingProxyType

from lume.contracts import CandidateLattice, ConstraintGraph, OpeningCandidate, SlotFactor
from lume.geometry import Placement

type Pool = tuple[OpeningCandidate, ...]
type Scores = dict[str, tuple[float, ...]]


@dataclass(frozen=True, slots=True)
class ModelCondition:
    graph: ConstraintGraph
    groups: tuple[tuple[str, ...], ...]
    domains: Mapping[str, int]
    candidates: Mapping[str, Pool]

    @property
    def variable_ids(self) -> tuple[str, ...]:
        return tuple(self.domains)

    def validate(self, assignments: Mapping[str, int]) -> None:
        for name, value in assignments.items():
            if (
                name not in self.domains
                or type(value) is not int
                or not 0 <= value < self.domains[name]
            ):
                raise ValueError(f"Недопустимый индекс {name}={value}")


def _slot_pool(factor: SlotFactor, pool: Pool, links: Mapping[str, str]) -> Pool:
    name = factor.slot_id
    if len({c.candidate_id for c in pool}) != len(pool):
        raise ValueError(f"Повтор кандидата в {name}")
    if not all(isfinite(c.width_m) and isfinite(c.height_m) for c in pool):
        raise ValueError(f"Неконечный размер в {name}")
    if name in links:
        pool = tuple(c for c in pool if c.candidate_id == links[name])
    if len(pool) != factor.domain_size:
        raise ValueError(f"Домен и пул {name} не согласованы с фиксированными проёмами")
    return pool


def _pools(
    factors: tuple[SlotFactor, ...], lattice: CandidateLattice, fixed: Sequence[Placement]
) -> Mapping[str, Pool]:
    slots = {s.slot_id: s.candidates for s in lattice.slots}
    links = {p.slot_id: p.candidate_id for p in fixed}
    if len(slots) != len(lattice.slots) or slots.keys() != {f.slot_id for f in factors}:
        raise ValueError("Слоты решётки должны однозначно соответствовать графу")
    if len(links) != len(fixed) or not links.keys() <= slots.keys():
        raise ValueError("Повтор или неизвестный слот фиксированного проёма")
    return MappingProxyType({f.slot_id: _slot_pool(f, slots[f.slot_id], links) for f in factors})


def build_condition(
    graph: ConstraintGraph,
    lattice: CandidateLattice,
    domains: Mapping[str, int],
    fixed_openings: Sequence[Placement] = (),
) -> ModelCondition:
    """Индексы от нуля по решётке. У фиксированного слота индекс 0 означает его Placement."""
    walls = graph.wall_rhythms_tact2
    factors = graph.slot_factors_tact3
    groups = (
        graph.wing_horizons_tact1,
        tuple(w.wall_id for w in walls),
        tuple(f.slot_id for f in factors),
    )
    names = tuple(name for group in groups for name in group)
    if not all(groups) or len(set(names)) != len(names) or set(names) != domains.keys():
        raise ValueError("Требуются три непустых непересекающихся такта с явными доменами")
    if any(type(size) is not int or size < 1 for size in domains.values()):
        raise ValueError("Размер домена должен быть положительным целым")
    if any(domains[f.slot_id] != f.domain_size for f in factors):
        raise ValueError("Размеры доменов расходятся с факторами графа")
    if any(not isfinite(x) for w in walls for x in w.axes_m):
        raise ValueError("Неконечная координата оси")
    ordered = MappingProxyType({name: domains[name] for name in names})
    return ModelCondition(graph, groups, ordered, _pools(factors, lattice, fixed_openings))


@dataclass(slots=True)
class BoundProvider:
    """LogitProvider требует доступное для записи поле, порядок задаёт снимок графа."""

    condition: ModelCondition
    variable_ids: tuple[str, ...] = field(init=False)

    def __post_init__(self) -> None:
        self.variable_ids = self.condition.variable_ids


class AnalyticPrior(BoundProvider):
    """Холодный синтез. Равномерные такты 1–2, мягкое предпочтение компактных проёмов."""

    def score_step(self, _assignments: Mapping[str, int]) -> Scores:
        self.condition.validate(_assignments)
        scores = {key: (0.0,) * size for key, size in self.condition.domains.items()}
        for name, pool in self.condition.candidates.items():
            scores[name] = tuple(-log1p(c.width_m) - log1p(c.height_m) for c in pool)
        return scores
