"""Независимый эталон трёх тактов на одной или двух стенах."""

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum, auto
from fractions import Fraction
from itertools import product
from math import inf, isfinite, log
from typing import Protocol

type Path = tuple[int, ...]
type LightPredicate = Callable[[int, int], bool]
LOG_TOLERANCE = 1e-12


class Case(StrEnum):
    """Два двоичных проёма и распределитель с четырьмя положениями."""

    BALANCE = auto()
    BOUNDARY = auto()
    IMPOSSIBLE = auto()
    TRAP = auto()

    @property
    def variable_ids(self) -> tuple[str, ...]:
        return ("a", "b", "c")

    @property
    def minimum(self) -> int:
        return {Case.BALANCE: 1, Case.BOUNDARY: 2, Case.IMPOSSIBLE: 7, Case.TRAP: 5}[self]

    def paths(self) -> Iterator[Path]:
        return product(range(2), range(2), range(4))

    def light(self, path: Path) -> tuple[int, ...]:
        a, b, c = path
        if self is Case.BALANCE:
            # Три микролюкса делятся между стенами, каждая должна пройти свой порог.
            return a + c, b + (3 - c)
        return (a + b + c,)

    def weights(self, prefix: Path) -> tuple[int, ...]:
        """Ненормированные веса всего алфавита, включая тупиковые продолжения."""
        if not prefix:
            return (9, 1) if self is Case.TRAP else (1, 1)
        a = prefix[0]
        if len(prefix) == 1:
            return 1 + a, 2 - a
        b = prefix[1]
        return 1 + a, 2 - a, 1 + b, 2 - b

    def factor(self, path: Path) -> Fraction:
        return Fraction(1 + path[2], 4)

    def mass(self, path: Path) -> Fraction:
        mass = self.factor(path)
        for index, action in enumerate(path):
            weights = self.weights(path[:index])
            mass *= Fraction(weights[action], sum(weights))
        return mass

    def log_potential(self, step: int, assignments: Mapping[str, int]) -> float:
        if step < len(self.variable_ids):
            return 0.0
        path = tuple(assignments[key] for key in self.variable_ids)
        return log(self.factor(path)) if min(self.light(path)) >= self.minimum else -inf


@dataclass(frozen=True, slots=True)
class Law:
    z: Fraction
    joint: Mapping[Path, Fraction]
    marginals: tuple[Mapping[int, Fraction], ...]


def exact(case: Case) -> Law:
    """Условный закон существует только при положительной допустимой массе."""
    masses = {
        path: case.mass(path)
        for path in case.paths()
        if all(Fraction(level) >= case.minimum for level in case.light(path))
    }
    z = sum(masses.values(), Fraction())
    joint = {path: mass / z for path, mass in masses.items()}
    marginals: tuple[dict[int, Fraction], ...] = tuple({} for _ in case.variable_ids)
    for path, probability in joint.items():
        for axis, action in zip(marginals, path, strict=True):
            axis.setdefault(action, Fraction())
            axis[action] += probability
    return Law(z, joint, marginals)


class Bounds(Protocol):
    z_minus: float
    z_plus_mask: float
    z_plus_max: float


@dataclass(frozen=True, slots=True)
class Observed:
    log_z: float
    bounds: Bounds
    infeasible: bool = False


@dataclass(frozen=True, slots=True)
class Verification:
    z: Fraction
    delta: float


def _check_bounds(z: Fraction, bounds: Bounds) -> None:
    lo, mask, hi = bounds.z_minus, bounds.z_plus_mask, bounds.z_plus_max
    if not (0 <= lo <= z <= mask <= hi and isfinite(hi)):
        raise ValueError("Нарушено вложение сертификатов относительно точной статсуммы")
    if not z and mask != 0:
        raise ValueError("Нет доказательства невозможности по маске")


def verify(case: Case, observed: Observed, light: LightPredicate) -> Verification:
    for path in case.paths():
        for level in case.light(path):
            if light(level, case.minimum) != (Fraction(level) >= case.minimum):
                raise ValueError(f"Расхождение на уровне {level} мклк при пороге {case.minimum}")
    z = exact(case).z
    _check_bounds(z, observed.bounds)
    if z and observed.infeasible:
        raise ValueError("Ложное заключение о невозможности")
    if not z and observed.log_z != -inf:
        raise ValueError("ДП должно дать строго нулевую массу")
    delta = abs(observed.log_z - log(z)) if z else 0.0
    if not delta <= LOG_TOLERANCE:
        raise ValueError(f"Ошибка log Z равна {delta}")
    return Verification(z, delta)
