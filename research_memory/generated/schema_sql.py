"""Сгенерировано research_memory.codegen из contract.json — руками не править."""

# ruff: noqa: E501
from __future__ import annotations

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    title TEXT NOT NULL,
    topic TEXT NOT NULL,
    version TEXT NOT NULL,
    evidence_class TEXT NOT NULL CHECK (evidence_class IN ('proven_fact', 'candidate', 'recommendation', 'observation', 'norm', 'error_record')),
    conditions TEXT NOT NULL,
    outcome TEXT NOT NULL,
    limitations TEXT NOT NULL,
    body TEXT NOT NULL,
    locations_json TEXT NOT NULL,
    size_bytes INTEGER NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS sources_fts USING fts5(
    source_id UNINDEXED,
    path,
    title,
    topic,
    conditions,
    outcome,
    limitations,
    lemmas,
    body
);

CREATE TABLE IF NOT EXISTS source_chunks (
    chunk_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    path TEXT NOT NULL,
    version TEXT NOT NULL,
    chunk_idx INTEGER NOT NULL,
    heading TEXT NOT NULL,
    body TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED,
    source_id UNINDEXED,
    path,
    heading,
    lemmas,
    body
);

CREATE VIRTUAL TABLE IF NOT EXISTS links_fts USING fts5(
    target_path,
    source_path UNINDEXED,
    description,
    lemmas
);

CREATE TABLE IF NOT EXISTS records (
    record_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('source', 'claim', 'hypothesis', 'experiment', 'decision', 'question')),
    verdict TEXT NOT NULL CHECK (verdict IN ('candidate', 'verified', 'refuted', 'insufficient', 'contradiction', 'superseded')),
    evidence_class TEXT NOT NULL CHECK (evidence_class IN ('proven_fact', 'candidate', 'recommendation', 'observation', 'norm', 'error_record')),
    evidence_scope TEXT NOT NULL DEFAULT 'unspecified' CHECK (evidence_scope IN ('synthetic', 'real', 'literature', 'unspecified')),
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    topic TEXT NOT NULL,
    source_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    applicability TEXT NOT NULL,
    revision_trigger TEXT NOT NULL,
    version INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS record_versions (
    record_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    verdict TEXT NOT NULL CHECK (verdict IN ('candidate', 'verified', 'refuted', 'insufficient', 'contradiction', 'superseded')),
    body TEXT NOT NULL,
    source_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (record_id, version),
    FOREIGN KEY (record_id) REFERENCES records(record_id)
);

CREATE TABLE IF NOT EXISTS links (
    link_id TEXT PRIMARY KEY,
    src_id TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    link_kind TEXT NOT NULL CHECK (link_kind IN ('supports', 'refutes', 'contradicts', 'supersedes', 'derived_from', 'reproduces', 'addresses', 'belongs_to')),
    note TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    protocol_hash TEXT NOT NULL,
    question TEXT NOT NULL,
    method TEXT NOT NULL,
    code_revision TEXT NOT NULL,
    dataset_split TEXT NOT NULL,
    weights TEXT NOT NULL,
    settings_json TEXT NOT NULL,
    metrics_json TEXT NOT NULL,
    budget_json TEXT NOT NULL,
    seed INTEGER NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('running', 'completed', 'failed', 'aborted')),
    executor TEXT NOT NULL,
    worktree TEXT NOT NULL DEFAULT '',
    diff_description TEXT NOT NULL DEFAULT '',
    reproduces_run_id TEXT,
    reproduction_reason TEXT NOT NULL DEFAULT '',
    retry_of_run_id TEXT,
    hypothesis_id TEXT,
    check_id TEXT NOT NULL DEFAULT '',
    result_json TEXT,
    failure_reason TEXT NOT NULL DEFAULT '',
    refusal_code TEXT CHECK (refusal_code IS NULL OR refusal_code IN ('index_unreadable', 'index_missing', 'duplicate_active_run', 'duplicate_completed_run', 'similar_requires_diff', 'reproduction_requires_reason', 'invalid_transition', 'citation_not_found', 'citation_source_missing', 'external_unverified', 'missing_result_fields', 'contract_drift', 'db_error', 'protocol_invalid', 'run_not_found', 'record_not_found', 'archive_unavailable', 'precheck_required', 'precheck_stale')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_runs_unique_active_protocol
    ON runs (protocol_hash) WHERE state = 'running';

CREATE TABLE IF NOT EXISTS run_events (
    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    from_state TEXT,
    to_state TEXT NOT NULL CHECK (to_state IN ('running', 'completed', 'failed', 'aborted')),
    event TEXT NOT NULL,
    actor TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id) REFERENCES runs(run_id)
);

CREATE TABLE IF NOT EXISTS citations (
    citation_id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    source_path TEXT NOT NULL,
    locator TEXT NOT NULL,
    quote TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    verified INTEGER NOT NULL CHECK (verified IN (0, 1)),
    checked_at TEXT NOT NULL,
    FOREIGN KEY (record_id) REFERENCES records(record_id)
);

CREATE TABLE IF NOT EXISTS external_confirmations (
    confirmation_id TEXT PRIMARY KEY,
    record_id TEXT NOT NULL,
    source_ref TEXT NOT NULL,
    source_version TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('candidate', 'verified', 'refuted', 'insufficient', 'contradiction', 'superseded')),
    note TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (record_id) REFERENCES records(record_id)
);

CREATE TABLE IF NOT EXISTS missing_archives (
    archive_path TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    checked_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS prechecks (
    check_id TEXT PRIMARY KEY,
    query TEXT NOT NULL,
    protocol_hash TEXT NOT NULL,
    index_version TEXT NOT NULL,
    matched_source_ids_json TEXT NOT NULL,
    matched_paths_json TEXT NOT NULL,
    context_text TEXT NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('proceed', 'duplicate_active', 'duplicate_completed', 'similar_needs_diff', 'empty_context', 'blocked_index', 'reproduce')),
    executor TEXT NOT NULL,
    worktree TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
