"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

from __future__ import annotations

from enum import StrEnum


class RecordKind(StrEnum):
    SOURCE = "source"
    CLAIM = "claim"
    HYPOTHESIS = "hypothesis"
    EXPERIMENT = "experiment"
    DECISION = "decision"
    QUESTION = "question"


class Verdict(StrEnum):
    CANDIDATE = "candidate"
    VERIFIED = "verified"
    REFUTED = "refuted"
    INSUFFICIENT = "insufficient"
    CONTRADICTION = "contradiction"
    SUPERSEDED = "superseded"


class RunState(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    ABORTED = "aborted"


class ActorRole(StrEnum):
    EXECUTOR = "executor"
    SYSTEM = "system"
    REVIEWER = "reviewer"


class LinkKind(StrEnum):
    SUPPORTS = "supports"
    REFUTES = "refutes"
    CONTRADICTS = "contradicts"
    SUPERSEDES = "supersedes"
    DERIVED_FROM = "derived_from"
    REPRODUCES = "reproduces"
    ADDRESSES = "addresses"
    BELONGS_TO = "belongs_to"


class EvidenceClass(StrEnum):
    PROVEN_FACT = "proven_fact"
    CANDIDATE = "candidate"
    RECOMMENDATION = "recommendation"
    OBSERVATION = "observation"
    NORM = "norm"
    ERROR_RECORD = "error_record"


class EvidenceScope(StrEnum):
    SYNTHETIC = "synthetic"
    REAL = "real"
    LITERATURE = "literature"
    UNSPECIFIED = "unspecified"


class CheckDecision(StrEnum):
    PROCEED = "proceed"
    DUPLICATE_ACTIVE = "duplicate_active"
    DUPLICATE_COMPLETED = "duplicate_completed"
    SIMILAR_NEEDS_DIFF = "similar_needs_diff"
    EMPTY_CONTEXT = "empty_context"
    BLOCKED_INDEX = "blocked_index"
    REPRODUCE = "reproduce"


class RefusalCode(StrEnum):
    INDEX_UNREADABLE = "index_unreadable"
    INDEX_MISSING = "index_missing"
    DUPLICATE_ACTIVE_RUN = "duplicate_active_run"
    DUPLICATE_COMPLETED_RUN = "duplicate_completed_run"
    SIMILAR_REQUIRES_DIFF = "similar_requires_diff"
    REPRODUCTION_REQUIRES_REASON = "reproduction_requires_reason"
    INVALID_TRANSITION = "invalid_transition"
    CITATION_NOT_FOUND = "citation_not_found"
    CITATION_SOURCE_MISSING = "citation_source_missing"
    EXTERNAL_UNVERIFIED = "external_unverified"
    MISSING_RESULT_FIELDS = "missing_result_fields"
    CONTRACT_DRIFT = "contract_drift"
    DB_ERROR = "db_error"
    PROTOCOL_INVALID = "protocol_invalid"
    RUN_NOT_FOUND = "run_not_found"
    RECORD_NOT_FOUND = "record_not_found"
    ARCHIVE_UNAVAILABLE = "archive_unavailable"
    PRECHECK_REQUIRED = "precheck_required"
    PRECHECK_STALE = "precheck_stale"
