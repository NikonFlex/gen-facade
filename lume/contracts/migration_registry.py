"""Реестры миграции 406 сценариев v1, 20 команд CLI и 8 маршрутов студии."""

from __future__ import annotations

from enum import StrEnum
from importlib import resources

from pydantic import BaseModel, ConfigDict

_DATA_PACKAGE = "lume.contracts.data"
_MIGRATION_RESOURCE = "migration_406.json"
_INTERFACE_RESOURCE = "cli_studio_registry.json"


class ProvenanceMark(StrEnum):
    """Метка происхождения утверждения чистого контура."""

    MEASURED = "[замер]"
    CODE = "[код]"
    HOLE = "[дыра]"


class ScenarioDisposition(StrEnum):
    """Статус миграции базового сценария v1 в спецификации LUME-2."""

    KEEP = "KEEP"
    CHANGE = "CHANGE"
    RETIRE = "RETIRE"
    OUT_OF_SCOPE_V2 = "OUT_OF_SCOPE_V2"


class ScenarioMigrationEntry(BaseModel):
    """Запись соответствия одного сценария из индекса 406."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    spec: str
    requirement: str
    scenario: str
    sha256: str
    disposition: ScenarioDisposition
    provenance: ProvenanceMark
    target_spec: str
    rationale: str


class AddedV2Scenario(BaseModel):
    """Новый сценарий ADD, вводимый в архитектуре LUME-2."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    scenario_id: str
    target_spec: str
    summary: str


class ScenarioMigrationRegistry(BaseModel):
    """Полный реестр миграции 406 сценариев и добавлений LUME-2."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    baseline_revision: str
    entries: tuple[ScenarioMigrationEntry, ...]
    added_v2_scenarios: tuple[AddedV2Scenario, ...]


class CliCommandSpec(BaseModel):
    """Поведенческий контракт одной команды CLI."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    required_flags: tuple[str, ...]
    exit_codes: tuple[int, ...]
    summary: str


class StudioRouteSpec(BaseModel):
    """Поведенческий контракт одного маршрута веб-студии."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    path: str
    guarantees: tuple[str, ...]
    summary: str


class InterfaceRegistry(BaseModel):
    """Сводный реестр 20 команд CLI и 8 маршрутов веб-студии."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cli_commands: tuple[CliCommandSpec, ...]
    studio_routes: tuple[StudioRouteSpec, ...]


def _read_resource(filename: str) -> str:
    return resources.files(_DATA_PACKAGE).joinpath(filename).read_text(encoding="utf-8")


def load_scenario_migration_registry() -> ScenarioMigrationRegistry:
    """Загрузить реестр миграции 406 сценариев v1 из ресурсов пакета."""
    return ScenarioMigrationRegistry.model_validate_json(_read_resource(_MIGRATION_RESOURCE))


def load_interface_registry() -> InterfaceRegistry:
    """Загрузить реестр 20 команд CLI и 8 маршрутов студии из ресурсов пакета."""
    return InterfaceRegistry.model_validate_json(_read_resource(_INTERFACE_RESOURCE))


__all__ = [
    "AddedV2Scenario",
    "CliCommandSpec",
    "InterfaceRegistry",
    "ProvenanceMark",
    "ScenarioDisposition",
    "ScenarioMigrationEntry",
    "ScenarioMigrationRegistry",
    "StudioRouteSpec",
    "load_interface_registry",
    "load_scenario_migration_registry",
]
