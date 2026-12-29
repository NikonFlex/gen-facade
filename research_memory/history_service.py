"""Сервис переноса, отчётности и поиска по истории исследований (gf#944)."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from research_memory.generated.enums import EvidenceClass, RefusalCode
from research_memory.history_extract import extract_from_blob
from research_memory.history_inventory import collect_history_inventory, load_pilot_hashes
from research_memory.history_models import (
    DEFAULT_MAX_DB_MB,
    RULES_VERSION,
    BlobExtractionResult,
    HistoryCoverageReport,
    HistoryImportResult,
    HistoryLink,
    rules_version_for_path,
)
from research_memory.history_repository import HISTORY_DB_NAME, HistoryRepository
from research_memory.models import SearchHit
from research_memory.state import MemoryRefusal
from research_memory.verification import resolve_superseded_refs

_FTS_TOKEN_RE = re.compile(r"[a-zA-Zа-яА-ЯёЁ0-9]+")


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _pick_representative_path(occurrences: list[Any]) -> dict[str, tuple[str, bool]]:
    by_sha: dict[str, tuple[str, bool]] = {}
    for occ in occurrences:
        prev = by_sha.get(occ.sha256)
        if prev is None or (occ.is_current and not prev[1]):
            by_sha[occ.sha256] = (occ.path, bool(occ.is_current or (prev[1] if prev else False)))
    return by_sha


def _build_version_links(occurrences: list[Any]) -> list[HistoryLink]:
    seen: set[tuple[str, str]] = set()
    links: list[HistoryLink] = []
    for occ in occurrences:
        if not occ.predecessor_sha256 or occ.predecessor_sha256 == occ.sha256:
            continue
        pair = (occ.sha256, occ.predecessor_sha256)
        if pair in seen:
            continue
        seen.add(pair)
        links.append(
            HistoryLink(
                src_id=f"history:{occ.sha256}",
                dst_id=f"history:{occ.predecessor_sha256}",
                link_kind="supersedes",
                note=occ.path,
            )
        )
    return links


def import_history(
    *,
    state_dir: Path,
    repo_root: Path | None = None,
    pilot_path: Path | None = None,
    archives: list[Path] | None = None,
    max_db_mb: int = DEFAULT_MAX_DB_MB,
    include_history: bool = True,
    include_branches: bool = True,
) -> HistoryImportResult:
    """Выполняет защищённый детерминированный перенос истории в history.sqlite3."""
    root = Path(repo_root or Path.cwd()).resolve()
    pilot_hashes = load_pilot_hashes(pilot_path)
    max_bytes = max_db_mb * 1024 * 1024
    bundle = collect_history_inventory(
        root,
        archives=archives,
        include_history=include_history,
        include_branches=include_branches,
    )
    rep_map = _pick_representative_path(bundle.occurrences)
    now = _now_iso()
    parsed_fresh = 0
    cache_hits = 0

    with HistoryRepository(state_dir) as repo:
        for digest in sorted(bundle.blobs):
            repo.upsert_blob(bundle.blob_records[digest], bundle.blobs[digest])
        repo.replace_locations_and_exclusions(bundle.occurrences, bundle.exclusions)
        repo.add_version_links(_build_version_links(bundle.occurrences))

        for digest in sorted(bundle.blobs):
            if repo.db_size_bytes() > max_bytes:
                raise RuntimeError(
                    f"history.sqlite3 превысил лимит {max_db_mb} МБ ({repo.db_size_bytes()} байт)"
                )
            if pilot_hashes is not None and digest not in pilot_hashes:
                repo.mark_skipped_pilot(digest, RULES_VERSION, now)
                continue
            path, is_current = rep_map[digest]
            blob_rules_ver = rules_version_for_path(path)
            cached = repo.has_cached_extraction(blob_rules_ver, digest)
            if cached is not None:
                cache_hits += 1
                repo.touch_cached_blob(
                    rules_version=blob_rules_ver,
                    sha256=digest,
                    cached=cached,
                    is_current=is_current,
                    updated_at=now,
                )
                continue
            parsed_fresh += 1
            blob_rec = bundle.blob_records[digest]
            if blob_rec.is_binary:
                res = BlobExtractionResult(
                    sha256=digest,
                    status="no_research_content",
                    reason="binary_content",
                )
            else:
                text = bundle.blobs[digest].decode("utf-8", errors="replace")
                res = extract_from_blob(path, text, digest)
            card_links = [
                HistoryLink(
                    src_id=f"history:{c.card_id}",
                    dst_id=f"history:{digest}",
                    link_kind="derived_from",
                    note=c.locator,
                )
                for c in res.cards
            ]
            repo.save_extraction_atomic(
                rules_version=blob_rules_ver,
                result=res,
                is_current=is_current,
                updated_at=now,
                links=card_links,
            )

        report = repo.build_report()
        return HistoryImportResult(
            rules_version=RULES_VERSION,
            pilot_mode=pilot_hashes is not None,
            total_locations=report.total_locations,
            unique_blobs=report.unique_blobs,
            extracted_blobs=report.extracted_blobs,
            parsed_fresh=parsed_fresh,
            cache_hits=cache_hits,
            no_research_content=report.no_research_content,
            parse_errors=report.parse_errors,
            skipped_pilot=report.skipped_pilot,
            excluded_count=report.excluded_count,
            total_cards=report.total_cards,
            db_size_bytes=report.db_size_bytes,
            max_db_bytes=max_bytes,
        )


def build_history_report(state_dir: Path) -> HistoryCoverageReport:
    return _with_existing_repo(state_dir, lambda repo: repo.build_report())


def _build_fts_query(query: str) -> str:
    tokens = [tok.lower() for tok in _FTS_TOKEN_RE.findall(query) if len(tok) >= 1]
    unique = list(dict.fromkeys(tokens))[:12]
    if not unique:
        return ""
    return " OR ".join(f'"{tok}"' for tok in unique)


def _safe_evidence_class(raw: str) -> EvidenceClass:
    try:
        ev = EvidenceClass(raw)
    except ValueError:
        return EvidenceClass.CANDIDATE
    return EvidenceClass.CANDIDATE if ev is EvidenceClass.PROVEN_FACT else ev


def row_to_history_hit(row: dict[str, Any], *, source_id: str, snippet: str) -> SearchHit:
    rank = float(row.get("rank") or 0.0)
    score = round(max(0.01, -rank + 1.0), 4)
    return SearchHit(
        source_id=source_id,
        path=str(row.get("path") or ""),
        title=str(row.get("title") or ""),
        topic=str(row.get("topic") or "architecture"),
        score=score,
        evidence_class=_safe_evidence_class(str(row.get("evidence_class") or "candidate")),
        conditions=str(row.get("conditions") or ""),
        outcome=str(row.get("outcome") or ""),
        limitations=str(row.get("limitations") or ""),
        snippet=snippet,
    )


def search_history(state_dir: Path, query: str, limit: int = 5) -> list[SearchHit]:
    """Ищет по карточкам истории; возвращает SearchHit с source_id вида 'history:<card_id>'."""
    db_file = Path(state_dir) / HISTORY_DB_NAME
    if not db_file.is_file():
        return []
    fts_query = _build_fts_query(query)
    if not fts_query:
        return []
    superseded = resolve_superseded_refs(state_dir)
    with HistoryRepository(state_dir, read_only=True) as repo:
        rows = repo.search_cards(fts_query, limit=max(1, limit), exclude_refs=superseded)
    return [
        row_to_history_hit(
            row,
            source_id=f"history:{row['card_id']}",
            snippet=str(row.get("quote") or row.get("body") or "")[:360],
        )
        for row in rows
    ]


def get_history_source(state_dir: Path, source_id: str) -> dict[str, Any]:
    """Возвращает источник истории: source_id, path, version, sha256, title, topic, body."""
    db_file = Path(state_dir) / HISTORY_DB_NAME
    if not db_file.is_file():
        raise MemoryRefusal(RefusalCode.RECORD_NOT_FOUND, detail=source_id)
    with HistoryRepository(state_dir, read_only=True) as repo:
        row = repo.get_source_by_identifier(source_id)
    if row is None:
        raise MemoryRefusal(RefusalCode.RECORD_NOT_FOUND, detail=source_id)
    normalized_id = source_id if source_id.startswith("history:") else f"history:{source_id}"
    return {
        "source_id": normalized_id,
        "path": str(row.get("path") or ""),
        "version": str(row.get("version_num") or 1),
        "sha256": str(row["sha256"]),
        "title": str(row.get("title") or ""),
        "topic": str(row.get("topic") or "architecture"),
        "body": str(row.get("body") or ""),
        "locator": str(row.get("locator") or ""),
        "quote": str(row.get("quote") or ""),
        "verdict": str(row.get("verdict") or "candidate"),
    }


def _with_existing_repo(state_dir: Path, fn: Any) -> Any:
    db_file = Path(state_dir) / HISTORY_DB_NAME
    if not db_file.is_file():
        raise MemoryRefusal(RefusalCode.INDEX_MISSING, detail=str(db_file))
    with HistoryRepository(state_dir, read_only=True) as repo:
        return fn(repo)


def export_history_manifest(state_dir: Path, *, limit: int | None = None) -> dict[str, Any]:
    return _with_existing_repo(state_dir, lambda repo: repo.export_manifest(limit=limit))


def export_history_review_queue(state_dir: Path, *, limit: int | None = None) -> dict[str, Any]:
    return _with_existing_repo(state_dir, lambda repo: repo.export_review_queue(limit=limit))
