"""Общие операции для дискретных лог-масс."""

from bisect import bisect_right
from itertools import accumulate
from math import exp, fsum, inf, log, nextafter

from lume.contracts.rng import Rng


def check_log(value: float) -> None:
    if not value < inf:
        raise ValueError("Ожидается конечное значение или -inf")


def shifted(logs: tuple[float, ...]) -> tuple[float, tuple[float, ...]]:
    peak = max(logs, default=-inf)
    if peak == -inf:
        return peak, (0.0,) * len(logs)
    return peak, tuple(exp(value - peak) for value in logs)


def log_sum(logs: tuple[float, ...]) -> float:
    peak, weights = shifted(logs)
    return peak if peak == -inf else peak + log(fsum(weights))


def draw_indices(weights: tuple[float, ...], count: int, rng: Rng) -> tuple[int, ...]:
    """Один сдвиг на всю сетку. При count=1 это обычная категориальная выборка."""
    offset = rng.random()
    if not 0 <= offset < 1:
        raise ValueError("Требуется число из [0, 1)")
    cumulative = tuple(accumulate(weights))
    total = cumulative[-1]
    # Округление крайней точки до total не должно выбрать нулевой хвост.
    limit = nextafter(total, 0.0)
    if count == 1:
        return (bisect_right(cumulative, min(offset * total, limit)),)
    return tuple(
        bisect_right(cumulative, min((i + offset) * total / count, limit)) for i in range(count)
    )
