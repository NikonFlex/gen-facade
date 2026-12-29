"""Строгие модели детерминированной консолидации архива истории (gf#944)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CONSOLIDATE_RULES_VERSION = "cons-v1.0.0"
CONSOLIDATED_SCHEMA_VERSION = "1"
CONSOLIDATED_DB_NAME = "consolidated.sqlite3"
HISTORY_DB_NAME = "history.sqlite3"

MaterialClass = Literal[
    "substantive_experiment",
    "substantive_claim",
    "service_template",
    "task",
    "journal",
    "registry",
    "raw_data",
    "numeric_row",
]


class _StrictFrozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CardExtraPayload(BaseModel):
    """Типизированные поля extra_json; нерелевантные ключи (heading, row_num...) пропускаются."""

    model_config = ConfigDict(frozen=True, strict=True, extra="ignore")

    comparison_type: str = ""
    budget: str = ""


class RawHistoryCardRow(_StrictFrozen):
    card_id: str
    sha256: str
    path: str
    kind: str
    verdict: str
    evidence_class: str
    topic: str
    title: str
    body: str
    locator: str
    conditions: str
    outcome: str
    limitations: str
    issues_json: str
    extra_json: str
    is_current: bool


class ConsolidatedCandidate(_StrictFrozen):
    cand_id: str
    group_key: str
    path: str
    topic: str
    kind: str
    verdict: str
    evidence_class: str
    material_class: MaterialClass
    title: str
    summary: str
    conditions: str
    outcome: str
    limitations: str
    protocol_key: str
    budget: str
    is_current: bool
    version_count: int
    has_issues: bool
    issues_json: str
    primary_card_id: str
    primary_sha256: str
    primary_locator: str
    card_ids: tuple[str, ...] = ()


class ExperimentGroup(_StrictFrozen):
    group_id: str
    path: str
    protocol_key: str
    title: str
    budgets: tuple[str, ...]
    cand_ids: tuple[str, ...]
    is_current: bool


class ConsolidationReport(_StrictFrozen):
    schema_version: str
    rules_version: str
    source_history_rules_version: str
    source_history_fingerprint: str
    active_cards_seen: int
    hidden_skipped_or_error: int
    unique_candidates: int
    deduplicated_version_dups: int
    current_candidates: int
    historical_candidates: int
    review_queue_unique: int
    by_material_class: dict[str, int] = Field(default_factory=dict)
    by_topic: dict[str, int] = Field(default_factory=dict)
    by_kind: dict[str, int] = Field(default_factory=dict)
    by_exclusion_reason: dict[str, int] = Field(default_factory=dict)
    experiment_groups_count: int = 0
    db_size_bytes: int = 0


class ConsolidationBuildResult(_StrictFrozen):
    rules_version: str
    source_history_fingerprint: str
    active_cards_seen: int
    unique_candidates: int
    deduplicated_version_dups: int
    hidden_skipped_or_error: int
    experiment_groups_count: int
    db_size_bytes: int
