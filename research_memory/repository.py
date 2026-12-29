"""SQL-адаптер хранилища research_memory (единый владелец sqlite3-запросов)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import TYPE_CHECKING, Any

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
from research_memory.models import KnowledgeRecord, LinkEntry, PrecheckRecord, RunRecord

if TYPE_CHECKING:
    from research_memory.store import MemoryStore


def row_to_run(row: Any) -> RunRecord:
    raw_refusal = row["refusal_code"]
    raw_result = row["result_json"]
    raw_check_id = row["check_id"] if "check_id" in row.keys() else ""
    return RunRecord(
        run_id=str(row["run_id"]),
        protocol_hash=str(row["protocol_hash"]),
        question=str(row["question"]),
        method=str(row["method"]),
        code_revision=str(row["code_revision"]),
        dataset_split=str(row["dataset_split"]),
        weights=str(row["weights"]),
        settings=json.loads(str(row["settings_json"])),
        metrics=json.loads(str(row["metrics_json"])),
        budget=json.loads(str(row["budget_json"])),
        seed=int(row["seed"]),
        state=RunState(str(row["state"])),
        executor=str(row["executor"]),
        worktree=str(row["worktree"]),
        diff_description=str(row["diff_description"]),
        reproduces_run_id=row["reproduces_run_id"],
        reproduction_reason=str(row["reproduction_reason"]),
        retry_of_run_id=row["retry_of_run_id"],
        hypothesis_id=row["hypothesis_id"],
        check_id=str(raw_check_id or ""),
        result=json.loads(str(raw_result)) if raw_result else None,
        failure_reason=str(row["failure_reason"]),
        refusal_code=RefusalCode(str(raw_refusal)) if raw_refusal else None,
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def row_to_record(row: Any) -> KnowledgeRecord:
    raw_scope = row["evidence_scope"] if "evidence_scope" in row.keys() else "unspecified"
    return KnowledgeRecord(
        record_id=str(row["record_id"]),
        kind=RecordKind(str(row["kind"])),
        verdict=Verdict(str(row["verdict"])),
        evidence_class=EvidenceClass(str(row["evidence_class"])),
        evidence_scope=EvidenceScope(str(raw_scope)),
        title=str(row["title"]),
        body=str(row["body"]),
        topic=str(row["topic"]),
        source_path=str(row["source_path"]),
        locator=str(row["locator"]),
        applicability=str(row["applicability"]),
        revision_trigger=str(row["revision_trigger"]),
        version=int(row["version"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


def row_to_link(row: Any) -> LinkEntry:
    return LinkEntry(
        link_id=str(row["link_id"]),
        src_id=str(row["src_id"]),
        dst_id=str(row["dst_id"]),
        link_kind=LinkKind(str(row["link_kind"])),
        note=str(row["note"]),
        created_at=str(row["created_at"]),
    )


def row_to_precheck(row: Any) -> PrecheckRecord:
    return PrecheckRecord(
        check_id=str(row["check_id"]),
        query=str(row["query"]),
        protocol_hash=str(row["protocol_hash"]),
        index_version=str(row["index_version"]),
        matched_source_ids=tuple(json.loads(str(row["matched_source_ids_json"]))),
        matched_paths=tuple(json.loads(str(row["matched_paths_json"]))),
        context_text=str(row["context_text"]),
        decision=CheckDecision(str(row["decision"])),
        executor=str(row["executor"]),
        worktree=str(row["worktree"]),
        created_at=str(row["created_at"]),
    )


def is_integrity_error(exc: Exception) -> bool:
    return isinstance(exc, sqlite3.IntegrityError)


def is_database_error(exc: Exception) -> bool:
    return isinstance(exc, sqlite3.DatabaseError)


def _fetch_dicts(
    store: MemoryStore, sql: str, params: tuple[Any, ...] = ()
) -> list[dict[str, Any]]:
    conn = store._connect()
    try:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _placeholders(values: set[str]) -> tuple[str, tuple[str, ...]]:
    ordered = tuple(sorted(values))
    return ",".join("?" for _ in ordered), ordered


class IndexRepository:
    """Доступ к пересобираемому поисковому индексу (`research_memory.sqlite3`)."""

    def __init__(self, store: MemoryStore) -> None:
        self.store = store

    def _fetch_sources_where(self, where_sql: str, params: tuple[Any, ...]) -> list[dict[str, Any]]:
        sql = (
            "SELECT s.*, f.lemmas, 0.0 AS rank FROM sources s"  # noqa: S608
            " JOIN sources_fts f ON f.source_id = s.source_id"
            f" WHERE {where_sql} ORDER BY s.path, s.source_id"
        )
        return _fetch_dicts(self.store, sql, params)

    def replace_sources(
        self,
        docs: list[dict[str, Any]],
        built_at: str,
        *,
        chunks: list[dict[str, Any]] | None = None,
        links: list[tuple[str, str, str, str]] | None = None,
    ) -> None:
        with self.store.transaction() as conn:
            conn.execute("DELETE FROM sources")
            conn.execute("DELETE FROM sources_fts")
            conn.execute("DELETE FROM source_chunks")
            conn.execute("DELETE FROM chunks_fts")
            conn.execute("DELETE FROM links_fts")
            for doc in docs:
                conn.execute(
                    "INSERT INTO sources (source_id, path, sha256, doc_type, title, topic,"
                    " version, evidence_class, conditions, outcome, limitations, body,"
                    " locations_json, size_bytes) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    doc["row"],
                )
                conn.execute(
                    "INSERT INTO sources_fts (source_id, path, title, topic, conditions,"
                    " outcome, limitations, lemmas, body) VALUES (?,?,?,?,?,?,?,?,?)",
                    doc["fts"],
                )
            for chunk in chunks or []:
                conn.execute(
                    "INSERT INTO source_chunks (chunk_id, source_id, path, version,"
                    " chunk_idx, heading, body) VALUES (?,?,?,?,?,?,?)",
                    chunk["row"],
                )
                conn.execute(
                    "INSERT INTO chunks_fts (chunk_id, source_id, path, heading,"
                    " lemmas, body) VALUES (?,?,?,?,?,?)",
                    chunk["fts"],
                )
            for link_row in links or []:
                conn.execute(
                    "INSERT INTO links_fts (target_path, source_path, description, lemmas)"
                    " VALUES (?,?,?,?)",
                    link_row,
                )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                ("built_at", built_at),
            )
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                ("doc_count", str(len(docs))),
            )

    def query_chunks_fts(self, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        sql = (
            "SELECT c.chunk_id, c.source_id, c.path, c.version, c.heading, c.body,"
            " f.lemmas, bm25(chunks_fts, 0.0, 0.0, 1.5, 4.0, 2.5, 1.0) AS rank"
            " FROM chunks_fts f JOIN source_chunks c ON c.chunk_id = f.chunk_id"
            " WHERE chunks_fts MATCH ? ORDER BY rank, c.chunk_id LIMIT ?"
        )
        return _fetch_dicts(self.store, sql, (match_expr, limit))

    def query_links_fts(self, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        sql = (
            "SELECT target_path, source_path, description, lemmas,"
            " bm25(links_fts, 1.0, 0.0, 2.0, 2.5) AS rank"
            " FROM links_fts WHERE links_fts MATCH ?"
            " ORDER BY rank, target_path, source_path LIMIT ?"
        )
        return _fetch_dicts(self.store, sql, (match_expr, limit))

    def count_sources(self) -> int:
        conn = self.store._connect()
        try:
            row = conn.execute("SELECT COUNT(*) FROM sources").fetchone()
            return int(row[0]) if row is not None else 0
        finally:
            conn.close()

    def get_lemma_doc_freqs(self, lemmas: set[str]) -> dict[str, int]:
        if not lemmas:
            return {}
        conn = self.store._connect()
        try:
            freqs: dict[str, int] = {}
            for tok in sorted(lemmas):
                safe = tok.replace('"', "")
                if not safe:
                    freqs[tok] = 0
                    continue
                row = conn.execute(
                    "SELECT COUNT(*) FROM sources_fts WHERE lemmas MATCH ?",
                    (f'"{safe}"',),
                ).fetchone()
                freqs[tok] = int(row[0]) if row is not None else 0
            return freqs
        finally:
            conn.close()

    def query_fts(self, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        sql = (
            "SELECT s.*, f.lemmas,"
            " bm25(sources_fts, 0.0, 1.5, 4.0, 2.0, 1.5, 2.0, 1.2, 2.5, 1.0) AS rank"
            " FROM sources_fts f JOIN sources s ON s.source_id = f.source_id"
            " WHERE sources_fts MATCH ? ORDER BY rank, s.source_id LIMIT ?"
        )
        return _fetch_dicts(self.store, sql, (match_expr, limit))

    def fetch_sources_by_ids(self, source_ids: set[str]) -> list[dict[str, Any]]:
        if not source_ids:
            return []
        marks, ordered = _placeholders(source_ids)
        return self._fetch_sources_where(f"s.source_id IN ({marks})", ordered)

    def fetch_primary_sources_by_paths(self, paths: set[str]) -> list[dict[str, Any]]:
        return self.fetch_sources_by_paths(paths, primary_only=True)

    def fetch_sources_by_paths(
        self, paths: set[str], *, primary_only: bool = False
    ) -> list[dict[str, Any]]:
        if not paths:
            return []
        marks, ordered = _placeholders(paths)
        prefix = "s.version = 'disk' AND " if primary_only else ""
        return self._fetch_sources_where(f"{prefix}s.path IN ({marks})", ordered)

    def get_source(self, source_id: str) -> dict[str, Any] | None:
        rows = _fetch_dicts(
            self.store,
            "SELECT source_id, path, version, sha256, title, topic, body FROM sources"
            " WHERE source_id = ?",
            (source_id,),
        )
        return rows[0] if rows else None

    def iter_gap_sources(self) -> list[dict[str, Any]]:
        return _fetch_dicts(
            self.store,
            "SELECT path, topic, evidence_class FROM sources ORDER BY path, source_id",
        )

    def get_index_version(self) -> str:
        rows = _fetch_dicts(
            self.store,
            "SELECT path, version, sha256 FROM sources ORDER BY path, version, sha256",
        )
        payload = {
            "schema": "v2",
            "sources": [(str(r["path"]), str(r["version"]), str(r["sha256"])) for r in rows],
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


class LedgerRepository:
    """Доступ к транзакционному журналу попыток и карточек (`research_runs.sqlite3`)."""

    def __init__(self, store: MemoryStore) -> None:
        self.store = store

    def import_card_versioned(
        self,
        *,
        record_id: str,
        decide_fn: Any,
    ) -> int:
        with self.store.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM records WHERE record_id = ?", (record_id,)
            ).fetchone()
            existing: dict[str, Any] | None = None
            if row is not None:
                ver_row = conn.execute(
                    "SELECT source_sha256 FROM record_versions"
                    " WHERE record_id = ? AND version = ?",
                    (record_id, int(row["version"])),
                ).fetchone()
                existing = dict(row)
                existing["source_sha256"] = str(ver_row["source_sha256"]) if ver_row else ""
            plan = decide_fn(existing)
            if plan["action"] == "noop":
                return int(plan["version"])
            if plan["action"] == "insert":
                conn.execute(
                    "INSERT INTO records (record_id, kind, verdict, evidence_class,"
                    " evidence_scope, title, body, topic, source_path, locator,"
                    " applicability, revision_trigger, version, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    plan["record_params"],
                )
            else:
                conn.execute(
                    "UPDATE records SET kind=?, verdict=?, evidence_class=?,"
                    " evidence_scope=?, title=?, body=?, topic=?, source_path=?,"
                    " locator=?, applicability=?, revision_trigger=?, version=?,"
                    " updated_at=? WHERE record_id=?",
                    plan["record_params"],
                )
            conn.execute(
                "INSERT INTO record_versions (record_id, version, verdict, body,"
                " source_path, locator, source_sha256, created_at) VALUES (?,?,?,?,?,?,?,?)",
                plan["version_params"],
            )
            return int(plan["version"])

    @staticmethod
    def _insert_record_and_version(
        conn: sqlite3.Connection,
        record_row: tuple[Any, ...],
        version_row: tuple[Any, ...],
        *,
        or_ignore: bool = False,
    ) -> None:
        prefix = "INSERT OR IGNORE" if or_ignore else "INSERT"
        conn.execute(
            f"{prefix} INTO records (record_id, kind, verdict, evidence_class,"  # noqa: S608
            " evidence_scope, title, body, topic, source_path, locator,"
            " applicability, revision_trigger, version, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            record_row,
        )
        conn.execute(
            f"{prefix} INTO record_versions (record_id, version, verdict, body,"  # noqa: S608
            " source_path, locator, source_sha256, created_at) VALUES (?,?,?,?,?,?,?,?)",
            version_row,
        )

    def insert_record_with_version(
        self, record_row: tuple[Any, ...], version_row: tuple[Any, ...]
    ) -> None:
        with self.store.transaction() as conn:
            self._insert_record_and_version(conn, record_row, version_row)

    def get_record(self, record_id: str) -> KnowledgeRecord | None:
        conn = self.store._connect()
        try:
            row = conn.execute(
                "SELECT * FROM records WHERE record_id = ?", (record_id,)
            ).fetchone()
            return row_to_record(row) if row is not None else None
        finally:
            conn.close()

    def list_records(self) -> list[KnowledgeRecord]:
        rows = _fetch_dicts(
            self.store, "SELECT * FROM records ORDER BY updated_at DESC, record_id"
        )
        return [row_to_record(r) for r in rows]

    def list_record_latest_shas(self, record_ids: set[str]) -> dict[str, str]:
        if not record_ids:
            return {}
        marks, ordered = _placeholders(record_ids)
        sql = (
            "SELECT r.record_id, rv.source_sha256 FROM records r"  # noqa: S608
            " JOIN record_versions rv"
            " ON rv.record_id = r.record_id AND rv.version = r.version"
            f" WHERE r.record_id IN ({marks}) ORDER BY r.record_id"
        )
        return {
            str(r["record_id"]): str(r["source_sha256"])
            for r in _fetch_dicts(self.store, sql, ordered)
        }

    def list_records_by_paths(self, paths: set[str]) -> list[KnowledgeRecord]:
        if not paths:
            return []
        marks, ordered = _placeholders(paths)
        sql = (
            f"SELECT * FROM records WHERE source_path IN ({marks})"  # noqa: S608
            " ORDER BY updated_at DESC, record_id"
        )
        return [row_to_record(r) for r in _fetch_dicts(self.store, sql, ordered)]

    def insert_link(self, row: tuple[Any, ...]) -> None:
        self._exec_write(
            "INSERT INTO links (link_id, src_id, dst_id, link_kind, note, created_at)"
            " VALUES (?,?,?,?,?,?)",
            row,
        )

    def _exec_write(self, sql: str, params: tuple[Any, ...]) -> None:
        with self.store.transaction() as conn:
            conn.execute(sql, params)

    def list_links(self, entity_id: str) -> list[LinkEntry]:
        rows = _fetch_dicts(
            self.store,
            "SELECT * FROM links WHERE src_id = ? OR dst_id = ? ORDER BY created_at, link_id",
            (entity_id, entity_id),
        )
        return [row_to_link(r) for r in rows]

    def insert_citation(self, row: tuple[Any, ...]) -> None:
        self._exec_write(
            "INSERT INTO citations (citation_id, record_id, source_path, locator,"
            " quote, source_sha256, verified, checked_at) VALUES (?,?,?,?,?,?,?,?)",
            row,
        )

    def get_run(self, run_id: str) -> RunRecord | None:
        rows = _fetch_dicts(self.store, "SELECT * FROM runs WHERE run_id = ?", (run_id,))
        return row_to_run(rows[0]) if rows else None

    def list_runs(self) -> list[RunRecord]:
        rows = _fetch_dicts(self.store, "SELECT * FROM runs ORDER BY created_at DESC, run_id")
        return [row_to_run(r) for r in rows]

    def insert_precheck(self, row: tuple[Any, ...]) -> None:
        self._exec_write(
            "INSERT INTO prechecks (check_id, query, protocol_hash, index_version,"
            " matched_source_ids_json, matched_paths_json, context_text, decision,"
            " executor, worktree, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            row,
        )

    def get_precheck(self, check_id: str) -> PrecheckRecord | None:
        rows = _fetch_dicts(
            self.store, "SELECT * FROM prechecks WHERE check_id = ?", (check_id,)
        )
        return row_to_precheck(rows[0]) if rows else None

    def list_prechecks(self, *, limit: int = 50) -> list[PrecheckRecord]:
        rows = _fetch_dicts(
            self.store,
            "SELECT * FROM prechecks ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        )
        return [row_to_precheck(r) for r in rows]

    def register_run_atomic(
        self,
        *,
        checker: Any,
        insert_row: tuple[Any, ...],
        proto_hash: str,
        method: str,
        question: str,
        reproduces_id: str | None,
        retry_of: str | None,
    ) -> None:
        with self.store.transaction() as conn:
            orig = (
                conn.execute(
                    "SELECT run_id, state, protocol_hash FROM runs WHERE run_id = ?",
                    (reproduces_id,),
                ).fetchone()
                if reproduces_id
                else None
            )
            orig_retry = (
                conn.execute(
                    "SELECT run_id, state FROM runs WHERE run_id = ?",
                    (retry_of,),
                ).fetchone()
                if retry_of
                else None
            )
            active = conn.execute(
                "SELECT * FROM runs WHERE protocol_hash = ? AND state = ?",
                (proto_hash, RunState.RUNNING.value),
            ).fetchone()
            completed = conn.execute(
                "SELECT * FROM runs WHERE protocol_hash = ? AND state = ?"
                " ORDER BY updated_at DESC, run_id LIMIT 1",
                (proto_hash, RunState.COMPLETED.value),
            ).fetchone()
            similar = conn.execute(
                "SELECT * FROM runs WHERE method = ? AND question = ?"
                " AND protocol_hash != ? ORDER BY created_at DESC, run_id LIMIT 1",
                (method, question, proto_hash),
            ).fetchone()
            checker(
                dict(orig) if orig is not None else None,
                dict(orig_retry) if orig_retry is not None else None,
                dict(active) if active is not None else None,
                dict(completed) if completed is not None else None,
                dict(similar) if similar is not None else None,
            )
            conn.execute(
                "INSERT INTO runs (run_id, protocol_hash, question, method, code_revision,"
                " dataset_split, weights, settings_json, metrics_json, budget_json, seed,"
                " state, executor, worktree, diff_description, reproduces_run_id,"
                " reproduction_reason, retry_of_run_id, hypothesis_id, check_id, result_json,"
                " failure_reason, refusal_code, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                insert_row,
            )

    def insert_review_atomic(
        self,
        *,
        record_row: tuple[Any, ...],
        version_row: tuple[Any, ...],
        citation_row: tuple[Any, ...],
        link_row: tuple[Any, ...],
    ) -> None:
        with self.store.transaction() as conn:
            self._insert_record_and_version(conn, record_row, version_row)
            conn.execute(
                "INSERT INTO citations (citation_id, record_id, source_path, locator,"
                " quote, source_sha256, verified, checked_at) VALUES (?,?,?,?,?,?,?,?)",
                citation_row,
            )
            conn.execute(
                "INSERT INTO links (link_id, src_id, dst_id, link_kind, note, created_at)"
                " VALUES (?,?,?,?,?,?)",
                link_row,
            )

    def transition_run_atomic(
        self,
        *,
        run_id: str,
        apply_fn: Any,
    ) -> RunRecord:
        with self.store.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            decision = apply_fn(dict(row) if row is not None else None)
            if decision["noop"]:
                return row_to_run(row)
            conn.execute(
                "UPDATE runs SET state = ?, result_json = ?, failure_reason = ?,"
                " refusal_code = ?, updated_at = ? WHERE run_id = ?",
                decision["update_params"],
            )
            conn.execute(
                "INSERT INTO run_events (run_id, from_state, to_state, event, actor,"
                " payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                decision["event_params"],
            )
            if "draft_record_params" in decision:
                self._insert_record_and_version(
                    conn,
                    decision["draft_record_params"],
                    decision["draft_version_params"],
                    or_ignore=True,
                )
            updated = conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            return row_to_run(updated)
