"""Парная калибровка света и слепое сравнение двух методов."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from math import comb, inf, isfinite, sqrt
from statistics import correlation, fmean

from pydantic import BaseModel, ConfigDict

from lume.contracts import Rng

type LightSeries = Mapping[str, float]


@dataclass(frozen=True, slots=True)
class Calibration:
    spearman: float | None
    relative_errors: dict[str, float]
    agreement: float

    @property
    def mean_relative_error(self) -> float:
        return fmean(self.relative_errors.values())


def _relative(reference: float, measured: float) -> float:
    if reference == 0:
        return 0.0 if measured == 0 else inf
    return abs(measured - reference) / reference


def calibrate_radiance(
    reference: LightSeries, measured: LightSeries, threshold: float
) -> Calibration:
    """Ряды и порог в люксах, ключ — ID точки. При постоянном ряде ранг не определён."""
    if not reference or reference.keys() != measured.keys():
        raise ValueError("Требуются одинаковые непустые наборы точек Radiance")
    x = tuple(reference.values())
    y = tuple(measured[key] for key in reference)
    if not all(isfinite(v) and v >= 0 for v in (*x, *y, threshold)):
        raise ValueError("Освещённости и порог должны быть конечными и неотрицательными")
    rho = None
    if len(set(x)) > 1 and len(set(y)) > 1:
        rho = correlation(x, y, method="ranked")
    errors = {key: _relative(value, measured[key]) for key, value in reference.items()}
    matches = sum((a >= threshold) == (b >= threshold) for a, b in zip(x, y, strict=True))
    return Calibration(rho, errors, matches / len(x))


class Choice(StrEnum):
    LEFT = "left"
    RIGHT = "right"
    TIE = "tie"


class Vote(BaseModel):
    """Положение A известно экзаменатору, оценщик выбирает только сторону."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)
    a_left: bool
    choice: Choice

    def __init__(self, a_left: bool, choice: Choice):
        super().__init__(a_left=a_left, choice=choice)

    @property
    def score(self) -> float:
        if self.choice is Choice.TIE:
            return 0.5
        return float(self.a_left == (self.choice is Choice.LEFT))


@dataclass(frozen=True, slots=True)
class PairedResult:
    wins: int
    losses: int
    ties: int
    score: float
    sign_p: float
    davidson_odds: float | None
    tie_parameter: float | None
    interval_95: tuple[float, float]


def _bootstrap(scores: tuple[float, ...], rng: Rng) -> tuple[float, float]:
    """Процентильный интервал среднего балла по независимым парам с возвращением."""
    n = len(scores)
    means = sorted(
        fmean(scores[int(rng.random() * n)] for _ in range(n))
        for _ in range(1000)
    )
    return means[24], means[974]


def analyze_2afc(votes: Sequence[Vote], rng: Rng) -> PairedResult:
    """Для двух методов вероятности Davidson пропорциональны A, B и ν√(AB).

    Ничьи входят в рейтинг и бутстрэп. Точный знаковый тест условен на числе
    решающих выборов. На границе параметр ничьих не идентифицируется.
    """
    if not votes:
        raise ValueError("Нет парных оценок")
    scores = tuple(vote.score for vote in votes)
    wins, losses = scores.count(1), scores.count(0)
    decisive = wins + losses
    ties = len(scores) - decisive
    tail = sum(comb(decisive, i) for i in range(min(wins, losses) + 1))
    sign_p = min(1.0, 2 * tail / 2**decisive)
    odds = wins / losses if losses else (inf if wins else None)
    nu = ties / sqrt(wins * losses) if wins and losses else None
    return PairedResult(
        wins, losses, ties, fmean(scores), sign_p, odds, nu, _bootstrap(scores, rng)
    )
