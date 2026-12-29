"""CLI и публичный API детерминированной консолидации истории (gf#944)."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from research_memory.consolidate_models import (
    CONSOLIDATE_RULES_VERSION,
    CONSOLIDATED_DB_NAME,
    HISTORY_DB_NAME,
    ConsolidationBuildResult,
    ConsolidationReport,
)
from research_memory.consolidate_repository import (
    ConsolidatedReadAdapter,
    HistoryReadAdapter,
    write_projection_atomic,
)
from research_memory.consolidate_rules import (
    build_consolidation_report,
    build_fts_query,
    consolidate_row_batch,
    finalize_candidates_and_groups,
    is_non_research_path,
    select_verification_candidates,
)
from research_memory.generated.enums import RefusalCode
from research_memory.history import add_report_and_search_parsers
from research_memory.history_service import row_to_history_hit
from research_memory.models import SearchHit
from research_memory.state import MemoryRefusal
from research_memory.verification import filter_superseded_rows, resolve_superseded_refs
from research_memory.verification_models import VerificationInputItem, extract_line_slice

_write_projection_atomic = write_projection_atomic


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _assert_fresh_consolidation(state_dir: Path) -> None:
    sdir = Path(state_dir)
    cons_file = sdir / CONSOLIDATED_DB_NAME
    hist_file = sdir / HISTORY_DB_NAME
    if not cons_file.is_file():
        raise MemoryRefusal(RefusalCode.INDEX_MISSING, detail=str(cons_file))
    if not hist_file.is_file():
        raise MemoryRefusal(RefusalCode.INDEX_MISSING, detail=str(hist_file))
    with ConsolidatedReadAdapter(sdir) as cread:
        stored_rules = cread.read_meta("rules_version")
        stored_fp = cread.read_meta("source_history_fingerprint")
    with HistoryReadAdapter(sdir) as hread:
        live_fp = hread.read_history_fingerprint()
    if stored_rules != CONSOLIDATE_RULES_VERSION or stored_fp != live_fp:
        raise MemoryRefusal(
            RefusalCode.PRECHECK_STALE,
            detail=(
                "consolidated.sqlite3 устарела; выполните "
                f"python3 -m research_memory.consolidate build --state-dir {sdir}"
            ),
        )


def build_consolidation(state_dir: Path) -> ConsolidationBuildResult:
    """Читает history.sqlite3 read-only и атомарно создаёт consolidated.sqlite3."""
    sdir = Path(state_dir)
    hist_file = sdir / HISTORY_DB_NAME
    if not hist_file.is_file():
        raise MemoryRefusal(RefusalCode.INDEX_MISSING, detail=str(hist_file))

    groups: dict[str, dict[str, Any]] = {}
    active_seen = 0
    with HistoryReadAdapter(sdir) as hread:
        hread.begin_read_snapshot()
        hist_rules_ver = hread.read_meta_rules_version()
        hist_fingerprint = hread.read_history_fingerprint()
        hidden_cnt = hread.read_hidden_count()
        excl_counts = hread.read_exclusion_counts()
        for batch in hread.iter_active_extracted_batches(batch_size=2000):
            active_seen += consolidate_row_batch(batch, groups)

    candidates, exp_groups = finalize_candidates_and_groups(groups)
    report = build_consolidation_report(
        source_history_rules_version=hist_rules_ver,
        source_history_fingerprint=hist_fingerprint,
        active_cards_seen=active_seen,
        hidden_skipped_or_error=hidden_cnt,
        by_exclusion_reason=excl_counts,
        candidates=candidates,
        exp_groups=exp_groups,
        db_size_bytes=0,
    )
    db_bytes = _write_projection_atomic(
        state_dir=sdir,
        source_history_rules_version=hist_rules_ver,
        source_history_fingerprint=hist_fingerprint,
        candidates=candidates,
        exp_groups=exp_groups,
        report=report,
        created_at=_now_iso(),
    )
    return ConsolidationBuildResult(
        rules_version=CONSOLIDATE_RULES_VERSION,
        source_history_fingerprint=hist_fingerprint,
        active_cards_seen=active_seen,
        unique_candidates=report.unique_candidates,
        deduplicated_version_dups=report.deduplicated_version_dups,
        hidden_skipped_or_error=hidden_cnt,
        experiment_groups_count=report.experiment_groups_count,
        db_size_bytes=db_bytes,
    )


def get_consolidation_report(state_dir: Path) -> ConsolidationReport:
    _assert_fresh_consolidation(state_dir)
    cons_file = Path(state_dir) / CONSOLIDATED_DB_NAME
    with ConsolidatedReadAdapter(state_dir) as cread:
        raw = cread.read_report_json()
    if raw is None:
        raise MemoryRefusal(RefusalCode.INDEX_UNREADABLE, detail=str(cons_file))
    return ConsolidationReport.model_validate_json(raw)


def search_consolidated(state_dir: Path, query: str, limit: int = 5) -> list[SearchHit]:
    """Ищет по консолидированным кандидатам; source_id ведёт в history:<primary_card_id>."""
    cons_file = Path(state_dir) / CONSOLIDATED_DB_NAME
    if not cons_file.is_file():
        return []
    _assert_fresh_consolidation(state_dir)
    fts_query = build_fts_query(query)
    if not fts_query:
        return []
    superseded = resolve_superseded_refs(state_dir)
    target = max(1, limit)
    fetch_limit = max(target * 4, 24) + len(superseded)
    with ConsolidatedReadAdapter(state_dir) as cread:
        rows = cread.read_search_rows(fts_query, fetch_limit)
    rows = filter_superseded_rows(
        rows, superseded, sha_key="primary_sha256", locator_key="primary_locator"
    )
    hits: list[SearchHit] = []
    for row in rows:
        if is_non_research_path(str(row.get("path") or "")):
            continue
        snippet = str(row.get("summary") or "")
        budget = str(row.get("budget") or "")
        if budget and f"N={budget}" not in snippet:
            snippet = f"[N={budget}] {snippet}"
        hits.append(
            row_to_history_hit(row, source_id=f"history:{row['primary_card_id']}", snippet=snippet)
        )
        if len(hits) >= target:
            break
    return hits


def export_verification_queue(
    state_dir: Path, *, limit: int = 20
) -> list[VerificationInputItem]:
    """Формирует детерминированную очередь VerificationInputItem с точным текстом из архива."""
    _assert_fresh_consolidation(state_dir)
    with ConsolidatedReadAdapter(state_dir) as cread:
        all_rows = [
            r
            for r in cread.read_export_candidates()
            if not is_non_research_path(str(r.get("path") or ""))
        ]
    chosen = select_verification_candidates(all_rows, max(0, limit))
    if not chosen:
        return []
    needed_shas = {str(r["primary_sha256"]) for r in chosen}
    with HistoryReadAdapter(state_dir) as hread:
        texts = hread.read_blob_texts(needed_shas)
    items: list[VerificationInputItem] = []
    for row in chosen:
        sha = str(row["primary_sha256"])
        blob_text = texts.get(sha)
        if blob_text is None:
            continue
        exact_text = extract_line_slice(blob_text, str(row["primary_locator"]))
        items.append(
            VerificationInputItem(
                id=str(row["cand_id"]),
                source_sha256=sha,
                locator=str(row["primary_locator"]),
                text=exact_text,
            )
        )
    return items


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python3 -m research_memory.consolidate",
        description="Детерминированная консолидация архива истории исследований (gf#944)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    bld = sub.add_parser("build", help="Построить consolidated.sqlite3 из history.sqlite3")
    bld.add_argument("--state-dir", type=Path, required=True)
    bld.add_argument("--json", action="store_true", dest="as_json")

    add_report_and_search_parsers(sub)

    exp = sub.add_parser("export", help="Экспорт очереди VerificationInputItem в JSON")
    exp.add_argument("--state-dir", type=Path, required=True)
    exp.add_argument("--output", type=Path, required=True)
    exp.add_argument("--limit", type=int, default=20)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "export":
        try:
            queue = export_verification_queue(args.state_dir, limit=args.limit)
        except MemoryRefusal as exc:
            print(str(exc), file=sys.stderr)
            return 1
        payload = [it.model_dump(mode="json") for it in queue]
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return 0
    try:
        if args.command == "build":
            payload = build_consolidation(args.state_dir).model_dump(mode="json")
        elif args.command == "report":
            payload = get_consolidation_report(args.state_dir).model_dump(mode="json")
        elif args.command == "search":
            payload = [
                h.model_dump(mode="json")
                for h in search_consolidated(args.state_dir, args.query, limit=args.limit)
            ]
        else:
            return 1
    except MemoryRefusal as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


__all__ = [
    "build_consolidation",
    "export_verification_queue",
    "get_consolidation_report",
    "main",
    "search_consolidated",
]

if __name__ == "__main__":
    raise SystemExit(main())
