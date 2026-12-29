"""Единый строгий валидатор цитат и привязки к версии/строкам источника."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from research_memory.generated.enums import (
    EvidenceClass,
    EvidenceScope,
    RecordKind,
    RefusalCode,
    Verdict,
)
from research_memory.state import MemoryRefusal

LINE_LOCATOR_RE = re.compile(r"^line:(\d+)(?:-(\d+))?$")
_LEGACY_APPLICABILITY_SCOPE: dict[str, EvidenceScope] = {
    "synthetic": EvidenceScope.SYNTHETIC,
    "синтетика": EvidenceScope.SYNTHETIC,
    "real": EvidenceScope.REAL,
    "real_houses": EvidenceScope.REAL,
    "реальные дома": EvidenceScope.REAL,
    "literature": EvidenceScope.LITERATURE,
    "литература": EvidenceScope.LITERATURE,
}


class MemoryCardInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    record_id: str = Field(min_length=1)
    kind: RecordKind
    verdict: Verdict
    evidence_class: EvidenceClass
    evidence_scope: EvidenceScope = EvidenceScope.UNSPECIFIED
    topic: str = Field(min_length=1)
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    source_path: str = Field(min_length=1)
    locator: str = Field(min_length=1)
    quote: str = ""
    source_sha256: str = ""
    applicability: str = Field(min_length=1)
    revision_trigger: str = Field(min_length=1)
    linked_results: tuple[str, ...] = ()

    @model_validator(mode="before")
    @classmethod
    def _decode_legacy_scope(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        if data.get("evidence_scope") is not None:
            return data
        raw_app = str(data.get("applicability", "")).strip().lower()
        mapped = _LEGACY_APPLICABILITY_SCOPE.get(raw_app)
        if mapped is not None:
            return {**data, "evidence_scope": mapped}
        return data


class MemoryCardRegistry(BaseModel):
    model_config = ConfigDict(frozen=True)

    schema_version: str = Field(min_length=1)
    cards: tuple[MemoryCardInput, ...] = ()


def load_memory_cards(path: Path) -> MemoryCardRegistry:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    return MemoryCardRegistry.model_validate(raw)


def _safe_source_file(repo_root: Path, source_path: str, record_id: str) -> Path:
    rel = Path(source_path)
    if rel.is_absolute() or ".." in rel.parts:
        raise MemoryRefusal(
            RefusalCode.CITATION_SOURCE_MISSING,
            detail=f"{record_id}: недопустимый путь {source_path}",
        )
    candidate = repo_root / rel
    if candidate.is_symlink():
        raise MemoryRefusal(
            RefusalCode.CITATION_SOURCE_MISSING,
            detail=f"{record_id}: симлинк запрещён {source_path}",
        )
    resolved_root = repo_root.resolve()
    resolved = candidate.resolve()
    if resolved_root not in resolved.parents or not resolved.is_file():
        raise MemoryRefusal(
            RefusalCode.CITATION_SOURCE_MISSING,
            detail=f"{record_id}: файл не найден {source_path}",
        )
    return resolved


def _slice_locator(text: str, locator: str, record_id: str, *, strict_line: bool) -> str:
    match = LINE_LOCATOR_RE.match(locator.strip())
    if not match:
        if strict_line:
            raise MemoryRefusal(
                RefusalCode.CITATION_NOT_FOUND,
                detail=f"{record_id}: недопустимый диапазон {locator}",
            )
        return text
    start = int(match.group(1))
    end = int(match.group(2)) if match.group(2) else start
    lines = text.splitlines()
    if start < 1 or end < start or end > len(lines):
        raise MemoryRefusal(
            RefusalCode.CITATION_NOT_FOUND,
            detail=f"{record_id}: диапазон {locator} вне границ файла ({len(lines)} строк)",
        )
    return "\n".join(lines[start - 1 : end])


def verify_source_citation(
    *,
    repo_root: Path,
    record_id: str,
    source_path: str,
    locator: str,
    quote: str,
    expected_sha256: str = "",
    require_sha256: bool = False,
    strict_line: bool = True,
) -> str:
    """Проверяет путь, отсутствие симлинков, SHA-256 и точную цитату в диапазоне строк."""
    if not quote.strip():
        raise MemoryRefusal(
            RefusalCode.CITATION_NOT_FOUND,
            detail=f"{record_id}: пустая цитата",
        )
    if require_sha256 and not expected_sha256.strip():
        raise MemoryRefusal(
            RefusalCode.EXTERNAL_UNVERIFIED,
            detail=f"{record_id}: отсутствует обязательный source_sha256",
        )
    target = _safe_source_file(repo_root, source_path, record_id)
    raw = target.read_bytes()
    actual_sha = hashlib.sha256(raw).hexdigest()
    if expected_sha256 and actual_sha != expected_sha256:
        raise MemoryRefusal(
            RefusalCode.EXTERNAL_UNVERIFIED,
            detail=f"{record_id}: sha256 не совпал для {source_path}",
        )
    text = raw.decode("utf-8", errors="replace")
    scoped = _slice_locator(text, locator, record_id, strict_line=strict_line)
    if quote not in scoped:
        raise MemoryRefusal(
            RefusalCode.CITATION_NOT_FOUND,
            detail=f"{record_id} @ {source_path}:{locator}",
        )
    return actual_sha


def verify_card_citation(repo_root: Path, card: MemoryCardInput) -> str:
    """Единая строгая проверка цитаты и SHA-256 карточки знания."""
    return verify_source_citation(
        repo_root=repo_root,
        record_id=card.record_id,
        source_path=card.source_path,
        locator=card.locator,
        quote=card.quote,
        expected_sha256=card.source_sha256,
        require_sha256=True,
        strict_line=True,
    )
