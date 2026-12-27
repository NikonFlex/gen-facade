"""Заголовок передаёт доверенный реестр. Тело читается после проверки всей партии."""

import hashlib
import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, Field, model_validator

from lume.contracts import HouseSpec, PlanIR, RoofKind, SiteIR, SiteProvenance
from lume.contracts.base import FROZEN_CONFIG
from lume.contracts.migration_registry import ProvenanceMark

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Identifier = Annotated[str, Field(pattern=r"^\S+$")]


class Template(StrEnum):
    RECTANGLE = "rectangle"
    L = "l"
    T = "t"
    U = "u"
    BAY = "bay"
    EXTENSION = "extension"


class Recipe(BaseModel):
    model_config = FROZEN_CONFIG

    template: Template = Template.RECTANGLE
    roof: RoofKind = RoofKind.GABLE
    full_storeys: int = Field(default=1, ge=1, le=2, strict=True)
    has_attic: bool = False
    style_profile_id: int = Field(default=1, ge=1, le=24, strict=True)
    threshold_ulx: int = Field(default=150_000_000, gt=0, strict=True)

    @model_validator(mode="after")
    def check_levels(self) -> Self:
        if self.has_attic and self.roof is RoofKind.FLAT:
            raise ValueError("Мансарда требует скатной крыши")
        if self.template is Template.EXTENSION and self.full_storeys != 2:
            raise ValueError("Пристройка требует двухэтажной основной части")
        return self


def _digest(model: BaseModel) -> str:
    raw = json.dumps(
        model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(raw.encode()).hexdigest()


class Origin(BaseModel):
    model_config = FROZEN_CONFIG

    seed: int = Field(ge=0, strict=True)
    mark: ProvenanceMark
    lattice_hash: Digest


class Manifest(Origin):
    plan_sha256: Digest
    site_sha256: Digest
    spec_sha256: Digest
    recipe_sha256: Digest
    style_profile_id: int
    site_provenance: SiteProvenance


class Example(Origin):
    plan: PlanIR
    site: SiteIR
    spec: HouseSpec
    recipe: Recipe

    @property
    def manifest(self) -> Manifest:
        return Manifest(
            seed=self.seed,
            mark=self.mark,
            lattice_hash=self.lattice_hash,
            plan_sha256=_digest(self.plan),
            site_sha256=_digest(self.site),
            spec_sha256=_digest(self.spec),
            recipe_sha256=_digest(self.recipe),
            style_profile_id=self.spec.style_profile_id,
            site_provenance=self.site.provenance,
        )


class Split(StrEnum):
    TRAIN = "train"
    VAL = "val"
    TEST = "test"


class Purpose(StrEnum):
    TRAIN = "train"
    CALIBRATE = "calibrate"
    SYNTHESIZE = "synthesize"
    VALIDATE = "validate"
    EXAM = "exam"


class SourcePin(BaseModel):
    model_config = FROZEN_CONFIG

    source_id: Identifier
    version: Identifier
    body_sha256: Digest


class ExamPermit(BaseModel):
    model_config = FROZEN_CONFIG

    pin: SourcePin


@dataclass(frozen=True, slots=True)
class Record:
    split: Split
    pin: SourcePin
    read: Callable[[], bytes]


class LoadedRecord(BaseModel):
    model_config = FROZEN_CONFIG

    split: Split
    pin: SourcePin
    inputs: Example
    manifest: Manifest


def _authorize(row: Record, purpose: Purpose, permit: ExamPermit | None) -> None:
    if isinstance(purpose, Purpose):
        if row.split is Split.TRAIN or (row.split is Split.VAL and purpose is Purpose.VALIDATE):
            return
        if row.split is Split.TEST and purpose is Purpose.EXAM:
            if isinstance(permit, ExamPermit) and permit.pin == row.pin:
                return
    raise PermissionError(f"Недопустимый сплит {row.split} для {purpose}")


def _decode(record: Record) -> LoadedRecord:
    raw = record.read()
    if hashlib.sha256(raw).hexdigest() != record.pin.body_sha256:
        raise ValueError(f"SHA-256 не совпадает с {record.pin}")
    inputs = Example.model_validate_json(raw)
    return LoadedRecord(split=record.split, pin=record.pin, inputs=inputs, manifest=inputs.manifest)


def load_records(
    records: Iterable[Record], purpose: Purpose, permit: ExamPermit | None = None
) -> tuple[LoadedRecord, ...]:
    """Принимает только один источник одной версии, включая итераторы заголовков."""
    batch = tuple(records)
    for row in batch:
        _authorize(row, purpose, permit)
        first = batch[0].pin
        if (row.pin.source_id, row.pin.version) != (first.source_id, first.version):
            raise ValueError(f"Конфликт версий {first} и {row.pin}")
    return tuple(_decode(row) for row in batch)
