"""Базовая конфигурация неизменяемых контрактов LUME-2."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

SCHEMA_VERSION = "2.0.0"
FROZEN_CONFIG = ConfigDict(frozen=True, extra="forbid")

Row4 = tuple[float, float, float, float]


class Transform4x4(BaseModel):
    """Однородная матрица аффинного преобразования 4x4."""

    model_config = FROZEN_CONFIG

    matrix: tuple[Row4, Row4, Row4, Row4]
