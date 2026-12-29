"""Репозиторий консолидированной проекции (весь SQL консолидации — только здесь, C18)."""

from __future__ import annotations

import json
import os
import sqlite3
import zlib
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from research_memory.consolidate_models import (
    CONSOLIDATE_RULES_VERSION,
    CONSOLIDATED_DB_NAME,
    CONSOLIDATED_SCHEMA_VERSION,
    HISTORY_DB_NAME,
    ConsolidatedCandidate,
    ConsolidationReport,
    ExperimentGroup,
    RawHistoryCardRow,
)
from research_memory.consolidate_rules import (
    ACTIVE_PARSE_STATUS,
    HIDDEN_PARSE_STATUSES,
    PRIORITY_CLASS,
    SUBSTANTIVE_CLASSES,
    digest_history_snapshot,
    map_active_card_rows,
    select_best_paths_by_sha,
)

_SCHEMA_SQL = """
CREATE TABLE meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE candidates (
    cand_id TEXT PRIMARY KEY,
    group_key TEXT UNIQUE NOT NULL,
    path TEXT NOT NULL,
    topic TEXT NOT NULL,
    kind TEXT NOT NULL,
    verdict TEXT NOT NULL,
    evidence_class TEXT NOT NULL,
    material_class TEXT NOT NULL,
    title TEXT NOT NULL,
    summary TEXT NOT NULL,
    conditions TEXT NOT NULL,
    outcome TEXT NOT NULL,
    limitations TEXT NOT NULL,
    protocol_key TEXT NOT NULL,
    budget TEXT NOT NULL,
    is_current INTEGER NOT NULL,
    version_count INTEGER NOT NULL,
    has_issues INTEGER NOT NULL,
    issues_json TEXT NOT NULL,
    primary_card_id TEXT NOT NULL,
    primary_sha256 TEXT NOT NULL,
    primary_locator TEXT NOT NULL,
    card_ids_zlib BLOB NOT NULL
);

CREATE INDEX idx_cand_path ON candidates(path);
CREATE INDEX idx_cand_class ON candidates(material_class);
CREATE INDEX idx_cand_proto ON candidates(protocol_key);

CREATE TABLE experiment_groups (
    group_id TEXT PRIMARY KEY,
    path TEXT NOT NULL,
    protocol_key TEXT NOT NULL,
    title TEXT NOT NULL,
    budgets_json TEXT NOT NULL,
    cand_ids_json TEXT NOT NULL,
    is_current INTEGER NOT NULL
);

CREATE TABLE report_cache (
    key TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL
);

CREATE VIRTUAL TABLE candidates_fts USING fts5(
    title,
    summary,
    conditions,
    outcome,
    limitations,
    path,
    content='candidates',
    content_rowid='rowid',
    tokenize = 'unicode61'
);
"""


def _open_readonly(db_path: Path) -> sqlite3.Connection:
    uri = f"file:{db_path.resolve().as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=30.0)
    conn.row_factory = sqlite3.Row
    return conn


def build_hidden_count_sql() -> tuple[str, tuple[str, ...]]:
    ph = ",".join("?" for _ in HIDDEN_PARSE_STATUSES)
    sql = (
        f"SELECT COUNT(*) FROM parse_outcomes "  # noqa: S608
        f"WHERE status IN ({ph}) "
        "AND sha256 IN (SELECT DISTINCT sha256 FROM locations)"
    )
    return sql, HIDDEN_PARSE_STATUSES


def build_active_cards_sql() -> tuple[str, tuple[str, ...]]:
    sql = (
        "SELECT c.card_id, c.sha256, c.kind, c.verdict, c.evidence_class, c.topic, "
        "c.title, c.body, c.locator, c.conditions, c.outcome, c.limitations, "
        "c.issues_json, c.extra_json, c.is_current "
        "FROM cards c JOIN parse_outcomes po ON po.sha256 = c.sha256 "
        "WHERE po.status = ? "
        "ORDER BY c.sha256 ASC, c.locator ASC, c.card_id ASC"
    )
    return sql, (ACTIVE_PARSE_STATUS,)


def build_export_candidates_sql() -> tuple[str, tuple[str, ...]]:
    sql = (
        "SELECT cand_id, path, material_class, primary_sha256, primary_locator "
        "FROM candidates WHERE is_current = 1 AND material_class IN (?, ?) "
        "AND primary_locator LIKE 'line:%' "
        "ORDER BY CASE material_class WHEN ? THEN 0 ELSE 1 END ASC, "
        "path ASC, primary_locator ASC, cand_id ASC"
    )
    return sql, (*SUBSTANTIVE_CLASSES, PRIORITY_CLASS)


