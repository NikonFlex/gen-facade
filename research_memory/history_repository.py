"""Репозиторий вспомогательной БД history.sqlite3 (весь SQL проекта истории — только здесь)."""

from __future__ import annotations

import collections.abc
import json
import sqlite3
import zlib
from pathlib import Path
from typing import Any

from research_memory.history_models import (
    RULES_VERSION,
    SCHEMA_VERSION,
    BlobExtractionResult,
    HistoryBlobRecord,
    HistoryCard,
    HistoryCoverageReport,
    HistoryExclusion,
    HistoryLink,
    HistoryOccurrence,
    TopicCoverage,
    parse_issue_label,
)

HISTORY_DB_NAME = "history.sqlite3"
_LATEST_LOC_EXPR = (
    "(SELECT l.{col} FROM locations l WHERE l.sha256 = {alias}.sha256 "
    "ORDER BY l.is_current DESC, l.commit_ts DESC, l.path ASC LIMIT 1)"
)
_ACTIVE_CARD_FILTER = (
    "EXISTS (SELECT 1 FROM locations l WHERE l.sha256 = c.sha256) "
    "AND COALESCE((SELECT po.status FROM parse_outcomes po WHERE po.sha256 = c.sha256), '') "
    "!= 'skipped_pilot'"
)

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS blobs (
    sha256 TEXT PRIMARY KEY,
    content_zlib BLOB NOT NULL,
    size_bytes INTEGER NOT NULL,
    encoding TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    title TEXT NOT NULL,
    topic TEXT NOT NULL,
    is_binary INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS locations (
    loc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL,
    path TEXT NOT NULL,
    source_kind TEXT NOT NULL,
    origin TEXT NOT NULL,
    commit_sha TEXT NOT NULL,
    parent_commit_sha TEXT NOT NULL,
    git_blob_sha TEXT NOT NULL,
    old_git_blob_sha TEXT NOT NULL,
    commit_ts INTEGER NOT NULL,
    git_status TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    version_num INTEGER NOT NULL,
    predecessor_sha256 TEXT NOT NULL,
    UNIQUE(origin, sha256, commit_sha)
);

CREATE INDEX IF NOT EXISTS idx_locations_sha ON locations(sha256);
CREATE INDEX IF NOT EXISTS idx_locations_path ON locations(path);
CREATE INDEX IF NOT EXISTS idx_locations_current ON locations(is_current);

CREATE TABLE IF NOT EXISTS exclusions (
    excl_id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    origin TEXT NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT NOT NULL,
    UNIQUE(path, origin, reason)
);

CREATE TABLE IF NOT EXISTS fragment_cache (
    cache_key TEXT PRIMARY KEY,
    rules_version TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    status TEXT NOT NULL,
    reason TEXT NOT NULL,
    error_detail TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS parse_outcomes (
    sha256 TEXT PRIMARY KEY,
    rules_version TEXT NOT NULL,
    status TEXT NOT NULL,
    card_count INTEGER NOT NULL,
    reason TEXT NOT NULL,
    error_detail TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cards (
    card_id TEXT PRIMARY KEY,
    sha256 TEXT NOT NULL,
    kind TEXT NOT NULL,
    verdict TEXT NOT NULL,
    evidence_class TEXT NOT NULL,
    evidence_scope TEXT NOT NULL,
    topic TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    locator TEXT NOT NULL,
    quote TEXT NOT NULL,
    quote_verified INTEGER NOT NULL,
    numbers_json TEXT NOT NULL,
    units_json TEXT NOT NULL,
    issues_json TEXT NOT NULL,
    conditions TEXT NOT NULL,
    outcome TEXT NOT NULL,
    limitations TEXT NOT NULL,
    applicability TEXT NOT NULL,
    revision_trigger TEXT NOT NULL,
    extra_json TEXT NOT NULL,
    is_current INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_cards_sha ON cards(sha256);
CREATE INDEX IF NOT EXISTS idx_cards_topic ON cards(topic);

CREATE TABLE IF NOT EXISTS links (
    src_id TEXT NOT NULL,
    dst_id TEXT NOT NULL,
    link_kind TEXT NOT NULL,
    note TEXT NOT NULL,
    PRIMARY KEY (src_id, dst_id, link_kind)
);

CREATE VIRTUAL TABLE IF NOT EXISTS cards_fts USING fts5(
    title,
    body,
    conditions,
    outcome,
    limitations,
    content='cards',
    content_rowid='rowid',
    tokenize = 'unicode61'
);
"""


def cache_key_for(rules_version: str, sha256: str) -> str:
    return f"{rules_version}:{sha256}"


def _resolve_cache_entry(row: dict[str, Any] | None, card_cnt: int) -> dict[str, str] | None:
    if row is None:
        return None
    status = str(row["status"])
    if status in ("extracted", "partial") and card_cnt == 0:
        return None
    return {
        "status": status,
        "reason": str(row["reason"]),
        "error_detail": str(row["error_detail"]),
    }


_ExcludedRefs = collections.abc.Set[tuple[str, str]]


def _dedupe_search_rows(
    rows: list[dict[str, Any]],
    limit: int,
    exclude_refs: _ExcludedRefs | None = None,
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    seen_claims: set[tuple[str, str]] = set()
    for item in rows:
        if (
            exclude_refs
            and (str(item.get("sha256") or ""), str(item.get("locator") or "")) in exclude_refs
        ):
            continue
        sig = (str(item["title"]).strip().lower(), str(item["body"]).strip().lower())
        if sig in seen_claims:
            continue
        seen_claims.add(sig)
        if not item.get("quote"):
            item["quote"] = item.get("body", "")
        results.append(item)
        if len(results) >= limit:
            break
    return results


def _aggregate_issue_flags(issue_json_values: list[str]) -> tuple[int, int, int, int]:
    review = 0
    contra = 0
    num_mismatch = 0
    unit_mismatch = 0
    for raw in issue_json_values:
        issues = json.loads(raw)
        if not issues:
            continue
        review += 1
        codes = {parse_issue_label(item)[0] for item in issues}
        if "contradiction_marker" in codes:
            contra += 1
        if "number_mismatch" in codes:
            num_mismatch += 1
        if "unit_mismatch" in codes:
            unit_mismatch += 1
    return review, contra, num_mismatch, unit_mismatch


def _build_topic_coverage(
    blob_topics: dict[str, int],
    card_topics: dict[str, int],
    review_map: dict[str, int],
) -> tuple[TopicCoverage, ...]:
    all_topics = sorted(set(blob_topics) | set(card_topics))
    return tuple(
        TopicCoverage(
            topic=t,
            blobs=blob_topics.get(t, 0),
            cards=card_topics.get(t, 0),
            needs_review=review_map.get(t, 0),
        )
        for t in all_topics
    )


def _build_coverage_report(
    *,
    raw: dict[str, Any],
    issue_counts: tuple[int, int, int, int],
    topics: tuple[TopicCoverage, ...],
    db_size_bytes: int,
) -> HistoryCoverageReport:
    status_counts: dict[str, int] = raw["status_counts"]
    excl_counts: dict[str, int] = raw["excl_counts"]
    extracted = status_counts.get("extracted", 0)
    no_content = status_counts.get("no_research_content", 0)
    parse_errors = status_counts.get("error", 0)
    partial = status_counts.get("partial", 0)
    skipped = status_counts.get("skipped_pilot", 0)
    covered = extracted + no_content
    total_loc = int(raw["total_loc"])
    cur_loc = int(raw["cur_loc"])
    unique_blobs = int(raw["unique_blobs"])
    remaining = max(0, unique_blobs - covered - parse_errors - skipped - partial)
    review_cnt, contra_cnt, mismatch_cnt, unit_mismatch_cnt = issue_counts
    return HistoryCoverageReport(
        schema_version=SCHEMA_VERSION,
        rules_version=RULES_VERSION,
        applied_rules_versions=raw["applied_versions"],
        total_locations=total_loc,
        current_locations=cur_loc,
        historical_locations=max(0, total_loc - cur_loc),
        unique_blobs=unique_blobs,
        covered_blobs=covered,
        extracted_blobs=extracted,
        duplicate_locations=max(0, total_loc - unique_blobs),
        no_research_content=no_content,
        parse_errors=parse_errors,
        partial_blobs=partial,
        skipped_pilot=skipped,
        excluded_count=sum(excl_counts.values()),
        exclusions_by_reason=excl_counts,
        total_cards=int(raw["total_cards"]),
        cards_by_kind=raw["kind_counts"],
        cards_by_verdict=raw["verdict_counts"],
        quote_verified_cards=int(raw["quote_ok"]),
        review_queue_count=review_cnt,
        contradiction_count=contra_cnt,
        number_mismatch_count=mismatch_cnt,
        unit_mismatch_count=unit_mismatch_cnt,
        topics=topics,
        db_size_bytes=db_size_bytes,
        remaining_blobs=remaining,
        errors_sample=tuple(raw["errors_sample"]),
    )


class HistoryRepository:
    """Единственная точка доступа к SQLite для истории исследований gf#944."""

    def __init__(self, state_dir: Path, *, read_only: bool = False) -> None:
        self.state_dir = Path(state_dir)
        self.db_path = self.state_dir / HISTORY_DB_NAME
        self.read_only = read_only
        if read_only:
            uri = f"file:{self.db_path.resolve().as_posix()}?mode=ro"
            self._conn = sqlite3.connect(uri, uri=True, timeout=30.0)
            self._conn.row_factory = sqlite3.Row
            return
        self.state_dir.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> HistoryRepository:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _init_schema(self) -> None:
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
            (SCHEMA_VERSION,),
        )
        self._conn.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES ('rules_version', ?)",
            (RULES_VERSION,),
        )
        self._conn.commit()

    def db_size_bytes(self) -> int:
        total = 0
        for suffix in ("", "-wal", "-shm"):
            candidate = self.state_dir / f"{HISTORY_DB_NAME}{suffix}"
            if candidate.exists():
                total += candidate.stat().st_size
        return total

    def upsert_blob(self, record: HistoryBlobRecord, raw_bytes: bytes) -> None:
        compressed = zlib.compress(raw_bytes, level=6)
        self._conn.execute(
            "INSERT OR IGNORE INTO blobs "
            "(sha256, content_zlib, size_bytes, encoding, doc_type, title, topic, is_binary) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.sha256,
                compressed,
                record.size_bytes,
                record.encoding,
                record.doc_type,
                record.title,
                record.topic,
                1 if record.is_binary else 0,
            ),
        )

    def replace_locations_and_exclusions(
        self,
        occurrences: list[HistoryOccurrence],
        exclusions: list[HistoryExclusion],
    ) -> None:
        self._conn.execute("DELETE FROM locations")
        self._conn.execute("DELETE FROM exclusions")
        self._conn.execute("DELETE FROM links")
        self._conn.executemany(
            "INSERT OR IGNORE INTO locations "
            "(sha256, path, source_kind, origin, commit_sha, parent_commit_sha, git_blob_sha, "
            "old_git_blob_sha, commit_ts, git_status, is_current, version_num, predecessor_sha256) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    o.sha256,
                    o.path,
                    o.source_kind,
                    o.origin,
                    o.commit_sha,
                    o.parent_commit_sha,
                    o.git_blob_sha,
                    o.old_git_blob_sha,
                    o.commit_ts,
                    o.git_status,
                    1 if o.is_current else 0,
                    o.version_num,
                    o.predecessor_sha256,
                )
                for o in occurrences
            ],
        )
        self._conn.executemany(
            "INSERT OR IGNORE INTO exclusions (path, origin, reason, detail) VALUES (?, ?, ?, ?)",
            [(e.path, e.origin, e.reason, e.detail) for e in exclusions],
        )
        self._conn.commit()

    def _read_cache_row(self, rules_version: str, sha256: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT status, reason, error_detail FROM fragment_cache WHERE cache_key = ?",
            (cache_key_for(rules_version, sha256),),
        ).fetchone()
        return dict(row) if row is not None else None

    def _read_card_count_for_sha(self, sha256: str) -> int:
        return int(
            self._conn.execute("SELECT COUNT(*) FROM cards WHERE sha256 = ?", (sha256,)).fetchone()[
                0
            ]
        )

    def has_cached_extraction(self, rules_version: str, sha256: str) -> dict[str, str] | None:
        row = self._read_cache_row(rules_version, sha256)
        if row is None:
            return None
        card_cnt = self._read_card_count_for_sha(sha256)
        return _resolve_cache_entry(row, card_cnt)

    def touch_cached_blob(
        self,
        *,
        rules_version: str,
        sha256: str,
        cached: dict[str, str],
        is_current: bool,
        updated_at: str,
    ) -> None:
        cur_flag = 1 if is_current else 0
        with self._conn:
            card_rows = self._conn.execute(
                "SELECT card_id, locator FROM cards WHERE sha256 = ?", (sha256,)
            ).fetchall()
            self._conn.execute(
                "UPDATE cards SET is_current = ? WHERE sha256 = ?", (cur_flag, sha256)
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO parse_outcomes "
                "(sha256, rules_version, status, card_count, reason, error_detail, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    sha256,
                    rules_version,
                    cached["status"],
                    len(card_rows),
                    cached["reason"],
                    cached["error_detail"],
                    updated_at,
                ),
            )
            if card_rows:
                self._conn.executemany(
                    "INSERT OR IGNORE INTO links (src_id, dst_id, link_kind, note) "
                    "VALUES (?, ?, 'derived_from', ?)",
                    [(f"history:{r[0]}", f"history:{sha256}", str(r[1])) for r in card_rows],
                )

    def save_extraction_atomic(
        self,
        *,
        rules_version: str,
        result: BlobExtractionResult,
        is_current: bool,
        updated_at: str,
        links: list[HistoryLink] | None = None,
    ) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO fragment_cache "
                "(cache_key, rules_version, sha256, status, reason, error_detail, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    cache_key_for(rules_version, result.sha256),
                    rules_version,
                    result.sha256,
                    result.status,
                    result.reason,
                    result.error_detail,
                    updated_at,
                ),
            )
            self._conn.execute(
                "INSERT OR REPLACE INTO parse_outcomes "
                "(sha256, rules_version, status, card_count, reason, error_detail, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    result.sha256,
                    rules_version,
                    result.status,
                    len(result.cards),
                    result.reason,
                    result.error_detail,
                    updated_at,
                ),
            )
            self._replace_cards_for_blob(result.sha256, result.cards, is_current)
            if links:
                self._conn.executemany(
                    "INSERT OR IGNORE INTO links (src_id, dst_id, link_kind, note) "
                    "VALUES (?, ?, ?, ?)",
                    [(lnk.src_id, lnk.dst_id, lnk.link_kind, lnk.note) for lnk in links],
                )

    def mark_skipped_pilot(self, sha256: str, rules_version: str, updated_at: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT OR REPLACE INTO parse_outcomes "
                "(sha256, rules_version, status, card_count, reason, error_detail, updated_at) "
                "VALUES (?, ?, 'skipped_pilot', 0, 'not_in_pilot', '', ?)",
                (sha256, rules_version, updated_at),
            )

    def _replace_cards_for_blob(
        self, sha256: str, cards: tuple[HistoryCard, ...], is_current: bool
    ) -> None:
        old_rows = self._conn.execute(
            "SELECT rowid, title, body, conditions, outcome, limitations "
            "FROM cards WHERE sha256 = ?",
            (sha256,),
        ).fetchall()
        if old_rows:
            self._conn.executemany(
                "INSERT INTO cards_fts "
                "(cards_fts, rowid, title, body, conditions, outcome, limitations) "
                "VALUES ('delete', ?, ?, ?, ?, ?, ?)",
                [(r[0], r[1], r[2], r[3], r[4], r[5]) for r in old_rows],
            )
        self._conn.execute("DELETE FROM cards WHERE sha256 = ?", (sha256,))
        cur_flag = 1 if is_current else 0
        for card in cards:
            stored_quote = "" if card.quote == card.body else card.quote
            cur = self._conn.execute(
                "INSERT OR REPLACE INTO cards "
                "(card_id, sha256, kind, verdict, evidence_class, evidence_scope, topic, title, "
                "body, locator, quote, quote_verified, numbers_json, units_json, issues_json, "
                "conditions, outcome, limitations, applicability, revision_trigger, extra_json, "
                "is_current) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    card.card_id,
                    card.sha256,
                    card.kind.value,
                    card.verdict.value,
                    card.evidence_class.value,
                    card.evidence_scope.value,
                    card.topic,
                    card.title,
                    card.body,
                    card.locator,
                    stored_quote,
                    1 if card.quote_verified else 0,
                    json.dumps(list(card.numbers), ensure_ascii=False),
                    json.dumps(list(card.units), ensure_ascii=False),
                    json.dumps(list(card.issues), ensure_ascii=False),
                    card.conditions,
                    card.outcome,
                    card.limitations,
                    card.applicability,
                    card.revision_trigger,
                    json.dumps(card.extra, ensure_ascii=False, sort_keys=True),
                    cur_flag,
                ),
            )
            self._conn.execute(
                "INSERT INTO cards_fts (rowid, title, body, conditions, outcome, limitations) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    cur.lastrowid,
                    card.title,
                    card.body,
                    card.conditions,
                    card.outcome,
                    card.limitations,
                ),
            )

    def add_version_links(self, links: list[HistoryLink]) -> None:
        if not links:
            return
        with self._conn:
            self._conn.executemany(
                "INSERT OR IGNORE INTO links (src_id, dst_id, link_kind, note) VALUES (?, ?, ?, ?)",
                [(lnk.src_id, lnk.dst_id, lnk.link_kind, lnk.note) for lnk in links],
            )

    def _read_search_rows(self, fts_query: str, fetch_limit: int) -> list[dict[str, Any]]:
        lp = _LATEST_LOC_EXPR.format(col="path", alias="c")
        sql = (
            f"SELECT c.card_id, c.sha256, c.topic, c.title, c.body, c.locator, c.quote, "  # noqa: S608
            f"c.evidence_class, c.conditions, c.outcome, c.limitations, c.issues_json, "
            f"c.is_current, bm25(cards_fts) AS rank, {lp} AS path "
            f"FROM cards_fts JOIN cards c ON c.rowid = cards_fts.rowid "
            f"WHERE cards_fts MATCH ? AND {_ACTIVE_CARD_FILTER} "
            f"ORDER BY rank ASC, c.is_current DESC, c.sha256 ASC, c.locator ASC, c.card_id ASC "
            f"LIMIT ?"
        )
        return [dict(r) for r in self._conn.execute(sql, (fts_query, fetch_limit)).fetchall()]

    def search_cards(
        self,
        fts_query: str,
        limit: int = 5,
        *,
        exclude_refs: _ExcludedRefs | None = None,
    ) -> list[dict[str, Any]]:
        fetch_lim = max(30, limit * 6) + len(exclude_refs or ())
        rows = self._read_search_rows(fts_query, fetch_lim)
        return _dedupe_search_rows(rows, limit, exclude_refs=exclude_refs)

    def get_source_by_identifier(self, identifier: str) -> dict[str, Any] | None:
        raw_id = identifier.removeprefix("history:")
        lp_c = _LATEST_LOC_EXPR.format(col="path", alias="c")
        lv_c = _LATEST_LOC_EXPR.format(col="version_num", alias="c")
        sql_c = (
            f"SELECT c.card_id, c.sha256, c.title, c.topic, c.body, c.locator, c.quote, "  # noqa: S608
            f"c.verdict, {lp_c} AS path, {lv_c} AS version_num "
            f"FROM cards c WHERE c.card_id = ? AND {_ACTIVE_CARD_FILTER}"
        )
        row = self._conn.execute(sql_c, (raw_id,)).fetchone()
        if row is not None:
            item = dict(row)
            if not item.get("quote"):
                item["quote"] = item.get("body", "")
            return item
        lp_b = _LATEST_LOC_EXPR.format(col="path", alias="b")
        lv_b = _LATEST_LOC_EXPR.format(col="version_num", alias="b")
        sql_b = (
            f"SELECT b.sha256, b.title, b.topic, b.content_zlib, b.is_binary, "  # noqa: S608
            f"{lp_b} AS path, {lv_b} AS version_num "
            "FROM blobs b WHERE b.sha256 = ? "
            "AND EXISTS (SELECT 1 FROM locations l WHERE l.sha256 = b.sha256)"
        )
        blob_row = self._conn.execute(sql_b, (raw_id,)).fetchone()
        if blob_row is None:
            return None
        data = zlib.decompress(bytes(blob_row["content_zlib"]))
        body = "" if blob_row["is_binary"] else data.decode("utf-8", errors="replace")
        return {
            "card_id": raw_id,
            "sha256": str(blob_row["sha256"]),
            "title": str(blob_row["title"]),
            "topic": str(blob_row["topic"]),
            "body": body,
            "path": str(blob_row["path"] or ""),
            "version_num": int(blob_row["version_num"] or 1),
        }

    def _read_scalar(self, sql: str) -> int:
        return int(self._conn.execute(sql).fetchone()[0])

    def _read_errors_sample(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT sha256, error_detail FROM parse_outcomes "
            "WHERE status IN ('error','partial') "
            "AND sha256 IN (SELECT DISTINCT sha256 FROM locations) "
            "ORDER BY sha256 LIMIT 10"
        ).fetchall()
        return [f"{r[0][:12]}:{r[1]}" for r in rows]

    def _read_issue_json_values(self, active_sql: str) -> list[str]:
        rows = self._conn.execute(
            f"SELECT issues_json FROM cards WHERE issues_json != '[]' AND {active_sql}"  # noqa: S608
        ).fetchall()
        return [str(row[0]) for row in rows]

    def _read_topic_review_counts(self, active_sql: str) -> dict[str, int]:
        rows = self._conn.execute(
            f"SELECT topic, COUNT(*) FROM cards WHERE issues_json != '[]' AND {active_sql} "  # noqa: S608
            "GROUP BY topic"
        ).fetchall()
        return {str(r[0]): int(r[1]) for r in rows}

    def _read_report_metrics(self, active: str) -> dict[str, Any]:
        return {
            "total_loc": self._read_scalar("SELECT COUNT(*) FROM locations"),
            "cur_loc": self._read_scalar("SELECT COUNT(*) FROM locations WHERE is_current = 1"),
            "unique_blobs": self._read_scalar(f"SELECT COUNT(*) FROM blobs WHERE {active}"),  # noqa: S608
            "status_counts": self._group_counts(
                f"SELECT status, COUNT(*) FROM parse_outcomes WHERE {active} GROUP BY status"  # noqa: S608
            ),
            "applied_versions": self._group_counts(
                f"SELECT rules_version, COUNT(*) FROM parse_outcomes WHERE {active} "  # noqa: S608
                "GROUP BY rules_version"
            ),
            "excl_counts": self._group_counts(
                "SELECT reason, COUNT(*) FROM exclusions GROUP BY reason"
            ),
            "kind_counts": self._group_counts(
                f"SELECT kind, COUNT(*) FROM cards WHERE {active} GROUP BY kind"  # noqa: S608
            ),
            "verdict_counts": self._group_counts(
                f"SELECT verdict, COUNT(*) FROM cards WHERE {active} GROUP BY verdict"  # noqa: S608
            ),
            "total_cards": self._read_scalar(f"SELECT COUNT(*) FROM cards WHERE {active}"),  # noqa: S608
            "quote_ok": self._read_scalar(
                f"SELECT COUNT(*) FROM cards WHERE quote_verified = 1 AND {active}"  # noqa: S608
            ),
            "errors_sample": self._read_errors_sample(),
        }

    def build_report(self) -> HistoryCoverageReport:
        active = "sha256 IN (SELECT DISTINCT sha256 FROM locations)"
        raw = self._read_report_metrics(active)
        issue_counts = self._count_issue_flags(active)
        topics = self._topic_coverage(active)
        return _build_coverage_report(
            raw=raw,
            issue_counts=issue_counts,
            topics=topics,
            db_size_bytes=self.db_size_bytes(),
        )

    def _group_counts(self, sql: str) -> dict[str, int]:
        rows = self._conn.execute(sql).fetchall()
        return {str(r[0]): int(r[1]) for r in sorted(rows, key=lambda x: str(x[0]))}

    def _count_issue_flags(self, active_sql: str) -> tuple[int, int, int, int]:
        return _aggregate_issue_flags(self._read_issue_json_values(active_sql))

    def _topic_coverage(self, active_sql: str) -> tuple[TopicCoverage, ...]:
        blob_topics = self._group_counts(
            f"SELECT topic, COUNT(*) FROM blobs WHERE {active_sql} GROUP BY topic"  # noqa: S608
        )
        card_topics = self._group_counts(
            f"SELECT topic, COUNT(*) FROM cards WHERE {active_sql} GROUP BY topic"  # noqa: S608
        )
        review_map = self._read_topic_review_counts(active_sql)
        return _build_topic_coverage(blob_topics, card_topics, review_map)

    def export_manifest(self, limit: int | None = None) -> dict[str, Any]:
        loc_sql = """
            SELECT l.path, l.origin, l.source_kind, l.sha256, l.version_num,
                   l.predecessor_sha256, l.commit_sha, l.git_blob_sha, l.is_current,
                   COALESCE(po.status, 'pending') AS outcome_status
            FROM locations l
            LEFT JOIN parse_outcomes po ON po.sha256 = l.sha256
            ORDER BY l.path ASC, l.version_num ASC, l.origin ASC
        """
        excl_sql = """
            SELECT path, origin, reason, detail
            FROM exclusions
            ORDER BY reason ASC, path ASC, origin ASC
        """
        loc_rows = [dict(r) for r in self._conn.execute(loc_sql).fetchall()]
        excl_rows = [dict(r) for r in self._conn.execute(excl_sql).fetchall()]
        total_loc = len(loc_rows)
        total_excl = len(excl_rows)
        if limit is not None:
            loc_rows = loc_rows[:limit]
            excl_rows = excl_rows[:limit]
        return {
            "total_locations": total_loc,
            "total_exclusions": total_excl,
            "locations": loc_rows,
            "exclusions": excl_rows,
        }

    def export_review_queue(self, limit: int | None = None) -> dict[str, Any]:
        lp = _LATEST_LOC_EXPR.format(col="path", alias="c")
        base_sql = (
            f"SELECT c.card_id, c.sha256, c.locator, c.issues_json, c.quote, c.body, "  # noqa: S608
            f"c.title, c.verdict, {lp} AS path "
            f"FROM cards c WHERE c.issues_json != '[]' AND {_ACTIVE_CARD_FILTER} "
            f"ORDER BY path ASC, c.locator ASC, c.card_id ASC"
        )
        rows = self._conn.execute(base_sql).fetchall()
        total = len(rows)
        selected = rows[:limit] if limit is not None else rows
        items: list[dict[str, Any]] = []
        for row in selected:
            raw_quote = str(row["quote"] or row["body"] or "")
            items.append(
                {
                    "card_id": str(row["card_id"]),
                    "path": str(row["path"] or ""),
                    "sha256": str(row["sha256"]),
                    "locator": str(row["locator"]),
                    "issues": json.loads(str(row["issues_json"])),
                    "quote": raw_quote,
                    "title": str(row["title"]),
                    "verdict": str(row["verdict"]),
                }
            )
        return {"total_review_items": total, "items": items}
