"""Инъецируемый протокол источника случайности для детерминированных прогонов."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np


@runtime_checkable
class Rng(Protocol):
    """Генератор псевдослучайных чисел без обращения к глобальному состоянию."""

    def random(self) -> float: ...


def make_rng(seed: int) -> Rng:
    """Создать локальный генератор numpy на основе явного зерна."""
    return np.random.default_rng(seed)
