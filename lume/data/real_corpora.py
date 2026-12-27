"""Локальные манифесты ИЖС. Заголовок Record и допуск предоставляет реестр экзамена."""

import hashlib
from collections.abc import Iterable
from enum import StrEnum

from pydantic import BaseModel, Field, StrictBool, TypeAdapter

from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.migration_registry import ProvenanceMark
from lume.data.markup_schema import FacadeMarkupSheet
from lume.data.records import ExamPermit, Identifier, Purpose, Record, Split, _authorize


class StroimDomProject(BaseModel):
    model_config = FROZEN_CONFIG

    project_id: Identifier
    mark: ProvenanceMark
    sheet: FacadeMarkupSheet


def load_stroim_dom_corpus(
    record: Record, purpose: Purpose, permit: ExamPermit | None = None
) -> tuple[StroimDomProject, ...]:
    """Один pin покрывает байты всего JSON-массива, включая разметку и происхождение."""
    if record.split is not Split.TEST or record.pin.source_id != "строим.дом.рф":
        raise PermissionError("Требуется тестовый манифест строим.дом.рф")
    _authorize(record, purpose, permit)
    payload = record.read()
    if hashlib.sha256(payload).hexdigest() != record.pin.body_sha256:
        raise ValueError("Нарушена привязка SHA-256 манифеста строим.дом.рф")
    rows = TypeAdapter(tuple[StroimDomProject, ...]).validate_json(payload)
    if not rows or len({row.project_id for row in rows}) != len(rows):
        raise ValueError("Пустой манифест или повтор проекта")
    if any(row.mark is not ProvenanceMark.MEASURED for row in rows):
        raise ValueError("Для реального экзамена допустимы только измеренные листы")
    return rows


class BuildingNetEntry(BaseModel):
    """Нормализованная карточка объекта с назначением и числом полных этажей."""

    model_config = FROZEN_CONFIG

    source: Identifier = "BuildingNet"
    building_id: Identifier
    category: str = Field(min_length=1)
    full_storeys: int = Field(strict=True, ge=1)
    has_attic: StrictBool = False


class _ResidentialCategory(StrEnum):
    HOUSE = "house"
    COTTAGE = "cottage"
    SINGLE_FAMILY = "single_family_house"


def extract_buildingnet_cottages(
    entries: Iterable[BuildingNetEntry], *, non_commercial_confirmed: bool = False
) -> tuple[BuildingNetEntry, ...]:
    if non_commercial_confirmed is not True:
        raise PermissionError("Подтвердите некоммерческое использование BuildingNet")
    selected = []
    for entry in entries:
        if entry.source != "BuildingNet":
            raise PermissionError(f"Запрещён источник {entry.source}, включая SYNBUILD-3D")
        if entry.full_storeys <= 2 and entry.category.casefold() in _ResidentialCategory:
            selected.append(entry)
    return tuple(selected)
