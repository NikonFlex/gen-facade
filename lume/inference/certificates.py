"""Независимые от выборки суммы по вложенным множествам и минимальный конфликт."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from math import exp, inf, log, ulp
from sys import float_info

from pydantic import BaseModel, ConfigDict, model_validator

from .weights import check_log, log_sum


class Region(StrEnum):
    """Наименьшее множество, содержащее слагаемое, в порядке вложения."""

    INNER = "inner"
    EXACT = "exact"
    MASK = "mask"
    MAX = "max"


@dataclass(frozen=True, slots=True)
class MassTerm:
    """Конфигурация или непересекающийся блок. INNER требует проверки вызывающим."""

    region: Region
    log_mass: float

    def __post_init__(self) -> None:
        if not isinstance(self.region, Region):
            raise ValueError("Неизвестная область")
        check_log(self.log_mass)


class Certificates(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True, allow_inf_nan=False)

    z_minus: float
    z_exact: float
    z_plus_mask: float
    z_plus_max: float

    @model_validator(mode="after")
    def _nested(self) -> Certificates:
        if not 0 <= self.z_minus <= self.z_exact <= self.z_plus_mask <= self.z_plus_max:
            raise ValueError("Нарушено вложение масс")
        return self


def _linear(value: float, region: Region) -> float:
    if value == -inf:
        return 0.0
    if value > log(float_info.max):
        raise ValueError("Масса превышает диапазон float")
    mass = exp(value)
    # Округление вниз безопасно лишь для нижней оценки. Нуль сверху требует -inf.
    return mass if region is Region.INNER else max(mass, ulp(0.0))


def certify(terms: Iterable[MassTerm]) -> Certificates:
    """Вход разбивает максимальное множество на четыре непересекающиеся части."""
    sums = dict.fromkeys(Region, -inf)
    for term in terms:
        sums[term.region] = log_sum((sums[term.region], term.log_mass))
    total = -inf
    values = {}
    for region in Region:
        total = log_sum((total, sums[region]))
        values[region] = _linear(total, region)
    return Certificates(
        z_minus=values[Region.INNER],
        z_exact=values[Region.EXACT],
        z_plus_mask=values[Region.MASK],
        z_plus_max=values[Region.MAX],
    )


type FeasibilityOracle = Callable[[Sequence[str]], bool]


@dataclass(frozen=True, slots=True)
class Conflict:
    constraints: tuple[str, ...]
    feasible: FeasibilityOracle


def find_quickxplain_core(
    constraints: Sequence[str], feasible: FeasibilityOracle
) -> tuple[str, ...]:
    """QuickXPlain для монотонного оракула. Минимальность по включению."""

    def explain(base: tuple[str, ...], group: tuple[str, ...]) -> tuple[str, ...]:
        if not feasible(base):
            return ()
        if len(group) == 1:
            return group
        mid = len(group) // 2
        left, right = group[:mid], group[mid:]
        needed = explain(base + left, right)
        return explain(base + needed, left) + needed

    if not feasible(()):
        raise ValueError("Фон несовместен и без ограничений")
    items = tuple(dict.fromkeys(constraints))
    return () if feasible(items) else explain((), items)
