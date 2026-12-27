"""Доменно-независимое ядро дискретного вывода для слоя вероятностного семплирования."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from pydantic import BaseModel

from lume.contracts.base import FROZEN_CONFIG, SCHEMA_VERSION


@runtime_checkable
class LogitProvider(Protocol):
    """Абстрактный поставщик логитов дискретных переменных без привязки к домену."""

    variable_ids: tuple[str, ...]

    def score_step(self, _assignments: Mapping[str, int]) -> Mapping[str, tuple[float, ...]]: ...


class SampleBatch(BaseModel):
    """Неизменяемая выборка дискретных траекторий и оценок статсуммы."""

    model_config = FROZEN_CONFIG

    schema_version: str = SCHEMA_VERSION
    trajectories: tuple[dict[str, int], ...]
    log_weights: tuple[float, ...]
    ess: float
    z_minus: float
    z_plus_max: float
    z_plus_mask: float
    seed: int
