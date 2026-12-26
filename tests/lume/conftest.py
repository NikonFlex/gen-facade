"""Общие фикстуры для тестов 5-ярусного DAG пакета lume."""

from pathlib import Path

import pytest

LUME_REPO_ROOT = Path(__file__).resolve().parents[2]
LUME_TIER_PACKAGES: dict[int, tuple[str, ...]] = {
    1: ("lume.contracts",),
    2: ("lume.ingest", "lume.geometry", "lume.rays", "lume.metrics_core", "lume.inference"),
    3: ("lume.intent", "lume.compiler", "lume.model", "lume.cad", "lume.data"),
    4: ("lume.pipeline",),
    5: ("lume.studio", "lume.cli", "lume.bench"),
}


@pytest.fixture(scope="session")
def lume_repo_root() -> Path:
    """Корень репозитория для проверок конфигурации и упаковки."""
    return LUME_REPO_ROOT


@pytest.fixture(scope="session")
def lume_tier_modules() -> dict[int, tuple[str, ...]]:
    """Распределение 15 модулей lume по пяти ярусам DAG."""
    return LUME_TIER_PACKAGES