def build_search_candidates_sql(fts_query: str, limit: int) -> tuple[str, tuple[Any, ...]]:
    sql = (
        "SELECT c.cand_id, c.path, c.topic, c.kind, c.verdict, c.evidence_class, "
        "c.material_class, c.title, c.summary, c.conditions, c.outcome, "
        "c.limitations, c.protocol_key, c.budget, c.is_current, c.version_count, "
        "c.primary_card_id, c.primary_sha256, c.primary_locator, "
        "bm25(candidates_fts) AS rank "
        "FROM candidates_fts JOIN candidates c ON c.rowid = candidates_fts.rowid "
        "WHERE candidates_fts MATCH ? AND c.material_class IN (?, ?) "
        "ORDER BY CASE c.material_class WHEN ? THEN 0 ELSE 1 END ASC, "
        "rank ASC, c.is_current DESC, c.path ASC, c.cand_id ASC LIMIT ?"
    )
    return sql, (fts_query, *SUBSTANTIVE_CLASSES, PRIORITY_CLASS, limit)


class _ReadOnlySQLite:
    def __init__(self, state_dir: Path, db_name: str) -> None:
        self.db_path = Path(state_dir) / db_name
        self._conn = _open_readonly(self.db_path)

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Any:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _exec_iter(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
        return self._conn.execute(sql, params)

    def _exec_rows(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def _exec_scalar(self, sql: str, params: tuple[Any, ...] = ()) -> Any:
        row = self._conn.execute(sql, params).fetchone()
        return row[0] if row is not None else None


class HistoryReadAdapter(_ReadOnlySQLite):
    """Строго read-only адаптер потокового чтения активных разобранных карточек history.sqlite3."""

    def __init__(self, state_dir: Path) -> None:
        super().__init__(state_dir, HISTORY_DB_NAME)

    def begin_read_snapshot(self) -> None:
        """Открывает единую read-транзакцию для согласованного fingerprint и чтения данных."""
        if not self._conn.in_transaction:
            self._conn.execute("BEGIN")

    def read_meta_rules_version(self) -> str:
        val = self._exec_scalar("SELECT value FROM meta WHERE key = 'rules_version'")
        return str(val) if val is not None else ""

    def read_history_fingerprint(self) -> str:
        rules_ver = self.read_meta_rules_version()
        loc_cur = self._exec_iter(
            "SELECT sha256, path, is_current FROM locations "
            "ORDER BY path ASC, sha256 ASC, is_current DESC"
        )
        out_cur = self._exec_iter(
            "SELECT sha256, status, rules_version FROM parse_outcomes ORDER BY sha256 ASC"
        )
        return digest_history_snapshot(rules_ver, loc_cur, out_cur)

    def read_blob_texts(self, sha256s: set[str]) -> dict[str, str]:
        if not sha256s:
            return {}
        texts: dict[str, str] = {}
        sorted_shas = sorted(sha256s)
        for start in range(0, len(sorted_shas), 200):
            chunk = sorted_shas[start : start + 200]
            placeholders = ",".join("?" for _ in chunk)
            rows = self._conn.execute(
                f"SELECT sha256, content_zlib, is_binary FROM blobs "  # noqa: S608
                f"WHERE sha256 IN ({placeholders})",
                chunk,
            ).fetchall()
            for r in rows:
                if not r["is_binary"]:
                    raw = zlib.decompress(bytes(r["content_zlib"]))
                    texts[str(r["sha256"])] = raw.decode("utf-8", errors="replace")
        return texts

    def read_hidden_count(self) -> int:
        sql, params = build_hidden_count_sql()
        val = self._exec_scalar(sql, params)
        return int(val) if val is not None else 0

    def read_exclusion_counts(self) -> dict[str, int]:
        rows = self._exec_iter(
            "SELECT reason, COUNT(*) FROM exclusions GROUP BY reason ORDER BY reason ASC"
        ).fetchall()
        return {str(r[0]): int(r[1]) for r in rows}

    def _read_best_paths_by_sha(self) -> dict[str, str]:
        loc_cur = self._exec_iter("SELECT sha256, path, is_current, commit_ts FROM locations")
        return select_best_paths_by_sha(loc_cur)

    def iter_active_extracted_batches(
        self, batch_size: int = 2000
    ) -> Iterator[list[RawHistoryCardRow]]:
        path_map = self._read_best_paths_by_sha()
        sql, params = build_active_cards_sql()
        cur = self._exec_iter(sql, params)
        while True:
            raw_rows = cur.fetchmany(batch_size)
            if not raw_rows:
                break
            batch = map_active_card_rows(raw_rows, path_map)
            if batch:
                yield batch


def write_projection_atomic(
    *,
    state_dir: Path,
    source_history_rules_version: str,
    source_history_fingerprint: str,
    candidates: list[ConsolidatedCandidate],
    exp_groups: list[ExperimentGroup],
    report: ConsolidationReport,
    created_at: str,
) -> int:
    """Атомарно записывает компактную проекцию во временный файл и заменяет consolidated.sqlite3."""
    target_dir = Path(state_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    final_path = target_dir / CONSOLIDATED_DB_NAME
    tmp_path = target_dir / f"{CONSOLIDATED_DB_NAME}.tmp.{os.getpid()}"
    if tmp_path.exists():
        tmp_path.unlink()
    try:
        conn = sqlite3.connect(tmp_path, timeout=30.0)
        try:
            conn.executescript(_SCHEMA_SQL)
            conn.executemany(
                "INSERT INTO meta (key, value) VALUES (?, ?)",
                [
                    ("schema_version", CONSOLIDATED_SCHEMA_VERSION),
                    ("rules_version", CONSOLIDATE_RULES_VERSION),
                    ("source_history_rules_version", source_history_rules_version),
                    ("source_history_fingerprint", source_history_fingerprint),
                    ("created_at", created_at),
                ],
            )
            _insert_candidates_and_fts(conn, candidates)
            conn.executemany(
                "INSERT INTO experiment_groups "
                "(group_id, path, protocol_key, title, budgets_json, cand_ids_json, is_current) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        g.group_id,
                        g.path,
                        g.protocol_key,
                        g.title,
                        json.dumps(list(g.budgets), ensure_ascii=False),
                        json.dumps(list(g.cand_ids), ensure_ascii=False),
                        1 if g.is_current else 0,
                    )
                    for g in exp_groups
                ],
            )
            conn.commit()
        finally:
            conn.close()
        db_bytes = tmp_path.stat().st_size
        final_report = report.model_copy(update={"db_size_bytes": db_bytes})
        conn = sqlite3.connect(tmp_path, timeout=30.0)
        try:
            conn.execute(
                "INSERT INTO report_cache (key, payload_json) VALUES ('latest', ?)",
                (final_report.model_dump_json(),),
            )
            conn.commit()
        finally:
            conn.close()
        final_bytes = tmp_path.stat().st_size
        os.replace(tmp_path, final_path)
        return final_bytes
    except BaseException:
        if tmp_path.exists():
            tmp_path.unlink()
        raise


def _insert_candidates_and_fts(
    conn: sqlite3.Connection, candidates: list[ConsolidatedCandidate]
) -> None:
    for cand in candidates:
        ids_blob = zlib.compress(
            json.dumps(list(cand.card_ids), ensure_ascii=False).encode("utf-8"), level=6
        )
        cur = conn.execute(
            "INSERT INTO candidates "
            "(cand_id, group_key, path, topic, kind, verdict, evidence_class, material_class, "
            "title, summary, conditions, outcome, limitations, protocol_key, budget, is_current, "
            "version_count, has_issues, issues_json, primary_card_id, primary_sha256, "
            "primary_locator, card_ids_zlib) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                cand.cand_id,
                cand.group_key,
                cand.path,
                cand.topic,
                cand.kind,
                cand.verdict,
                cand.evidence_class,
                cand.material_class,
                cand.title,
                cand.summary,
                cand.conditions,
                cand.outcome,
                cand.limitations,
                cand.protocol_key,
                cand.budget,
                1 if cand.is_current else 0,
                cand.version_count,
                1 if cand.has_issues else 0,
                cand.issues_json,
                cand.primary_card_id,
                cand.primary_sha256,
                cand.primary_locator,
                ids_blob,
            ),
        )
        conn.execute(
            "INSERT INTO candidates_fts "
            "(rowid, title, summary, conditions, outcome, limitations, path) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                cur.lastrowid,
                cand.title,
                cand.summary,
                cand.conditions,
                cand.outcome,
                cand.limitations,
                cand.path,
            ),
        )


class ConsolidatedReadAdapter(_ReadOnlySQLite):
    """Строго read-only доступ к consolidated.sqlite3."""

    def __init__(self, state_dir: Path) -> None:
        super().__init__(state_dir, CONSOLIDATED_DB_NAME)

    def read_meta(self, key: str) -> str:
        row = self._conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row is not None else ""

    def read_report_json(self) -> str | None:
        row = self._conn.execute(
            "SELECT payload_json FROM report_cache WHERE key = 'latest'"
        ).fetchone()
        return str(row[0]) if row is not None else None

    def read_export_candidates(self) -> list[dict[str, Any]]:
        sql, params = build_export_candidates_sql()
        return self._exec_rows(sql, params)

    def read_search_rows(self, fts_query: str, limit: int) -> list[dict[str, Any]]:
        sql, params = build_search_candidates_sql(fts_query, limit)
        return self._exec_rows(sql, params)
