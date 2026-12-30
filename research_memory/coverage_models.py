"""Строгие Pydantic-модели переносимого реестра разбора утверждений (gf#944)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

DEFAULT_REGISTRY_REL = "docs/research-memory/coverage.jsonl"
DEFAULT_EXPECTED_COUNT = 4613

CoverageStage = Literal["pending", "partial", "full"]
CoverageVerdict = Literal["verified", "insufficient", "superseded"]

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ITEM_ID_RE = re.compile(r"^cc-[a-zA-Z0-9._-]+$")


def is_safe_rel_path(raw: str) -> bool:
    """Проверяет, что относительный путь не содержит .., абсолютного префикса и .env."""
    if not raw or "\x00" in raw or "\\" in raw or raw.startswith("/"):
        return False
    parts = [p for p in raw.split("/") if p]
    if not parts:
        return False
    if any(p in (".", "..", "incoming", ".env") or p.startswith(".env.") for p in parts):
        return False
    return True


def part_id_for(item_id: str, index: int) -> str:
    """Стабильный идентификатор части фрагмента."""
    return f"{item_id}#p{index}"


class _StrictFrozen(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class CoveragePart(_StrictFrozen):
    end: int = Field(gt=0)
    verdict: CoverageVerdict
    reason: str = Field(min_length=1)
    refs: tuple[str, ...] = ()

    @field_validator("reason")
    @classmethod
    def _non_empty_reason(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("reason must be non-empty")
        return value

    @field_validator("refs")
    @classmethod
    def _safe_refs(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        for ref in values:
            if not is_safe_rel_path(ref):
                raise ValueError(f"небезопасный путь в refs: {ref}")
        return values


class CoverageItem(_StrictFrozen):
    id: str = Field(min_length=4)
    path: str = Field(min_length=1)
    topic: str = Field(min_length=1)
    source_sha256: str = Field(min_length=64, max_length=64)
    locator: str = Field(min_length=1)
    stage: CoverageStage
    parts: tuple[CoveragePart, ...] = ()

    @field_validator("id")
    @classmethod
    def _valid_id(cls, value: str) -> str:
        if not _ITEM_ID_RE.match(value):
            raise ValueError(f"недопустимый id (ожидается cc-...): {value}")
        return value

    @field_validator("path")
    @classmethod
    def _safe_path(cls, value: str) -> str:
        if not is_safe_rel_path(value):
            raise ValueError(f"небезопасный путь: {value}")
        return value

    @field_validator("topic")
    @classmethod
    def _non_empty_topic(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("topic must be non-empty")
        return value

    @field_validator("source_sha256")
    @classmethod
    def _valid_sha(cls, value: str) -> str:
        if not _SHA256_RE.match(value):
            raise ValueError(f"недопустимый SHA-256: {value}")
        return value


class CoveragePartView(_StrictFrozen):
    part_id: str
    item_id: str
    path: str
    source_sha256: str
    locator: str
    start: int
    end: int
    verdict: CoverageVerdict
    reason: str
    refs: tuple[str, ...]
    quote: str


class CoverageShowResult(_StrictFrozen):
    id: str
    path: str
    topic: str
    source_sha256: str
    locator: str
    stage: CoverageStage
    text_length: int
    parts: tuple[CoveragePartView, ...]


class TopicCoverageStats(_StrictFrozen):
    items: int
    by_stage: dict[str, int]
    by_verdict: dict[str, int]
    gap_reasons: dict[str, int]
    next_step: str


class CoverageCheckReport(_StrictFrozen):
    ok: bool
    total: int
    expected_count: int
    registry_path: str
    by_stage: dict[str, int]
    by_verdict: dict[str, int]
    by_topic: dict[str, TopicCoverageStats]
    gap_reasons: dict[str, int]
    errors: tuple[str, ...]


class CoverageDeltaStats(_StrictFrozen):
    input_total: int
    registry_total: int
    skipped_full: int
    new: int
    changed: int
    incomplete: int
    removed: int
    stale_not_carried: int
    output_count: int
    output_path: str
