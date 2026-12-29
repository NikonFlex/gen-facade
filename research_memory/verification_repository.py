"""SQL-адаптер отдельного хранилища проверки verification.sqlite3 (C18)."""

from __future__ import annotations

import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from research_memory.generated.enums import Verdict
from research_memory.verification_models import DecisionRecord, VerificationRejection

VERIFICATION_DB_NAME = "verification.sqlite3"
HISTORY_DB_NAME = "history.sqlite3"

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS candidates (
    item_id TEXT PRIMARY KEY,
    source_sha256 TEXT NOT NULL,
    locator TEXT NOT NULL,
    text TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    rules_version TEXT NOT NULL,
    model TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS verifications (
    cache_key TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    locator TEXT NOT NULL,
    text TEXT NOT NULL,
    label TEXT NOT NULL,
    quote TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status = 'candidate'),
    rules_version TEXT NOT NULL,
    model TEXT NOT NULL,
    verified_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ingest_errors (
    error_id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_id TEXT NOT NULL,
    cache_key TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    locator TEXT NOT NULL,
    verdict TEXT NOT NULL,
    author TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _open_history_ro(history_db_path: Path) -> sqlite3.Connection:
    if not history_db_path.is_file():
        raise FileNotFoundError(f"history database not found: {history_db_path}")
    uri = f"file:{history_db_path.resolve()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    return conn


class VerificationReadError(RuntimeError):
    """Ошибка read-only чтения verification.sqlite3 без утечки sqlite3 наружу."""


def fetch_decision_rows_ro(state_dir: Path) -> list[tuple[int, str, str, str]]:
    """Тонкое read-only чтение (decision_id, source_sha256, locator, verdict) без создания БД."""
    db_path = Path(state_dir) / VERIFICATION_DB_NAME
    if not db_path.is_file():
        return []
    try:
        conn = _open_history_ro(db_path)
    except (sqlite3.Error, OSError) as exc:
        raise VerificationReadError(str(exc)) from exc
    try:
        cur = conn.execute(
            "SELECT decision_id, source_sha256, locator, verdict "
            "FROM decisions ORDER BY decision_id ASC"
        )
        return [(int(r[0]), str(r[1]), str(r[2]), str(r[3])) for r in cur.fetchall()]
    except sqlite3.Error as exc:
        raise VerificationReadError(str(exc)) from exc
    finally:
        conn.close()


def fetch_history_blob_raw(history_db_path: Path, sha256: str) -> tuple[bytes, str] | None:
    """Тонкое read-only чтение сырых данных blob из history.sqlite3 без проверок и расчётов."""
    conn = _open_history_ro(history_db_path)
    try:
        row = conn.execute(
            "SELECT content_zlib, encoding FROM blobs WHERE sha256 = ?", (sha256,)
        ).fetchone()
        if row is None:
            return None
        return bytes(row["content_zlib"]), str(row["encoding"] or "utf-8")
    finally:
        conn.close()


def fetch_history_location_status(history_db_path: Path, sha256: str) -> bool | None:
    """Возвращает True/False по таблице locations, либо None, если таблица отсутствует."""
    conn = _open_history_ro(history_db_path)
    try:
        has_locations = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'locations'"
        ).fetchone()
        if has_locations is None:
            return None
        active = conn.execute(
            "SELECT 1 FROM locations WHERE sha256 = ? LIMIT 1", (sha256,)
        ).fetchone()
        return active is not None
    finally:
        conn.close()


class VerificationRepository:
    """Изолированное хранилище кандидатов, кэша проверок и неизменяемых решений."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = Path(state_dir)
        self.db_path = self.state_dir / VERIFICATION_DB_NAME

    def initialize(self) -> None:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(_SCHEMA_SQL)

    @contextmanager
    def _conn(self) -> Generator[sqlite3.Connection]:
        self.state_dir.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def has_cached(self, cache_key: str) -> bool:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT 1 FROM verifications WHERE cache_key = ?", (cache_key,)
            ).fetchone()
            return row is not None

    def bump_cache_hits(self, delta: int) -> None:
        if delta <= 0:
            return
        with self._conn() as conn:
            row = conn.execute("SELECT value FROM meta WHERE key = 'cache_hits'").fetchone()
            cur = int(row["value"]) if row is not None else 0
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES ('cache_hits', ?)",
                (str(cur + delta),),
            )

    def upsert_candidate(
        self,
        *,
        item_id: str,
        source_sha256: str,
        locator: str,
        text: str,
        cache_key: str,
        rules_version: str,
        model: str,
        created_at: str,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO candidates "
                "(item_id, source_sha256, locator, text, cache_key, rules_version, model,"
                " created_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    item_id, source_sha256, locator, text, cache_key,
                    rules_version, model, created_at,
                ),
            )

    def save_verification(
        self,
        *,
        cache_key: str,
        item_id: str,
        source_sha256: str,
        locator: str,
        text: str,
        label: str,
        quote: str,
        rules_version: str,
        model: str,
        verified_at: str,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO verifications "
                "(cache_key, item_id, source_sha256, locator, text, label, quote, status,"
                " rules_version, model, verified_at) VALUES (?,?,?,?,?,?,?,'candidate',?,?,?)",
                (
                    cache_key, item_id, source_sha256, locator, text, label, quote,
                    rules_version, model, verified_at,
                ),
            )

    def record_error(self, *, item_id: str, reason: str, detail: str, created_at: str) -> None:
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO ingest_errors (item_id, reason, detail, created_at) VALUES (?,?,?,?)",
                (item_id, reason, detail, created_at),
            )

    def _fetch_one(self, sql: str, params: tuple[Any, ...]) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row is not None else None

    def get_candidate(self, item_id: str) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM candidates WHERE item_id = ?", (item_id,))

    def get_verification_by_key(self, cache_key: str) -> dict[str, Any] | None:
        return self._fetch_one("SELECT * FROM verifications WHERE cache_key = ?", (cache_key,))

    def get_latest_verification(self, item_id: str) -> dict[str, Any] | None:
        return self._fetch_one(
            "SELECT * FROM verifications WHERE item_id = ?"
            " ORDER BY verified_at DESC, cache_key ASC LIMIT 1",
            (item_id,),
        )

    def append_decision(
        self,
        *,
        item_id: str,
        cache_key: str,
        source_sha256: str,
        locator: str,
        verdict: Verdict,
        author: str,
        reason: str,
        created_at: str,
    ) -> DecisionRecord:
        with self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO decisions "
                "(item_id, cache_key, source_sha256, locator, verdict, author, reason, created_at)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (
                    item_id, cache_key, source_sha256, locator,
                    verdict.value, author, reason, created_at,
                ),
            )
            did = int(cur.lastrowid or 0)
            return DecisionRecord(
                decision_id=did,
                item_id=item_id,
                cache_key=cache_key,
                source_sha256=source_sha256,
                locator=locator,
                verdict=verdict,
                author=author,
                reason=reason,
                created_at=created_at,
            )

    def export_decisions(self) -> list[dict[str, Any]]:
        """Экспорт решений с данными соответствующей версии (точное совпадение cache_key)."""
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT d.decision_id, d.item_id, d.cache_key, d.source_sha256, d.locator,"
                " v.quote, v.label, d.author, d.reason, d.verdict, d.created_at"
                " FROM decisions d"
                " JOIN verifications v ON v.cache_key = d.cache_key"
                " ORDER BY d.decision_id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def fetch_stats(self) -> dict[str, Any]:
        with self._conn() as conn:
            cand_n = int(conn.execute("SELECT COUNT(*) FROM candidates").fetchone()[0])
            ver_n = int(conn.execute("SELECT COUNT(*) FROM verifications").fetchone()[0])
            err_n = int(conn.execute("SELECT COUNT(*) FROM ingest_errors").fetchone()[0])
            dec_n = int(conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0])
            hit_row = conn.execute("SELECT value FROM meta WHERE key = 'cache_hits'").fetchone()
            cache_hits = int(hit_row["value"]) if hit_row is not None else 0
            by_verdict = {
                str(r["verdict"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT verdict, COUNT(*) AS cnt FROM decisions"
                    " GROUP BY verdict ORDER BY verdict"
                ).fetchall()
            }
            by_label = {
                str(r["label"]): int(r["cnt"])
                for r in conn.execute(
                    "SELECT label, COUNT(*) AS cnt FROM verifications GROUP BY label ORDER BY label"
                ).fetchall()
            }
            err_rows = conn.execute(
                "SELECT item_id, reason, detail FROM ingest_errors"
                " ORDER BY error_id DESC LIMIT 20"
            ).fetchall()
            recent_errors = tuple(
                VerificationRejection(
                    id=str(r["item_id"]), reason=str(r["reason"]), detail=str(r["detail"])
                )
                for r in err_rows
            )
            return {
                "candidates": cand_n,
                "verified_extractions": ver_n,
                "cache_hits": cache_hits,
                "ingest_errors": err_n,
                "decisions_total": dec_n,
                "by_verdict": by_verdict,
                "by_label": by_label,
                "recent_errors": recent_errors,
            }
