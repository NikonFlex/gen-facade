"""Строгие Pydantic-модели пакета проверки кандидатов gf#944 (единый источник схем)."""

from __future__ import annotations

import hashlib
import json
import re
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from research_memory.generated.enums import Verdict

DEFAULT_RULES_VERSION = "verify-v1.0.0"
DEFAULT_MODEL_NAME = "glm-unspecified"
_LINE_LOCATOR_RE = re.compile(r"^line:(\d+)(?:-(\d+))?$")


class VerificationLabel(StrEnum):
    RESULT = "result"
    HYPOTHESIS = "hypothesis"
    LIMITATION = "limitation"
    OTHER = "other"


class _StrictFrozen(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")


class VerificationInputItem(_StrictFrozen):
    id: str = Field(min_length=1)
    source_sha256: str = Field(min_length=1)
    locator: str = Field(min_length=1)
    text: str = Field(min_length=1)


class ModelPacketItem(_StrictFrozen):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class ModelAnswerItem(_StrictFrozen):
    id: str = Field(min_length=1)
    label: VerificationLabel
    quote: str = ""

    @field_validator("label", mode="before")
    @classmethod
    def _coerce_label_str(cls, value: object) -> object:
        if isinstance(value, str):
            return VerificationLabel(value)
        return value

    @model_validator(mode="after")
    def _require_quote_unless_other(self) -> ModelAnswerItem:
        if self.label is not VerificationLabel.OTHER and not self.quote.strip():
            raise ValueError(f"quote is required for label={self.label.value}")
        return self


class VerificationRejection(_StrictFrozen):
    id: str
    reason: str
    detail: str


class PrepareReport(_StrictFrozen):
    accepted: int
    cache_hits: int
    rejected: int
    packet_count: int
    output_path: str
    rules_version: str
    model: str
    rejections: tuple[VerificationRejection, ...] = ()


class IngestReport(_StrictFrozen):
    accepted: int
    rejected: int
    skipped_cached: int
    rules_version: str
    model: str
    rejections: tuple[VerificationRejection, ...] = ()


class DecisionRecord(_StrictFrozen):
    decision_id: int
    item_id: str
    cache_key: str
    source_sha256: str
    locator: str
    verdict: Verdict
    author: str
    reason: str
    created_at: str


class VerificationReport(_StrictFrozen):
    candidates: int
    verified_extractions: int
    cache_hits: int
    ingest_errors: int
    decisions_total: int
    by_verdict: dict[str, int]
    by_label: dict[str, int]
    recent_errors: tuple[VerificationRejection, ...] = ()
    answer_schema: dict[str, Any]


def compute_cache_key(
    *,
    source_sha256: str,
    locator: str,
    text: str,
    rules_version: str,
    model: str,
) -> str:
    payload = {
        "source_sha256": source_sha256,
        "locator": locator,
        "text": text,
        "rules_version": rules_version,
        "model": model,
    }
    hasher = hashlib.sha256()
    raw = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    hasher.update(raw.encode("utf-8"))
    return hasher.hexdigest()


def extract_line_slice(blob_text: str, locator: str) -> str:
    match = _LINE_LOCATOR_RE.match(locator.strip())
    if not match:
        raise ValueError(f"недопустимый диапазон строк: {locator}")
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else start
    lines = blob_text.splitlines()
    if start < 1 or end < start or end > len(lines):
        raise ValueError(f"диапазон {locator} вне границ файла ({len(lines)} строк)")
    return "\n".join(lines[start - 1 : end])


def generate_answer_json_schema() -> dict[str, Any]:
    schema = ModelAnswerItem.model_json_schema()
    schema["properties"]["label"]["enum"] = [m.value for m in VerificationLabel]
    return schema


def generate_glm_instruction() -> str:
    schema = generate_answer_json_schema()
    labels = ", ".join(m.value for m in VerificationLabel)
    return (
        "Классифицируй каждый элемент входного массива {id, text}.\n"
        f"Допустимые значения label: {labels}.\n"
        "Поле quote обязательно (кроме label=other) и должно быть ТОЧНОЙ подстрокой text.\n"
        "Верни ТОЛЬКО JSON-массив объектов по схеме:\n"
        f"{json.dumps(schema, ensure_ascii=False, indent=2)}"
    )
