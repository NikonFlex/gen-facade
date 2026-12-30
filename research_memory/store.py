"""Транзакционное хранилище SQLite для research_memory (общее для деревьев)."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from research_memory.generated.enums import RefusalCode
from research_memory.generated.schema_sql import SCHEMA_SQL
from research_memory.state import MemoryRefusal

DB_FILENAME = "research_memory.sqlite3"
LEDGER_FILENAME = "research_runs.sqlite3"
BUSY_TIMEOUT_MS = 10_000


def default_state_dir() -> Path:
    env_dir = os.environ.get("RESEARCH_MEMORY_STATE_DIR", "").strip()
    if env_dir:
        return Path(env_dir)
    xdg = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "gen-facade" / "research-memory"


class MemoryStore:
    """Единая точка подключения и транзакций SQLite в режиме WAL."""

    def __init__(
        self,
        db_path: Path,
        *,
        db_error_code: RefusalCode = RefusalCode.INDEX_UNREADABLE,
    ) -> None:
        self.db_path = Path(db_path)
        self.db_error_code = db_error_code

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(
                str(self.db_path),
                timeout=BUSY_TIMEOUT_MS / 1000.0,
                isolation_level=None,
            )
            conn.row_factory = sqlite3.Row
            conn.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS};")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            return conn
        except sqlite3.DatabaseError as exc:
            raise MemoryRefusal(
                self.db_error_code,
                detail=f"{self.db_path}: {exc}",
            ) from exc

    @contextmanager
    def _managed_conn(self) -> Generator[sqlite3.Connection]:
        conn = self._connect()
        try:
            yield conn
        except sqlite3.DatabaseError as exc:
            raise MemoryRefusal(
                self.db_error_code,
                detail=f"{self.db_path}: {exc}",
            ) from exc
        finally:
            conn.close()

    def initialize(self) -> None:
        with self._managed_conn() as conn:
            conn.executescript(SCHEMA_SQL)
            self._migrate_legacy_records(conn)

    @staticmethod
    def _migrate_legacy_records(conn: sqlite3.Connection) -> None:
        cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(records)").fetchall()}
        if cols and "evidence_scope" not in cols:
            conn.execute(
                "ALTER TABLE records ADD COLUMN evidence_scope TEXT"
                " NOT NULL DEFAULT 'unspecified'"
            )
        run_cols = {str(r[1]) for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
        if run_cols and "check_id" not in run_cols:
            conn.execute(
                "ALTER TABLE runs ADD COLUMN check_id TEXT NOT NULL DEFAULT ''"
            )

    def ensure_readable(self, *, require_chunks: bool = False) -> None:
        if not self.db_path.is_file():
            raise MemoryRefusal(RefusalCode.INDEX_MISSING, detail=str(self.db_path))
        with self._managed_conn() as conn:
            tables = {
                str(r[0])
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            }
            conn.execute("SELECT COUNT(*) FROM sources").fetchone()
            if require_chunks and ("chunks_fts" not in tables or "links_fts" not in tables):
                raise MemoryRefusal(
                    RefusalCode.INDEX_UNREADABLE,
                    detail="устаревшая схема индекса (нет chunks_fts/links_fts); выполните build",
                )

    @contextmanager
    def transaction(self) -> Generator[sqlite3.Connection]:
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE;")
            yield conn
            conn.execute("COMMIT;")
        except MemoryRefusal:
            conn.execute("ROLLBACK;")
            raise
        except sqlite3.IntegrityError:
            conn.execute("ROLLBACK;")
            raise
        except sqlite3.DatabaseError as exc:
            conn.execute("ROLLBACK;")
            raise MemoryRefusal(
                self.db_error_code,
                detail=f"{self.db_path}: {exc}",
            ) from exc
        finally:
            conn.close()
