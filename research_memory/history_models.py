"""Строгие модели данных локального детерминированного переноса истории (gf#944)."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from research_memory.generated.enums import EvidenceClass, EvidenceScope, RecordKind, Verdict

RULES_VERSION = "hist-v1.3.0"
FORMAT_RULES_VERSIONS: dict[str, str] = {
    ".csv": "hist-v1.3.1",
    ".tsv": "hist-v1.3.1",
}
SCHEMA_VERSION = "1"
DEFAULT_MAX_DB_MB = 1500
HISTORY_SUFFIXES = frozenset({".md", ".tsv", ".csv", ".json"})


def rules_version_for_path(path: str) -> str:
    """Возвращает версию правил извлечения для конкретного формата источника."""
    return FORMAT_RULES_VERSIONS.get(Path(path).suffix.lower(), RULES_VERSION)


def parse_issue_label(raw: str) -> tuple[str, str]:
    """Разбирает метку проверки на точный код до ':' и остаток payload."""
    code, sep, payload = str(raw).partition(":")
    return code, (payload if sep else "")

ParseStatus = Literal[
    "extracted",
    "duplicate",
    "no_research_content",
    "error",
    "partial",
    "skipped_pilot",
]


class _StrictFrozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class HistoryExclusion(_StrictFrozen):
    path: str
    origin: str
    reason: str
    detail: str = ""


class HistoryOccurrence(_StrictFrozen):
    sha256: str
    path: str
    source_kind: str
    origin: str
    commit_sha: str = ""
    parent_commit_sha: str = ""
    git_blob_sha: str = ""
    old_git_blob_sha: str = ""
    commit_ts: int = 0
    git_status: str = ""
    is_current: bool = False
    version_num: int = 1
    predecessor_sha256: str = ""


class HistoryBlobRecord(_StrictFrozen):
    sha256: str
    size_bytes: int
    encoding: str
    doc_type: str
    title: str
    topic: str
    is_binary: bool = False


class EvidenceCheckResult(_StrictFrozen):
    quote_verified: bool
    numbers: tuple[str, ...] = ()
    units: tuple[str, ...] = ()
    issues: tuple[str, ...] = ()


class HistoryCard(EvidenceCheckResult):
    card_id: str
    sha256: str
    kind: RecordKind
    verdict: Verdict = Verdict.CANDIDATE
    evidence_class: EvidenceClass = EvidenceClass.CANDIDATE
    evidence_scope: EvidenceScope = EvidenceScope.UNSPECIFIED
    topic: str
    title: str
    body: str
    locator: str
    quote: str
    conditions: str = ""
    outcome: str = ""
    limitations: str = ""
    applicability: str = "unknown"
    revision_trigger: str = "source_updated_or_contradicted"
    extra: dict[str, Any] = Field(default_factory=dict)


class BlobExtractionResult(_StrictFrozen):
    sha256: str
    status: ParseStatus
    cards: tuple[HistoryCard, ...] = ()
    reason: str = ""
    error_detail: str = ""


class HistoryLink(_StrictFrozen):
    src_id: str
    dst_id: str
    link_kind: str
    note: str = ""


class HistoryImportResult(_StrictFrozen):
    rules_version: str
    pilot_mode: bool
    total_locations: int
    unique_blobs: int
    extracted_blobs: int
    parsed_fresh: int
    cache_hits: int
    no_research_content: int
    parse_errors: int
    skipped_pilot: int
    excluded_count: int
    total_cards: int
    db_size_bytes: int
    max_db_bytes: int


class TopicCoverage(_StrictFrozen):
    topic: str
    blobs: int
    cards: int
    needs_review: int


class HistoryCoverageReport(_StrictFrozen):
    schema_version: str
    rules_version: str
    applied_rules_versions: dict[str, int] = Field(default_factory=dict)
    total_locations: int
    current_locations: int
    historical_locations: int
    unique_blobs: int
    covered_blobs: int
    extracted_blobs: int
    duplicate_locations: int
    no_research_content: int
    parse_errors: int
    partial_blobs: int
    skipped_pilot: int
    excluded_count: int
    exclusions_by_reason: dict[str, int]
    total_cards: int
    cards_by_kind: dict[str, int]
    cards_by_verdict: dict[str, int]
    quote_verified_cards: int
    review_queue_count: int
    contradiction_count: int
    number_mismatch_count: int
    unit_mismatch_count: int = 0
    topics: tuple[TopicCoverage, ...]
    db_size_bytes: int
    remaining_blobs: int
    errors_sample: tuple[str, ...]
