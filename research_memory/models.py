"""Замороженные модели данных подсистемы research_memory."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from research_memory.generated.enums import (
    CheckDecision,
    EvidenceClass,
    EvidenceScope,
    LinkKind,
    RecordKind,
    RefusalCode,
    RunState,
    Verdict,
)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class InventoryItem(_Frozen):
    sha256: str
    title: str
    doc_type: str
    size_bytes: int
    locations: tuple[str, ...]


class InventoryReport(_Frozen):
    repo_root: str
    items: tuple[InventoryItem, ...]
    branches: tuple[str, ...]
    worktrees: tuple[str, ...]
    missing_archives: tuple[str, ...]
    duplicate_locations_saved: int


class KnowledgeRecord(_Frozen):
    record_id: str
    kind: RecordKind
    verdict: Verdict
    evidence_class: EvidenceClass
    title: str
    body: str
    topic: str
    source_path: str
    locator: str
    applicability: str
    evidence_scope: EvidenceScope = EvidenceScope.UNSPECIFIED
    revision_trigger: str
    version: int
    created_at: str
    updated_at: str


class LinkEntry(_Frozen):
    link_id: str
    src_id: str
    dst_id: str
    link_kind: LinkKind
    note: str
    created_at: str


class CitationCheck(_Frozen):
    citation_id: str
    record_id: str
    source_path: str
    locator: str
    quote: str
    source_sha256: str
    verified: bool
    checked_at: str


class SearchHit(_Frozen):
    source_id: str
    path: str
    title: str
    topic: str
    score: float
    evidence_class: EvidenceClass
    conditions: str
    outcome: str
    limitations: str
    snippet: str
    related_ids: tuple[str, ...] = ()
    open_questions: tuple[str, ...] = ()


class GapTopic(_Frozen):
    topic: str
    label: str
    synthetic_count: int
    real_count: int
    norm_count: int
    literature_count: int
    unclassified_count: int = 0
    open_questions: int
    priority: int
    priority_reason: str
    sources: tuple[str, ...]


class GapReport(_Frozen):
    generated_at: str
    topics: tuple[GapTopic, ...] = Field(default_factory=tuple)


class RunRecord(_Frozen):
    run_id: str
    protocol_hash: str
    question: str
    method: str
    code_revision: str
    dataset_split: str
    weights: str
    settings: dict[str, Any]
    metrics: list[str]
    budget: dict[str, Any]
    seed: int
    state: RunState
    executor: str
    worktree: str
    diff_description: str
    reproduces_run_id: str | None
    reproduction_reason: str
    retry_of_run_id: str | None
    hypothesis_id: str | None
    check_id: str = ""
    result: dict[str, Any] | None
    failure_reason: str
    refusal_code: RefusalCode | None
    created_at: str
    updated_at: str


class PrecheckRecord(_Frozen):
    check_id: str
    query: str
    protocol_hash: str
    index_version: str
    matched_source_ids: tuple[str, ...]
    matched_paths: tuple[str, ...]
    context_text: str
    decision: CheckDecision
    executor: str
    worktree: str
    created_at: str
