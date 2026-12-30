"""Единый сервис Research Memory: раздельные БД индекса и журнала попыток (без SQL)."""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import uuid
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from research_memory.citations import (
    MemoryCardInput,
    load_memory_cards,
    verify_card_citation,
    verify_source_citation,
)
from research_memory.generated.enums import (
    ActorRole,
    CheckDecision,
    EvidenceClass,
    EvidenceScope,
    LinkKind,
    RecordKind,
    RefusalCode,
    RunState,
    Verdict,
)
from research_memory.generated.payload_models import ProtocolPayload
from research_memory.generated.prompts import CONTEXT_FOOTER, CONTEXT_HEADER
from research_memory.generated.transitions import PROTOCOL_FIELDS
from research_memory.generated.views import TOPICS
from research_memory.inventory import collect_branch_documents, collect_worktree_entries
from research_memory.models import (
    CitationCheck,
    GapReport,
    GapTopic,
    KnowledgeRecord,
    LinkEntry,
    PrecheckRecord,
    RunRecord,
    SearchHit,
)
from research_memory.release import attach_findings, read_release
from research_memory.repository import (
    IndexRepository,
    LedgerRepository,
    is_database_error,
    is_integrity_error,
)
from research_memory.state import (
    MemoryRefusal,
    advance_run,
    redact_json_value,
    redact_secrets,
    utc_now,
)
from research_memory.store import DB_FILENAME, LEDGER_FILENAME, MemoryStore, default_state_dir
from research_memory.text import (
    char_ngrams,
    classify_topic,
    compute_proximity_bonus,
    cosine_counter,
    extract_incoming_links,
    extract_metadata,
    extract_title,
    lemmatize,
    match_concepts,
    normalize_query_numbers,
    split_into_chunks,
    tokenize,
)

INDEX_DIRS = ("docs",)
HISTORY_PREFIX = "history:"


class SourceKind(StrEnum):
    INDEX = "index"
    HISTORY = "history"


@dataclass(frozen=True)
class SourceRef:
    kind: SourceKind
    item_id: str


def parse_source_ref(source_id: str) -> SourceRef:
    """Единый типизированный разбор адреса источника (основной индекс или архив истории)."""
    if source_id.startswith(HISTORY_PREFIX):
        item_id = source_id.removeprefix(HISTORY_PREFIX).strip()
        if not item_id:
            raise MemoryRefusal(
                RefusalCode.RECORD_NOT_FOUND,
                detail="пустой идентификатор источника истории",
            )
        return SourceRef(kind=SourceKind.HISTORY, item_id=item_id)
    return SourceRef(kind=SourceKind.INDEX, item_id=source_id)


_redact_secrets = redact_secrets
_redact_json_value = redact_json_value


def _decode_output(raw: str | bytes | None) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return raw


def _parse_safe_measurements(stdout: str | bytes | None) -> dict[str, Any]:
    parsed = _parse_json_measurements(_decode_output(stdout))
    return _redact_json_value(parsed) if parsed else {}


def _git_head(repo_root: Path) -> str:
    try:
        proc = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "--short=8", "HEAD"],  # noqa: S607
            cwd=repo_root,
            capture_output=True,
            text=True,
            check=False,
            timeout=10.0,
        )
    except subprocess.TimeoutExpired:
        return "timeout"
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else "nogit"


def _protocol_hash(protocol: dict[str, Any]) -> str:
    canonical = {field: protocol[field] for field in PROTOCOL_FIELDS if field != "question"}
    raw = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _validate_protocol(protocol: dict[str, Any]) -> dict[str, Any]:
    try:
        validated = ProtocolPayload.model_validate(protocol)
    except ValidationError as exc:
        raise MemoryRefusal(
            RefusalCode.PROTOCOL_INVALID,
            detail=str(exc).splitlines()[0],
        ) from exc
    return validated.model_dump(exclude_none=True)


def _parse_json_measurements(stdout: str) -> dict[str, Any]:
    for line in reversed(stdout.splitlines()):
        stripped = line.strip()
        if not (stripped.startswith("{") and stripped.endswith("}")):
            continue
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            return parsed
    return {}


def _fts_query(tokens: list[str]) -> str:
    parts: list[str] = []
    for tok in tokens:
        for piece in tok.split("-"):
            cleaned = re.sub(r"[^a-zA-Zа-яА-ЯёЁ0-9_]", "", piece)
            if len(cleaned) >= 2:
                parts.append(cleaned)
    unique = list(dict.fromkeys(parts))
    return " OR ".join(f'"{tok}"' for tok in unique[:24])


def _evidence_for_path(rel_path: str) -> EvidenceClass:
    _ = rel_path
    return EvidenceClass.CANDIDATE


def _canonical_prior(path: str, version: str) -> float:
    if version != "disk":
        return 0.0
    if path.startswith(("docs/research/", "docs/gf")):
        return 2.6
    if path.count("/") == 1 and path.startswith("docs/"):
        return 2.2
    if path.startswith("docs/tasks/"):
        return 0.4
    if path.startswith(("docs/journal/", "docs/examples/")):
        return 0.2
    return 1.0


def _card_bonus(
    path: str,
    cards_by_path: dict[str, list[KnowledgeRecord]],
    q_lemma_set: set[str],
    q_concept_set: set[str],
) -> float:
    cards = cards_by_path.get(path)
    if not cards:
        return 0.0
    best = 0.0
    for card in cards:
        card_lemmas = set(lemmatize(f"{card.title} {card.body}"))
        overlap = len(q_lemma_set & card_lemmas) / max(1, len(q_lemma_set))
        c_overlap = (
            len(q_concept_set & card_lemmas) / max(1, len(q_concept_set))
            if q_concept_set
            else 0.0
        )
        verdict_mult = 1.0 if card.verdict is Verdict.VERIFIED else 0.5
        best = max(best, (overlap * 5.0 + c_overlap * 2.0) * verdict_mult)
    return best


def _extract_headings(body: str) -> str:
    return " | ".join(
        line.lstrip("#").strip()
        for line in body.splitlines()
        if line.lstrip().startswith("#") and line.lstrip("#").strip()
    )[:2000]


def _snippet_from_body(body: str, query_tokens: set[str]) -> str:
    best_line = ""
    best_hits = -1
    for line in body.splitlines():
        clean = line.strip()
        if not clean or clean.startswith("<a "):
            continue
        hits = len(set(tokenize(clean)) & query_tokens)
        if hits > best_hits:
            best_hits = hits
            best_line = clean
    return best_line[:260]


def _proto_flags(protocol: dict[str, Any]) -> tuple[str | None, str, str, str | None]:
    return (
        str(protocol.get("reproduces_run_id") or "") or None,
        str(protocol.get("reason", "")).strip(),
        str(protocol.get("diff_description", "")).strip(),
        str(protocol.get("retry_of_run_id") or "") or None,
    )


def _is_valid_reproduction(
    orig: dict[str, Any] | None,
    *,
    proto_hash: str,
    reproduces_id: str | None,
    reason: str,
) -> bool:
    if not (reproduces_id and reason and orig is not None):
        return False
    return (
        str(orig["state"]) == RunState.COMPLETED.value
        and str(orig["protocol_hash"]) == proto_hash
    )


def _decide_conflicts(
    *,
    has_active: bool,
    has_completed: bool,
    has_similar: bool,
    valid_repro: bool,
    has_diff: bool,
    fallback: CheckDecision = CheckDecision.PROCEED,
) -> CheckDecision:
    if has_active:
        return CheckDecision.DUPLICATE_ACTIVE
    if has_completed:
        return CheckDecision.REPRODUCE if valid_repro else CheckDecision.DUPLICATE_COMPLETED
    if has_similar and not has_diff and not valid_repro:
        return CheckDecision.SIMILAR_NEEDS_DIFF
    return fallback


def _check_registration_conflicts(
    *,
    orig: dict[str, Any] | None,
    orig_retry: dict[str, Any] | None,
    active: dict[str, Any] | None,
    completed: dict[str, Any] | None,
    similar: dict[str, Any] | None,
    proto_hash: str,
    reproduces_id: str | None,
    reason: str,
    diff_desc: str,
    retry_of: str | None,
) -> None:
    if reproduces_id:
        if orig is None:
            raise MemoryRefusal(RefusalCode.RUN_NOT_FOUND, detail=f"reproduces={reproduces_id}")
        bad_state = str(orig["state"]) != RunState.COMPLETED.value
        if bad_state or str(orig["protocol_hash"]) != proto_hash:
            raise MemoryRefusal(
                RefusalCode.PROTOCOL_INVALID,
                detail=f"reproduces={reproduces_id} must match a completed run",
            )
    if retry_of:
        if orig_retry is None:
            raise MemoryRefusal(RefusalCode.RUN_NOT_FOUND, detail=f"retry_of={retry_of}")
        if str(orig_retry["state"]) not in (RunState.FAILED.value, RunState.ABORTED.value):
            raise MemoryRefusal(
                RefusalCode.INVALID_TRANSITION,
                detail=f"retry_of={retry_of} must be failed or aborted",
            )
    valid_repro = _is_valid_reproduction(
        orig, proto_hash=proto_hash, reproduces_id=reproduces_id, reason=reason
    )
    decision = _decide_conflicts(
        has_active=active is not None,
        has_completed=completed is not None,
        has_similar=similar is not None,
        valid_repro=valid_repro,
        has_diff=bool(diff_desc),
    )
    if decision is CheckDecision.DUPLICATE_ACTIVE and active is not None:
        raise MemoryRefusal(
            RefusalCode.DUPLICATE_ACTIVE_RUN,
            detail=str(active["run_id"]),
            details={
                "existing_run_id": str(active["run_id"]),
                "executor": str(active["executor"]),
            },
        )
    if decision is CheckDecision.DUPLICATE_COMPLETED and completed is not None:
        raw_res = completed["result_json"]
        raise MemoryRefusal(
            RefusalCode.DUPLICATE_COMPLETED_RUN,
            detail=str(completed["run_id"]),
            details={
                "existing_run_id": str(completed["run_id"]),
                "result": json.loads(str(raw_res)) if raw_res else None,
            },
        )
    if decision is CheckDecision.SIMILAR_NEEDS_DIFF and similar is not None:
        raise MemoryRefusal(
            RefusalCode.SIMILAR_REQUIRES_DIFF,
            detail=str(similar["run_id"]),
            details={"similar_run_id": str(similar["run_id"])},
        )


def _card_snapshot(card: MemoryCardInput, verdict: str, sha: str) -> tuple[str, ...]:
    return (
        card.kind.value,
        verdict,
        card.evidence_class.value,
        card.evidence_scope.value,
        card.title,
        card.body,
        card.topic,
        card.source_path,
        card.locator,
        card.applicability,
        card.revision_trigger,
        sha,
    )


def _decide_card_import(
    existing: dict[str, Any] | None,
    card: MemoryCardInput,
    verdict: str,
    sha: str,
    now: str,
) -> dict[str, Any]:
    incoming = _card_snapshot(card, verdict, sha)
    fields = incoming[:-1]
    ver_params = (card.record_id, 1, verdict, card.body, card.source_path, card.locator, sha, now)
    if existing is None:
        return {
            "action": "insert",
            "version": 1,
            "record_params": (card.record_id, *fields, 1, now, now),
            "version_params": ver_params,
        }
    current = (
        str(existing["kind"]),
        str(existing["verdict"]),
        str(existing["evidence_class"]),
        str(existing.get("evidence_scope", EvidenceScope.UNSPECIFIED.value)),
        str(existing["title"]),
        str(existing["body"]),
        str(existing["topic"]),
        str(existing["source_path"]),
        str(existing["locator"]),
        str(existing["applicability"]),
        str(existing["revision_trigger"]),
        str(existing["source_sha256"]),
    )
    if current == incoming:
        return {"action": "noop", "version": int(existing["version"])}
    next_ver = int(existing["version"]) + 1
    return {
        "action": "update",
        "version": next_ver,
        "record_params": (*fields, next_ver, now, card.record_id),
        "version_params": (card.record_id, next_ver, *ver_params[2:]),
    }


def _new_gap_buckets() -> dict[str, dict[str, Any]]:
    return {
        entry["id"]: {
            "label": entry["label"],
            "synthetic": set(),
            "real": set(),
            "norm": set(),
            "literature": set(),
            "unclassified": set(),
            "questions": set(),
            "sources": set(),
        }
        for entry in TOPICS
    }


def _tally_record_into_bucket(
    bucket: dict[str, Any], rec: KnowledgeRecord, counted_paths: set[str]
) -> None:
    bucket["sources"].add(rec.source_path)
    counted_paths.add(rec.source_path)
    if rec.kind is RecordKind.QUESTION:
        bucket["questions"].add(rec.record_id)
        return
    if rec.verdict is not Verdict.VERIFIED:
        bucket["unclassified"].add(rec.source_path)
        return
    if rec.evidence_class is EvidenceClass.NORM:
        bucket["norm"].add(rec.source_path)
        return
    if rec.evidence_class not in (EvidenceClass.PROVEN_FACT, EvidenceClass.OBSERVATION):
        bucket["unclassified"].add(rec.source_path)
        return
    if rec.evidence_scope is EvidenceScope.SYNTHETIC:
        bucket["synthetic"].add(rec.source_path)
    elif rec.evidence_scope is EvidenceScope.REAL:
        bucket["real"].add(rec.source_path)
    elif rec.evidence_scope is EvidenceScope.LITERATURE:
        bucket["literature"].add(rec.source_path)
    else:
        bucket["unclassified"].add(rec.source_path)


def _build_gap_topics(buckets: dict[str, dict[str, Any]]) -> list[GapTopic]:
    topics: list[GapTopic] = []
    for topic_id, data in buckets.items():
        n_syn = len(data["synthetic"])
        n_real = len(data["real"])
        n_q = len(data["questions"])
        if n_syn > 0 and n_real == 0:
            priority, reason = 1, "есть синтетика, но нет проверки на реальных домах"
        elif n_q > 0:
            priority, reason = 2, "есть открытые исследовательские вопросы"
        else:
            priority, reason = 3, "поддерживающий охват"
        topics.append(
            GapTopic(
                topic=topic_id,
                label=str(data["label"]),
                synthetic_count=n_syn,
                real_count=n_real,
                norm_count=len(data["norm"]),
                literature_count=len(data["literature"]),
                unclassified_count=len(data["unclassified"]),
                open_questions=n_q,
                priority=priority,
                priority_reason=reason,
                sources=tuple(sorted(data["sources"])[:20]),
            )
        )
    topics.sort(key=lambda item: (item.priority, item.topic))
    return topics


def _is_primary_catalog_path(path: str, version: str) -> bool:
    if version != "disk":
        return False
    if path.startswith(("docs/tasks/", "docs/journal/", "docs/examples/")):
        return False
    if path.startswith(("docs/research/", "docs/gf")):
        return True
    return path.count("/") == 1 and path.startswith("docs/")


def _is_index_source(src_path: str) -> bool:
    return src_path in {
        "docs/README.md",
        "docs/research/README.md",
        "docs/papers.md",
        "docs/datasets.md",
    }


def _rrf(rank_idx: int | None, k: float = 25.0) -> float:
    return 1.0 / (k + rank_idx) if rank_idx is not None else 0.0


def _score_catalog_authority(
    *,
    path: str,
    version: str,
    title_text: str,
    lead_text: str,
    q_lemma_set: set[str],
    exp_set: set[str],
    idf: dict[str, float],
    idf_denom: float,
    index_link_score: float,
    card_bonus: float,
) -> float:
    if not _is_primary_catalog_path(path, version):
        return 0.0
    stem = path.rsplit("/", 1)[-1].removesuffix(".md").replace("-", " ").replace("_", " ")
    t_lemmas = set(lemmatize(f"{title_text} {stem}"))
    l_lemmas = set(lemmatize(lead_text[:650]))
    t_dir = sum(idf[t] for t in t_lemmas & q_lemma_set) / idf_denom
    l_dir = sum(idf[t] for t in l_lemmas & q_lemma_set) / idf_denom
    t_exp = len(t_lemmas & exp_set) / max(1, len(exp_set)) if exp_set else 0.0
    l_exp = len(l_lemmas & exp_set) / max(1, len(exp_set)) if exp_set else 0.0
    is_hub = path.endswith("/README.md") and path.count("/") <= 1
    hub_mult = 0.55 if is_hub else 1.0
    raw = (
        t_dir * 4.5
        + l_dir * 2.5
        + t_exp * 2.4
        + l_exp * 1.2
        + index_link_score * 2.2
        + card_bonus * 1.1
    )
    return raw * hub_mult


def _compute_idf_map(
    q_lemma_set: set[str], n_corpus: int, df: dict[str, int]
) -> tuple[dict[str, float], float]:
    ordered = sorted(q_lemma_set)
    idf = {
        tok: math.log((n_corpus + 1.0) / (df.get(tok, 0) + 1.0)) + 1.0
        for tok in ordered
    }
    return idf, sum(idf[tok] for tok in ordered) or 1.0


def _collect_direct_channels(
    svc: MemoryService,
    *,
    direct_expr: str,
    limit: int,
    q_lemma_set: set[str],
    idf: dict[str, float],
    idf_denom: float,
    signals: dict[str, Any],
) -> None:
    if not direct_expr:
        return
    for idx, row in enumerate(svc._query_fts(direct_expr, limit=max(limit * 24, 160))):
        sid = str(row["source_id"])
        signals["cand_sources"][sid] = row
        signals["title_score_by_sid"][sid] = max(0.0, float(-row["rank"]))
        signals["title_rank_by_sid"].setdefault(sid, idx)
    for idx, crow in enumerate(svc._query_chunks(direct_expr, limit=max(limit * 40, 240))):
        sid = str(crow["source_id"])
        signals["chunk_rank_by_sid"].setdefault(sid, idx)
        raw_rank = max(0.0, float(-crow["rank"]))
        c_lemmas = str(crow["lemmas"]).split()
        c_set = set(c_lemmas)
        idf_cov = sum(idf[t] for t in q_lemma_set & c_set) / idf_denom
        prox = compute_proximity_bonus(q_lemma_set, c_lemmas)
        h_set = set(lemmatize(str(crow["heading"])))
        h_cov = sum(idf[t] for t in q_lemma_set & h_set) / idf_denom
        c_score = raw_rank * 0.55 + idf_cov * 9.0 + h_cov * 5.0 + prox
        if c_score > signals["chunk_score_by_sid"].get(sid, -1.0):
            signals["chunk_score_by_sid"][sid] = c_score
            signals["best_chunk_by_sid"][sid] = crow
    for idx, lrow in enumerate(svc._query_links(direct_expr, limit=140)):
        tpath = str(lrow["target_path"])
        src_path = str(lrow["source_path"])
        signals["link_rank_by_path"].setdefault(tpath, idx)
        l_set = set(str(lrow["lemmas"]).split())
        l_cov = sum(idf[t] for t in q_lemma_set & l_set) / idf_denom
        l_score = max(0.0, float(-lrow["rank"])) * 0.65 + l_cov * 14.0
        if l_score > signals["link_score_by_path"].get(tpath, 0.0):
            signals["link_score_by_path"][tpath] = l_score
            signals["link_lemmas_by_path"][tpath] = l_set
        if _is_index_source(src_path):
            idx_bonus = l_cov * 2.5 + 0.4
            if idx_bonus > signals["index_link_by_path"].get(tpath, 0.0):
                signals["index_link_by_path"][tpath] = idx_bonus


def _collect_channel_signals(
    svc: MemoryService,
    *,
    direct_expr: str,
    expand_expr: str,
    limit: int,
    q_lemma_set: set[str],
    exp_set: set[str],
    idf: dict[str, float],
    idf_denom: float,
) -> dict[str, Any]:
    signals: dict[str, Any] = {
        "cand_sources": {},
        "best_chunk_by_sid": {},
        "chunk_score_by_sid": {},
        "chunk_rank_by_sid": {},
        "title_score_by_sid": {},
        "title_rank_by_sid": {},
        "link_score_by_path": {},
        "index_link_by_path": {},
        "link_rank_by_path": {},
        "link_lemmas_by_path": {},
        "concept_score_by_sid": {},
    }
    _collect_direct_channels(
        svc,
        direct_expr=direct_expr,
        limit=limit,
        q_lemma_set=q_lemma_set,
        idf=idf,
        idf_denom=idf_denom,
        signals=signals,
    )
    if expand_expr and exp_set:
        for crow in svc._query_chunks(expand_expr, limit=140):
            sid = str(crow["source_id"])
            c_set = set(str(crow["lemmas"]).split())
            e_cov = len(exp_set & c_set) / max(1, len(exp_set))
            e_score = max(0.0, float(-crow["rank"])) * 0.2 + e_cov * 3.0
            if e_score > signals["concept_score_by_sid"].get(sid, 0.0):
                signals["concept_score_by_sid"][sid] = e_score
                signals["best_chunk_by_sid"].setdefault(sid, crow)
    return signals


def _load_cards_for_query(
    svc: MemoryService, q_lemma_set: set[str], exp_set: set[str]
) -> tuple[dict[str, list[KnowledgeRecord]], set[str]]:
    svc._ensure_ledger()
    all_cards = svc.ledger_repo.list_records()
    cards_by_path: dict[str, list[KnowledgeRecord]] = {}
    card_paths: set[str] = set()
    for card in all_cards:
        cards_by_path.setdefault(card.source_path, []).append(card)
        c_lemmas = set(lemmatize(f"{card.title} {card.body}"))
        if (q_lemma_set | exp_set) & c_lemmas:
            card_paths.add(card.source_path)
    return cards_by_path, card_paths


def _fill_missing_sources(
    svc: MemoryService, signals: dict[str, Any], card_paths: set[str]
) -> None:
    cand_sources: dict[str, dict[str, Any]] = signals["cand_sources"]
    needed_paths = set(signals["link_score_by_path"]) | card_paths
    if needed_paths:
        for row in svc.index_repo.fetch_primary_sources_by_paths(needed_paths):
            cand_sources.setdefault(str(row["source_id"]), row)
    missing_sids = (
        set(signals["best_chunk_by_sid"]) | set(signals["concept_score_by_sid"])
    ) - set(cand_sources)
    if missing_sids:
        for row in svc.index_repo.fetch_sources_by_ids(missing_sids):
            cand_sources.setdefault(str(row["source_id"]), row)


def _rank_candidates_v2(
    *,
    query: str,
    q_lemmas: list[str],
    q_lemma_set: set[str],
    exp_set: set[str],
    idf: dict[str, float],
    idf_denom: float,
    signals: dict[str, Any],
    cards_by_path: dict[str, list[KnowledgeRecord]],
    limit: int,
) -> list[tuple[dict[str, Any], str, float, dict[str, Any]]]:
    cand_sources: dict[str, dict[str, Any]] = signals["cand_sources"]
    best_chunk_by_sid: dict[str, dict[str, Any]] = signals["best_chunk_by_sid"]
    max_chunk = max(signals["chunk_score_by_sid"].values(), default=0.0) or 1.0
    max_title = max(signals["title_score_by_sid"].values(), default=0.0) or 1.0
    max_link = max(signals["link_score_by_path"].values(), default=0.0) or 1.0
    max_concept = max(signals["concept_score_by_sid"].values(), default=0.0) or 1.0
    q_ngrams = char_ngrams(f"{query} {' '.join(q_lemmas)}")

    scored: dict[
        str, tuple[tuple[float, int, str, str], dict[str, Any], str, float, dict[str, Any]]
    ] = {}
    for sid, row in cand_sources.items():
        path = str(row["path"])
        version = str(row["version"])
        title_text = str(row["title"])
        chunk = best_chunk_by_sid.get(sid)
        snippet_src = str(chunk["body"]) if chunk is not None else str(row["body"])
        heading = str(chunk["heading"]) if chunk is not None else ""
        doc_lemmas = set(str(row["lemmas"]).split())
        if chunk is not None:
            doc_lemmas |= set(str(chunk["lemmas"]).split())
        if path in signals["link_lemmas_by_path"]:
            doc_lemmas |= signals["link_lemmas_by_path"][path]

        idf_cov = sum(idf[t] for t in q_lemma_set & doc_lemmas) / idf_denom
        t_lemmas = set(lemmatize(f"{title_text} {path}"))
        t_cov = sum(idf[t] for t in t_lemmas & q_lemma_set) / idf_denom
        cos_score = cosine_counter(
            q_ngrams, char_ngrams(f"{title_text} {heading} {snippet_src[:900]}")
        )
        c_norm = signals["chunk_score_by_sid"].get(sid, 0.0) / max_chunk
        tl_norm = signals["title_score_by_sid"].get(sid, 0.0) / max_title
        lnk_norm = signals["link_score_by_path"].get(path, 0.0) / max_link
        con_norm = signals["concept_score_by_sid"].get(sid, 0.0) / max_concept
        crd_score = _card_bonus(path, cards_by_path, q_lemma_set, exp_set)
        cat_score = _score_catalog_authority(
            path=path,
            version=version,
            title_text=title_text,
            lead_text=str(row["body"]),
            q_lemma_set=q_lemma_set,
            exp_set=exp_set,
            idf=idf,
            idf_denom=idf_denom,
            index_link_score=signals["index_link_by_path"].get(path, 0.0),
            card_bonus=crd_score,
        )
        rrf = (
            _rrf(signals["chunk_rank_by_sid"].get(sid)) * 6.0
            + _rrf(signals["title_rank_by_sid"].get(sid)) * 3.0
            + _rrf(signals["link_rank_by_path"].get(path)) * 4.5
        )
        prior = _canonical_prior(path, version)
        if path.endswith("/README.md") and path.count("/") == 1:
            prior *= 0.35
        total = (
            c_norm * 4.5
            + tl_norm * 1.4
            + t_cov * 3.0
            + lnk_norm * 2.8
            + con_norm * 1.8
            + crd_score * 0.9
            + cat_score * 1.25
            + idf_cov * 2.8
            + cos_score * 1.8
            + rrf
            + prior
        )
        is_not_primary = 0 if version == "disk" else 1
        sort_key = (-total, is_not_primary, path, sid)
        prev = scored.get(path)
        if prev is None or sort_key < prev[0]:
            diag_info = {
                "path": path,
                "version": version,
                "source_id": sid,
                "total": round(total, 4),
                "winning_heading": heading,
                "channels": {
                    "chunk": round(c_norm * 4.5, 4),
                    "title_lead": round(tl_norm * 1.4 + t_cov * 3.0, 4),
                    "catalog": round(cat_score * 1.25, 4),
                    "links": round(lnk_norm * 2.8, 4),
                    "concept": round(con_norm * 1.8, 4),
                    "card": round(crd_score * 0.9, 4),
                    "rrf": round(rrf, 4),
                    "idf_cov": round(idf_cov * 2.8, 4),
                    "ngram": round(cos_score * 1.8, 4),
                    "prior": round(prior, 4),
                },
            }
            scored[path] = (sort_key, row, snippet_src, total, diag_info)

    ordered = sorted(scored.values(), key=lambda item: item[0])
    return [(item[1], item[2], item[3], item[4]) for item in ordered[:limit]]


def _relevant_cards(cards: list[KnowledgeRecord], query: str) -> list[KnowledgeRecord]:
    """Отделяет условия разных опытов внутри общего отчёта."""
    if len(cards) < 2 or not query:
        return cards
    terms = set(lemmatize(query))
    concepts, _ = match_concepts(query)

    def relevance(card: KnowledgeRecord) -> tuple[int, int]:
        text = f"{card.title} {card.body}"
        ids, _ = match_concepts(text)
        common = len(set(concepts).intersection(ids))
        # Сохраняем вместе сравнение и строки опыта с тем же понятием.
        return (common, 0) if common else (0, len(terms.intersection(lemmatize(text))))

    scores = [relevance(c) for c in cards]
    best = max(scores)
    return [
        card for card, score in zip(cards, scores, strict=True)
        if score == best or card.kind is RecordKind.QUESTION
    ]


class MemoryService:
    """Фасад ядра: индекс (`research_memory.sqlite3`) и журнал (`research_runs.sqlite3`)."""

    def __init__(self, *, repo_root: Path, state_dir: Path | None = None) -> None:
        self.repo_root = Path(repo_root).resolve()
        self.state_dir = Path(state_dir) if state_dir is not None else default_state_dir()
        self.index_store = MemoryStore(
            self.state_dir / DB_FILENAME, db_error_code=RefusalCode.INDEX_UNREADABLE
        )
        self.ledger_store = MemoryStore(
            self.state_dir / LEDGER_FILENAME, db_error_code=RefusalCode.DB_ERROR
        )
        self.index_repo = IndexRepository(self.index_store)
        self.ledger_repo = LedgerRepository(self.ledger_store)

    def _ensure_ledger(self) -> None:
        self.ledger_store.initialize()

    def build_index(self) -> int:
        """Пересобирает ТОЛЬКО поисковый индекс, не трогая журнал попыток."""
        self.index_store.initialize()
        self._ensure_ledger()
        docs, chunks, links = self._collect_markdown_docs()
        self.index_repo.replace_sources(docs, utc_now(), chunks=chunks, links=links)
        self._import_memory_cards()
        return len(docs)

    def _import_memory_cards(self) -> int:
        cards_path = self.repo_root / "docs" / "research-memory" / "memory_cards.json"
        if not cards_path.is_file():
            return 0
        registry = load_memory_cards(cards_path)
        now = utc_now()
        for card in registry.cards:
            try:
                actual_sha = verify_card_citation(self.repo_root, card)
                verdict = card.verdict.value
            except MemoryRefusal:
                actual_sha = card.source_sha256
                verdict = Verdict.CANDIDATE.value
            self.ledger_repo.import_card_versioned(
                record_id=card.record_id,
                decide_fn=lambda existing, c=card, v=verdict, s=actual_sha: _decide_card_import(
                    existing, c, v, s, now
                ),
            )
        return len(registry.cards)

    def _collect_markdown_docs(
        self,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[tuple[str, str, str, str]]]:
        collected: list[dict[str, Any]] = []
        chunks: list[dict[str, Any]] = []
        links: list[tuple[str, str, str, str]] = []
        seen_hashes: set[str] = set()
        raw_items = [
            (rel, data, "disk" if is_primary else loc)
            for rel, data, loc, is_primary in collect_worktree_entries(self.repo_root)
            if rel.endswith(".md")
        ]
        for rel, data, loc in collect_branch_documents(self.repo_root):
            if rel.endswith(".md"):
                raw_items.append((rel, data, loc))
        for rel, raw, version in raw_items:
            digest = hashlib.sha256(raw).hexdigest()
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
            doc, doc_chunks, doc_links = self._pack_doc(rel, raw, digest, version)
            collected.append(doc)
            chunks.extend(doc_chunks)
            if version == "disk":
                links.extend(doc_links)
        return collected, chunks, links

    def _pack_doc(
        self, rel: str, raw: bytes, digest: str, version: str
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[tuple[str, str, str, str]]]:
        body = raw.decode("utf-8", errors="replace")
        title = extract_title(rel, body)
        headings = _extract_headings(body)
        topic = classify_topic(rel, body)
        conditions, outcome, limitations = extract_metadata(rel, body)
        # Чистые фактические леммы БЕЗ примешивания расширенных синонимов
        doc_lemmas = " ".join(lemmatize(f"{title} {headings} {body[:12_000]}"))
        sid_src = f"{version}:{rel}:{digest}".encode()
        source_id = hashlib.sha1(sid_src, usedforsecurity=False).hexdigest()[:12]
        ev = _evidence_for_path(rel)
        doc = {
            "row": (
                source_id, rel, digest, "markdown", title, topic, version,
                ev.value, conditions, outcome, limitations, body[:30_000],
                json.dumps([f"{version}:{rel}"], ensure_ascii=False), len(raw),
            ),
            "fts": (
                source_id, rel, f"{title} {headings}", topic, conditions, outcome,
                limitations, doc_lemmas, body[:24_000],
            ),
        }
        doc_chunks: list[dict[str, Any]] = []
        for idx, (heading, chunk_body) in enumerate(split_into_chunks(body)):
            chunk_id = f"{source_id}:{idx}"
            c_lemmas = " ".join(lemmatize(f"{heading} {chunk_body}"))
            doc_chunks.append({
                "row": (chunk_id, source_id, rel, version, idx, heading, chunk_body),
                "fts": (chunk_id, source_id, rel, heading, c_lemmas, chunk_body),
            })
        doc_links = [
            (target_path, rel, desc, " ".join(lemmatize(desc)))
            for target_path, desc in extract_incoming_links(rel, body)
        ]
        return doc, doc_chunks, doc_links

    @staticmethod
    def _run_index_query(fn: Any, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        try:
            return fn(match_expr, limit=limit)
        except Exception as exc:
            if is_database_error(exc):
                raise MemoryRefusal(RefusalCode.INDEX_UNREADABLE, detail=str(exc)) from exc
            raise

    def _query_fts(self, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        return self._run_index_query(self.index_repo.query_fts, match_expr, limit=limit)

    def _query_chunks(self, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        return self._run_index_query(self.index_repo.query_chunks_fts, match_expr, limit=limit)

    def _query_links(self, match_expr: str, *, limit: int) -> list[dict[str, Any]]:
        return self._run_index_query(self.index_repo.query_links_fts, match_expr, limit=limit)

    def _search_lexical(self, q_tokens: list[str], limit: int) -> list[SearchHit]:
        match_expr = _fts_query(q_tokens)
        if not match_expr:
            return []
        rows = self._query_fts(match_expr, limit=max(limit * 8, 60))
        seen: set[str] = set()
        hits: list[SearchHit] = []
        for row in rows:
            path = str(row["path"])
            if path in seen:
                continue
            seen.add(path)
            hits.append(self._row_to_hit(row, float(-row["rank"]), set(q_tokens)))
            if len(hits) >= limit:
                break
        return hits

    def _rank_v2(
        self, query: str, *, limit: int
    ) -> tuple[list[str], list[str], list[tuple[SearchHit, dict[str, Any]]]]:
        q_tokens = tokenize(query)
        q_lemmas = lemmatize(query)
        num_tokens = normalize_query_numbers(q_lemmas)
        concept_ids, expanded_terms = match_concepts(query)
        q_lemma_set = set(q_lemmas) | set(num_tokens)
        exp_set = set(expanded_terms) - q_lemma_set
        n_corpus = max(1, self.index_repo.count_sources())
        df = self.index_repo.get_lemma_doc_freqs(q_lemma_set)
        idf, idf_denom = _compute_idf_map(q_lemma_set, n_corpus, df)

        direct_expr = _fts_query(list(dict.fromkeys(q_tokens + q_lemmas + num_tokens)))
        expand_expr = _fts_query(list(dict.fromkeys(expanded_terms[:20])))
        signals = _collect_channel_signals(
            self,
            direct_expr=direct_expr,
            expand_expr=expand_expr,
            limit=limit,
            q_lemma_set=q_lemma_set,
            exp_set=exp_set,
            idf=idf,
            idf_denom=idf_denom,
        )
        cards_by_path, card_paths = _load_cards_for_query(self, q_lemma_set, exp_set)
        _fill_missing_sources(self, signals, card_paths)
        winners = _rank_candidates_v2(
            query=query,
            q_lemmas=q_lemmas,
            q_lemma_set=q_lemma_set,
            exp_set=exp_set,
            idf=idf,
            idf_denom=idf_denom,
            signals=signals,
            cards_by_path=cards_by_path,
            limit=limit,
        )
        q_tok_set = set(q_tokens + q_lemmas + num_tokens)
        # SearchHit и сниппет строим ТОЛЬКО после отбора и дедупликации top-limit
        top = [
            (self._row_to_hit(row, total, q_tok_set, snippet_override=snippet_src), diag_info)
            for row, snippet_src, total, diag_info in winners
        ]
        return concept_ids, expanded_terms, top

    def _history_module(self) -> Any | None:
        if not (self.state_dir / "history.sqlite3").is_file():
            return None
        try:
            import importlib

            return importlib.import_module("research_memory.history")
        except ImportError as exc:
            raise MemoryRefusal(
                RefusalCode.INDEX_UNREADABLE,
                detail=(
                    "модуль research_memory.history недоступен при наличии history.sqlite3;"
                    f" пересоберите архив или проверьте установку: {exc}"
                ),
            ) from exc

    @staticmethod
    def _call_history(fn: Any) -> Any:
        try:
            return fn()
        except Exception as exc:
            if is_database_error(exc):
                raise MemoryRefusal(
                    RefusalCode.INDEX_UNREADABLE,
                    detail=(
                        "архив истории повреждён (history.sqlite3); сначала сохраните"
                        " повреждённый файл отдельно, затем пересоберите архив:"
                        " python3 -m research_memory.history import --state-dir <каталог>:"
                        f" {exc}"
                    ),
                ) from exc
            raise

    def _search_history_safe(self, query: str, *, limit: int) -> list[SearchHit]:
        mod = self._history_module()
        if mod is None or not hasattr(mod, "search_history"):
            return []
        return list(
            self._call_history(lambda: mod.search_history(self.state_dir, query, limit=limit))
        )

    def _reviewed_hits(self, query: str, hits: list[SearchHit]) -> list[SearchHit]:
        _, registry = read_release(self.repo_root)
        if not registry:
            return hits
        sources = self.index_repo.fetch_sources_by_ids({h.source_id for h in hits})
        hashes = {row["source_id"]: str(row["sha256"]) for row in sources}
        return [
            attach_findings(
                self.repo_root, hit, query, hashes.get(hit.source_id, ""),
                registry.get(hit.path, [])
            )
            for hit in hits
        ]

    def _review_version(self) -> str:
        digest, _ = read_release(self.repo_root)
        version = self.index_repo.get_index_version()
        if not digest:
            return version
        return hashlib.sha256((version + digest).encode()).hexdigest()

    def search(self, query: str, *, limit: int = 5, mode: str = "hybrid") -> list[SearchHit]:
        if mode == "history":
            return self._search_history_safe(query, limit=limit)
        self.index_store.ensure_readable(require_chunks=(mode != "lexical"))
        if mode == "lexical":
            return self._search_lexical(tokenize(query), limit)
        _concepts, _exp, top = self._rank_v2(query, limit=limit)
        primary = self._attach_cards([hit for hit, _diag in top], query=query)
        primary = self._reviewed_hits(query, primary)
        if len(primary) < limit:
            seen_paths = {h.path for h in primary}
            for item in self._search_history_safe(query, limit=limit):
                if item.path in seen_paths:
                    continue
                seen_paths.add(item.path)
                primary.append(item)
                if len(primary) >= limit:
                    break
        return primary

    def diagnose_search(self, query: str, *, limit: int = 5) -> dict[str, Any]:
        self.index_store.ensure_readable(require_chunks=True)
        concepts, expanded, top = self._rank_v2(query, limit=limit)
        return {
            "query": query,
            "query_lemmas": lemmatize(query),
            "concepts": concepts,
            "expanded_terms": expanded,
            "hits": [diag for _hit, diag in top],
        }

    def _row_to_hit(
        self,
        row: dict[str, Any],
        score: float,
        q_tokens: set[str],
        *,
        snippet_override: str = "",
    ) -> SearchHit:
        src_text = snippet_override or str(row["body"])
        return SearchHit(
            source_id=str(row["source_id"]),
            path=str(row["path"]),
            title=str(row["title"]),
            topic=str(row["topic"]),
            score=round(score, 4),
            evidence_class=EvidenceClass(str(row["evidence_class"])),
            conditions=str(row["conditions"]),
            outcome=str(row["outcome"]),
            limitations=str(row["limitations"]),
            snippet=_snippet_from_body(src_text, q_tokens),
        )

    def _attach_cards(self, hits: list[SearchHit], *, query: str = "") -> list[SearchHit]:
        self._ensure_ledger()
        cards = self.ledger_repo.list_records_by_paths({h.path for h in hits})
        if not cards:
            return hits
        card_shas = self.ledger_repo.list_record_latest_shas({c.record_id for c in cards})
        hit_shas = {
            row["source_id"]: str(row["sha256"])
            for row in self.index_repo.fetch_sources_by_ids({h.source_id for h in hits})
        }
        by_path: dict[str, list[KnowledgeRecord]] = {}
        for card in cards:
            by_path.setdefault(card.source_path, []).append(card)
        enriched: list[SearchHit] = []
        for hit in hits:
            hit_sha = hit_shas.get(hit.source_id, "")
            linked = [
                c
                for c in by_path.get(hit.path, [])
                if not card_shas.get(c.record_id) or card_shas[c.record_id] == hit_sha
            ]
            linked = _relevant_cards(linked, query)
            if not linked:
                enriched.append(hit)
                continue
            non_q = [c for c in linked if c.kind is not RecordKind.QUESTION]
            verified_cards = [c for c in non_q if c.verdict is Verdict.VERIFIED]
            c_out_parts = list(
                dict.fromkeys(
                    f"[{c.verdict.value}] {c.title}: {c.body}" for c in non_q
                )
            )
            c_out = " | ".join(c_out_parts)
            questions = tuple(
                dict.fromkeys(c.title for c in linked if c.kind is RecordKind.QUESTION)
            )
            cond = hit.conditions
            lims = hit.limitations
            if verified_cards:
                combined = c_out[:600]
                cond_parts = [
                    card.applicability.strip()
                    for card in verified_cards
                    if card.applicability.strip()
                ]
                cond = " | ".join(dict.fromkeys(cond_parts))[:400]
                lim_parts = ["Только для указанных условий"]
                for card in verified_cards:
                    if card.revision_trigger.strip():
                        lim_parts.append(f"Пересмотр: {card.revision_trigger.strip()}")
                lims = " | ".join(dict.fromkeys(lim_parts))[:400]
            else:
                outcome_parts = list(
                    dict.fromkeys(p for p in (c_out, hit.outcome) if p)
                )
                combined = " | ".join(outcome_parts)[:600]
            enriched.append(
                hit.model_copy(
                    update={
                        "conditions": cond,
                        "outcome": combined,
                        "limitations": lims,
                        "related_ids": tuple(c.record_id for c in linked),
                        "open_questions": questions,
                    }
                )
            )
        return enriched

    def get_source(self, source_id: str) -> dict[str, Any]:
        ref = parse_source_ref(source_id)
        if ref.kind is SourceKind.HISTORY:
            mod = self._history_module()
            if mod is not None and hasattr(mod, "get_history_source"):
                return dict(
                    self._call_history(lambda: mod.get_history_source(self.state_dir, source_id))
                )
            raise MemoryRefusal(RefusalCode.RECORD_NOT_FOUND, detail=source_id)
        self.index_store.ensure_readable()
        row = self.index_repo.get_source(ref.item_id)
        if row is None:
            raise MemoryRefusal(RefusalCode.RECORD_NOT_FOUND, detail=source_id)
        return row

    def _render_context_from_hits(
        self,
        query: str,
        raw_hits: list[SearchHit],
        *,
        limit: int,
        exclude_paths: set[str] | None = None,
    ) -> tuple[str, list[SearchHit]]:
        primary_hits: list[SearchHit] = []
        history_hits: list[SearchHit] = []
        for hit in raw_hits[:limit]:
            if parse_source_ref(hit.source_id).kind is SourceKind.HISTORY:
                history_hits.append(hit)
            else:
                primary_hits.append(hit)
        lines = [CONTEXT_HEADER]
        if not primary_hits:
            lines.append("Совпадений в индексе не найдено.")
        for idx, hit in enumerate(primary_hits, 1):
            lines.append(
                f"{idx}. `{hit.path}` — {hit.title} (оценка={hit.score}, тема={hit.topic})"
            )
            if hit.related_ids:
                lines.append(f"   Карточки: {', '.join(hit.related_ids)}")
            if hit.conditions:
                lines.append(f"   Условия: {hit.conditions}")
            if hit.outcome:
                lines.append(f"   Исход: {hit.outcome}")
            if hit.limitations:
                lines.append(f"   Ограничения: {hit.limitations}")
            if hit.open_questions:
                lines.append(f"   Открытые вопросы: {'; '.join(hit.open_questions)}")
        self._append_related_records(lines, query, primary_hits)
        self._append_related_runs(lines, query, primary_hits)
        shown_consolidated = self._append_consolidated_addendum(
            lines, query, primary_hits, exclude_paths=exclude_paths
        )
        shown_history = self._append_history_addendum(
            lines,
            query,
            [*primary_hits, *shown_consolidated],
            history_hits,
            exclude_paths=exclude_paths,
        )
        lines.append(CONTEXT_FOOTER)
        return "\n".join(lines), [*shown_consolidated, *shown_history]

    def _select_unique_addendum_items(
        self,
        items: list[SearchHit],
        primary_hits: list[SearchHit],
        exclude_paths: set[str] | None,
        *,
        limit: int = 3,
    ) -> list[SearchHit]:
        seen_paths = {h.path for h in primary_hits} | set(exclude_paths or ())
        extras: list[SearchHit] = []
        for item in items:
            if item.path in seen_paths:
                continue
            seen_paths.add(item.path)
            extras.append(item)
            if len(extras) >= limit:
                break
        return extras

    def _handle_consolidated_error(self, lines: list[str], exc: Exception) -> None:
        if is_database_error(exc):
            lines.append(
                "Сводка кандидатов повреждена — пересоберите consolidated.sqlite3; "
                "используется fallback в архив истории."
            )
            return
        if isinstance(exc, MemoryRefusal):
            from research_memory.verification import VerificationLedgerRefusal

            if isinstance(exc, VerificationLedgerRefusal):
                raise exc
            if exc.code in (RefusalCode.PRECHECK_STALE, RefusalCode.INDEX_UNREADABLE):
                reason = "устарела" if exc.code is RefusalCode.PRECHECK_STALE else "повреждена"
                lines.append(
                    f"Сводка кандидатов {reason} — пересоберите consolidated.sqlite3; "
                    "используется fallback в архив истории."
                )
            return
        raise exc

    def _append_consolidated_addendum(
        self,
        lines: list[str],
        query: str,
        primary_hits: list[SearchHit],
        exclude_paths: set[str] | None = None,
    ) -> list[SearchHit]:
        if not (self.state_dir / "consolidated.sqlite3").is_file():
            return []
        from research_memory.consolidate import search_consolidated

        excluded = set(exclude_paths or ())
        fetch_lim = max(12, 3 * (len(primary_hits) + len(excluded) + 2))
        try:
            raw_items = search_consolidated(self.state_dir, query, limit=fetch_lim)
        except Exception as exc:
            self._handle_consolidated_error(lines, exc)
            return []
        extras = self._select_unique_addendum_items(raw_items, primary_hits, exclude_paths)
        if not extras:
            return []
        lines.append("Сводка кандидатов (кандидаты, требуют проверки):")
        for item in extras:
            lines.append(f"- `{item.source_id}` [candidate] {item.path} — {item.title}")
            snippet = " ".join(item.snippet.split())[:220]
            if snippet:
                lines.append(f"  {snippet}")
        return extras

    def _check_verification_ledger(self) -> set[tuple[str, str]]:
        from research_memory.verification import resolve_superseded_refs

        return resolve_superseded_refs(self.state_dir)

    def render_context(
        self, query: str, *, limit: int = 5, exclude_paths: set[str] | None = None
    ) -> str:
        self._check_verification_ledger()
        raw_hits = self.search(query, limit=limit + len(exclude_paths or ()))
        if exclude_paths:
            raw_hits = [h for h in raw_hits if h.path not in exclude_paths]
        ctx, _shown = self._render_context_from_hits(
            query, raw_hits, limit=limit, exclude_paths=exclude_paths
        )
        return ctx

    def _append_history_addendum(
        self,
        lines: list[str],
        query: str,
        primary_hits: list[SearchHit],
        history_hits: list[SearchHit],
        *,
        exclude_paths: set[str] | None = None,
    ) -> list[SearchHit]:
        if not (self.state_dir / "history.sqlite3").is_file():
            return []
        excluded = set(exclude_paths or ())
        source_items = (
            history_hits
            if history_hits
            else self._search_history_safe(query, limit=3 + len(excluded))
        )
        extras = self._select_unique_addendum_items(source_items, primary_hits, exclude_paths)
        if not extras:
            return []
        lines.append("Дополнение из архива истории (кандидаты, требуют проверки):")
        for item in extras:
            lines.append(f"- `{item.source_id}` {item.path} — {item.title}")
        return extras

    def _append_related_records(
        self, lines: list[str], query: str, hits: list[SearchHit]
    ) -> None:
        self._ensure_ledger()
        q_lemmas = set(lemmatize(query))
        seen_ids = {cid for hit in hits for cid in hit.related_ids}
        matched = [
            rec
            for rec in self.ledger_repo.list_records()
            if rec.record_id not in seen_ids
            and bool(q_lemmas & set(lemmatize(f"{rec.title} {rec.body}")))
        ][:5]
        if not matched:
            return
        lines.append("Связанные записи и черновики:")
        for rec in matched:
            lines.append(
                f"- `{rec.record_id}` [{rec.verdict.value}] {rec.title}"
                f" ({rec.source_path}@{rec.locator})"
            )
            lines.append(f"  {rec.body[:180]}")

    def _append_related_runs(
        self, lines: list[str], query: str, hits: list[SearchHit]
    ) -> None:
        q_lemmas = set(lemmatize(query))
        card_ids = {cid for hit in hits for cid in hit.related_ids}
        related = [
            run
            for run in self.list_runs()
            if (run.hypothesis_id and run.hypothesis_id in card_ids)
            or bool(q_lemmas & set(lemmatize(f"{run.question} {run.method}")))
        ][:3]
        if related:
            lines.append("Связанные попытки в журнале:")
            for run in related:
                lines.append(f"- `{run.run_id}` [{run.state.value}] {run.method}: {run.question}")
                if run.result:
                    concl = str(run.result.get("conclusion", ""))[:140]
                    meas = json.dumps(run.result.get("measurements", {}), ensure_ascii=False)[:140]
                    lines.append(f"  Вывод: {concl} | Измерения: {meas}")
                    lims = "; ".join(str(x) for x in run.result.get("limitations", []))[:120]
                    dead = "; ".join(str(x) for x in run.result.get("dead_ends", []))[:120]
                    nxt = str(run.result.get("next_question", ""))[:120]
                    lines.append(f"  Ограничения: {lims} | Тупик: {dead} | Далее: {nxt}")
                elif run.failure_reason:
                    lines.append(f"  Причина отказа: {run.failure_reason[:160]}")

    def add_record(
        self,
        *,
        kind: RecordKind | str,
        title: str,
        body: str,
        source_path: str,
        locator: str,
        applicability: str,
        revision_trigger: str,
        evidence_class: EvidenceClass | str = EvidenceClass.CANDIDATE,
        evidence_scope: EvidenceScope | str = EvidenceScope.UNSPECIFIED,
        topic: str = "",
    ) -> KnowledgeRecord:
        self._ensure_ledger()
        kind_enum = RecordKind(str(kind))
        ev_class = EvidenceClass(str(evidence_class))
        ev_scope = EvidenceScope(str(evidence_scope))
        now = utc_now()
        record_id = f"{kind_enum.value}-{uuid.uuid4().hex[:8]}"
        resolved_topic = topic or classify_topic(source_path, f"{title} {body}")
        src_sha = self._file_sha256(source_path)
        self.ledger_repo.insert_record_with_version(
            (
                record_id, kind_enum.value, Verdict.CANDIDATE.value, ev_class.value,
                ev_scope.value, title, body, resolved_topic, source_path, locator,
                applicability, revision_trigger, 1, now, now,
            ),
            (record_id, 1, Verdict.CANDIDATE.value, body, source_path, locator, src_sha, now),
        )
        return self.get_record(record_id)

    def _file_sha256(self, rel_path: str) -> str:
        target = self.repo_root / rel_path
        if not target.is_file():
            return ""
        return hashlib.sha256(target.read_bytes()).hexdigest()

    def get_record(self, record_id: str) -> KnowledgeRecord:
        self._ensure_ledger()
        record = self.ledger_repo.get_record(record_id)
        if record is None:
            raise MemoryRefusal(RefusalCode.RECORD_NOT_FOUND, detail=record_id)
        return record

    def add_link(
        self, *, src_id: str, dst_id: str, link_kind: LinkKind, note: str = ""
    ) -> LinkEntry:
        self._ensure_ledger()
        link_id = f"lnk-{uuid.uuid4().hex[:8]}"
        now = utc_now()
        self.ledger_repo.insert_link((link_id, src_id, dst_id, link_kind.value, note, now))
        return LinkEntry(
            link_id=link_id,
            src_id=src_id,
            dst_id=dst_id,
            link_kind=link_kind,
            note=note,
            created_at=now,
        )

    def get_links(self, entity_id: str) -> list[LinkEntry]:
        self._ensure_ledger()
        return self.ledger_repo.list_links(entity_id)

    def verify_citation(
        self, *, record_id: str, source_path: str, quote: str, locator: str
    ) -> CitationCheck:
        self._ensure_ledger()
        record = self.get_record(record_id)
        expected_sha = self.ledger_repo.list_record_latest_shas({record_id}).get(record_id, "")
        citation_id = f"cit-{uuid.uuid4().hex[:8]}"
        now = utc_now()
        try:
            sha = verify_source_citation(
                repo_root=self.repo_root,
                record_id=record_id,
                source_path=source_path,
                locator=locator,
                quote=quote,
                expected_sha256=expected_sha,
                require_sha256=True,
            )
        except MemoryRefusal as exc:
            if exc.code is RefusalCode.CITATION_NOT_FOUND:
                self.ledger_repo.insert_citation(
                    (citation_id, record_id, source_path, locator, quote, "", 0, now)
                )
            raise
        if record.source_path != source_path or record.locator != locator:
            raise MemoryRefusal(
                RefusalCode.EXTERNAL_UNVERIFIED,
                detail=f"{record_id}: ожидались {record.source_path}@{record.locator}",
            )
        self.ledger_repo.insert_citation(
            (citation_id, record_id, source_path, locator, quote, sha, 1, now)
        )
        return CitationCheck(
            citation_id=citation_id,
            record_id=record_id,
            source_path=source_path,
            locator=locator,
            quote=quote,
            source_sha256=sha,
            verified=True,
            checked_at=now,
        )

    def _decide_precheck_status(
        self,
        *,
        has_hits: bool,
        proto_hash: str,
        protocol: dict[str, Any] | None,
    ) -> CheckDecision:
        base = CheckDecision.PROCEED if has_hits else CheckDecision.EMPTY_CONTEXT
        if not proto_hash or protocol is None:
            return base
        runs = self.ledger_repo.list_runs()
        reproduces_id, reason, diff_desc, _retry = _proto_flags(protocol)
        method = str(protocol.get("method", ""))
        question = str(protocol.get("question", ""))
        orig_rec = next((r for r in runs if reproduces_id and r.run_id == reproduces_id), None)
        orig_dict = (
            {
                "run_id": orig_rec.run_id,
                "state": orig_rec.state.value,
                "protocol_hash": orig_rec.protocol_hash,
            }
            if orig_rec is not None
            else None
        )
        valid_repro = _is_valid_reproduction(
            orig_dict, proto_hash=proto_hash, reproduces_id=reproduces_id, reason=reason
        )
        return _decide_conflicts(
            has_active=any(
                r.protocol_hash == proto_hash and r.state is RunState.RUNNING for r in runs
            ),
            has_completed=any(
                r.protocol_hash == proto_hash and r.state is RunState.COMPLETED for r in runs
            ),
            has_similar=any(
                r.method == method and r.question == question and r.protocol_hash != proto_hash
                for r in runs
            ),
            valid_repro=valid_repro,
            has_diff=bool(diff_desc),
            fallback=base,
        )

    def precheck(
        self,
        *,
        query: str,
        protocol: dict[str, Any] | None = None,
        executor: str = "local-executor",
        worktree: str = "",
        limit: int = 5,
        exclude_paths: set[str] | None = None,
    ) -> PrecheckRecord:
        self._ensure_ledger()
        proto_hash = _protocol_hash(_validate_protocol(protocol)) if protocol is not None else ""
        check_id = f"chk-{uuid.uuid4().hex[:10]}"
        now = utc_now()
        try:
            self._check_verification_ledger()
            raw_hits = self.search(query, limit=limit + len(exclude_paths or ()), mode="hybrid")
            if exclude_paths:
                raw_hits = [h for h in raw_hits if h.path not in exclude_paths]
            hits = raw_hits[:limit]
            index_ver = self._review_version()
            ctx, shown_history = self._render_context_from_hits(
                query, hits, limit=limit, exclude_paths=exclude_paths
            )
        except MemoryRefusal as exc:
            self.ledger_repo.insert_precheck(
                (
                    check_id, query, proto_hash, "", "[]", "[]",
                    f"ОТКАЗ [{exc.code.value}]: {exc.message}",
                    CheckDecision.BLOCKED_INDEX.value, executor, worktree, now,
                )
            )
            raise
        all_shown = (*hits, *shown_history)
        matched_ids = tuple(dict.fromkeys(h.source_id for h in all_shown))
        matched_paths = tuple(dict.fromkeys(h.path for h in all_shown))
        decision = self._decide_precheck_status(
            has_hits=bool(hits), proto_hash=proto_hash, protocol=protocol
        )
        if not hits:
            ctx = f"{ctx}\nПустая выдача не доказывает новизну."
        self.ledger_repo.insert_precheck(
            (
                check_id, query, proto_hash, index_ver,
                json.dumps(list(matched_ids), ensure_ascii=False),
                json.dumps(list(matched_paths), ensure_ascii=False),
                ctx, decision.value, executor, worktree, now,
            )
        )
        return self.get_precheck(check_id)

    def get_precheck(self, check_id: str) -> PrecheckRecord:
        self._ensure_ledger()
        item = self.ledger_repo.get_precheck(check_id)
        if item is None:
            raise MemoryRefusal(RefusalCode.PRECHECK_REQUIRED, detail=check_id)
        return item

    def list_prechecks(self, *, limit: int = 50) -> list[PrecheckRecord]:
        self._ensure_ledger()
        return self.ledger_repo.list_prechecks(limit=limit)

    def validate_precheck(self, check_id: str, *, protocol_hash: str) -> PrecheckRecord:
        if not check_id:
            raise MemoryRefusal(RefusalCode.PRECHECK_REQUIRED, detail="empty check_id")
        record = self.get_precheck(check_id)
        if record.decision is CheckDecision.BLOCKED_INDEX:
            raise MemoryRefusal(RefusalCode.INDEX_UNREADABLE, detail=check_id)
        self.index_store.ensure_readable(require_chunks=True)
        current_ver = self._review_version()
        if record.protocol_hash != protocol_hash:
            raise MemoryRefusal(
                RefusalCode.PRECHECK_STALE,
                detail=f"{check_id}: изменился протокол",
            )
        if record.index_version != current_ver:
            raise MemoryRefusal(
                RefusalCode.PRECHECK_STALE,
                detail=f"{check_id}: обновился индекс",
            )
        return record

    def record_review(
        self,
        *,
        title: str,
        body: str,
        source_path: str,
        locator: str = "line:1",
        quote: str = "",
        applicability: str = "unspecified",
        revision_trigger: str = "обновление источника",
        limitations: str = "",
        topic: str = "",
        evidence_scope: EvidenceScope | str = EvidenceScope.LITERATURE,
        check_id: str = "",
    ) -> KnowledgeRecord:
        self._ensure_ledger()
        self.validate_precheck(check_id, protocol_hash="")
        actual_sha = verify_source_citation(
            repo_root=self.repo_root,
            record_id=title[:40],
            source_path=source_path,
            locator=locator,
            quote=quote,
            strict_line=True,
        )
        full_trigger = (
            f"{revision_trigger}; ограничения: {limitations}"
            if limitations.strip()
            else revision_trigger
        )
        ev_scope = EvidenceScope(str(evidence_scope))
        resolved_topic = topic or classify_topic(source_path, f"{title} {body}")
        now = utc_now()
        record_id = f"{RecordKind.SOURCE.value}-{uuid.uuid4().hex[:8]}"
        citation_id = f"cit-{uuid.uuid4().hex[:8]}"
        link_id = f"lnk-{uuid.uuid4().hex[:8]}"
        self.ledger_repo.insert_review_atomic(
            record_row=(
                record_id, RecordKind.SOURCE.value, Verdict.CANDIDATE.value,
                EvidenceClass.CANDIDATE.value, ev_scope.value,
                title, body, resolved_topic, source_path, locator,
                applicability, full_trigger, 1, now, now,
            ),
            version_row=(
                record_id, 1, Verdict.CANDIDATE.value, body,
                source_path, locator, actual_sha, now,
            ),
            citation_row=(
                citation_id, record_id, source_path, locator, quote, actual_sha, 1, now,
            ),
            link_row=(
                link_id, record_id, check_id, LinkKind.DERIVED_FROM.value, "precheck", now,
            ),
        )
        return self.get_record(record_id)

    def register_run(
        self,
        *,
        protocol: dict[str, Any],
        executor: str,
        worktree: str,
        hypothesis_id: str | None = None,
        check_id: str | None = None,
    ) -> RunRecord:
        _validate_protocol(protocol)
        proto_hash = _protocol_hash(protocol)
        if check_id:
            self.validate_precheck(check_id, protocol_hash=proto_hash)
            effective_check_id = check_id
        else:
            effective_check_id = self.precheck(
                query=str(protocol["question"]),
                protocol=protocol,
                executor=executor,
                worktree=worktree,
            ).check_id
        self._ensure_ledger()
        reproduces_id, reason, diff_desc, retry_of = _proto_flags(protocol)
        now = utc_now()
        run_id = f"run-{uuid.uuid4().hex[:10]}"
        insert_row = (
            run_id, proto_hash, str(protocol["question"]), str(protocol["method"]),
            str(protocol["code_revision"]), str(protocol["dataset_split"]),
            str(protocol["weights"]),
            json.dumps(protocol["settings"], ensure_ascii=False, sort_keys=True),
            json.dumps(protocol["metrics"], ensure_ascii=False),
            json.dumps(protocol["budget"], ensure_ascii=False, sort_keys=True),
            int(protocol["seed"]), RunState.RUNNING.value, executor, worktree, diff_desc,
            reproduces_id, reason, retry_of, hypothesis_id, effective_check_id,
            None, "", None, now, now,
        )
        try:
            self.ledger_repo.register_run_atomic(
                checker=lambda orig, orig_retry, active, completed, similar: (
                    _check_registration_conflicts(
                        orig=orig,
                        orig_retry=orig_retry,
                        active=active,
                        completed=completed,
                        similar=similar,
                        proto_hash=proto_hash,
                        reproduces_id=reproduces_id,
                        reason=reason,
                        diff_desc=diff_desc,
                        retry_of=retry_of,
                    )
                ),
                insert_row=insert_row,
                proto_hash=proto_hash,
                method=str(protocol["method"]),
                question=str(protocol["question"]),
                reproduces_id=reproduces_id,
                retry_of=retry_of,
            )
        except Exception as exc:
            if is_integrity_error(exc):
                raise MemoryRefusal(RefusalCode.DB_ERROR, detail=str(exc)) from exc
            raise
        return self.get_run(run_id)

    def finish_run(self, *, run_id: str, result: dict[str, Any]) -> RunRecord:
        self._ensure_ledger()
        return advance_run(
            store=self.ledger_store,
            run_id=run_id,
            to_state=RunState.COMPLETED,
            actor=ActorRole.EXECUTOR,
            payload={"result": result},
        )

    def fail_run(
        self, *, run_id: str, reason: str, refusal_code: str | None = None
    ) -> RunRecord:
        self._ensure_ledger()
        return advance_run(
            store=self.ledger_store,
            run_id=run_id,
            to_state=RunState.FAILED,
            actor=ActorRole.EXECUTOR,
            payload={"reason": reason, "refusal_code": refusal_code},
        )

    def abort_run(self, *, run_id: str, reason: str) -> RunRecord:
        self._ensure_ledger()
        return advance_run(
            store=self.ledger_store,
            run_id=run_id,
            to_state=RunState.ABORTED,
            actor=ActorRole.EXECUTOR,
            payload={"reason": reason},
        )

    def get_run(self, run_id: str) -> RunRecord:
        self._ensure_ledger()
        run = self.ledger_repo.get_run(run_id)
        if run is None:
            raise MemoryRefusal(RefusalCode.RUN_NOT_FOUND, detail=run_id)
        return run

    def list_runs(self) -> list[RunRecord]:
        self._ensure_ledger()
        return self.ledger_repo.list_runs()

    def run_managed(
        self,
        *,
        question: str,
        method: str,
        command: list[str],
        dataset_split: str = "unspecified",
        seed: int = 0,
        executor: str = "",
        diff_description: str = "",
        reproduces_run_id: str = "",
        reason: str = "",
        retry_of_run_id: str = "",
        timeout_s: float = 300.0,
        check_id: str | None = None,
    ) -> tuple[int, RunRecord]:
        if not command:
            raise MemoryRefusal(RefusalCode.PROTOCOL_INVALID, detail="empty command")
        safe_cmd = [_redact_secrets(part) for part in command]
        resolved_executor = executor.strip() or "local-executor"
        protocol: dict[str, Any] = {
            "question": question,
            "method": method,
            "code_revision": _git_head(self.repo_root),
            "dataset_split": dataset_split,
            "weights": "auto",
            "settings": {"command": safe_cmd},
            "metrics": ["exit_code"],
            "budget": {"runs": 1},
            "seed": seed,
        }
        if diff_description:
            protocol["diff_description"] = diff_description
        if reproduces_run_id:
            protocol["reproduces_run_id"] = reproduces_run_id
        if reason:
            protocol["reason"] = reason
        if retry_of_run_id:
            protocol["retry_of_run_id"] = retry_of_run_id

        chk = (
            self.validate_precheck(check_id, protocol_hash=_protocol_hash(protocol))
            if check_id
            else self.precheck(
                query=question,
                protocol=protocol,
                executor=resolved_executor,
                worktree=str(self.repo_root),
            )
        )
        print(chk.context_text, flush=True)
        run = self.register_run(
            protocol=protocol,
            executor=resolved_executor,
            worktree=str(self.repo_root),
            check_id=chk.check_id,
        )
        return self._exec_managed(run.run_id, resolved_executor, command, timeout_s)

    def _exec_managed(
        self,
        run_id: str,
        executor: str,
        command: list[str],
        timeout_s: float,
    ) -> tuple[int, RunRecord]:
        try:
            proc = subprocess.run(  # noqa: S603
                command, cwd=self.repo_root, capture_output=True, text=True,
                check=False, timeout=timeout_s,
            )
        except subprocess.TimeoutExpired as exc:
            partial = _parse_safe_measurements(exc.stdout)
            partial_txt = (
                f" partial={json.dumps(partial, ensure_ascii=False)}" if partial else ""
            )
            reason = f"timeout after {timeout_s}s{partial_txt}"
            return 124, self.fail_run(run_id=run_id, reason=reason)
        except OSError as exc:
            reason = _redact_secrets(f"os_error: {type(exc).__name__}: {exc}")
            return 127, self.fail_run(
                run_id=run_id,
                reason=reason,
                refusal_code=RefusalCode.PROTOCOL_INVALID.value,
            )
        except KeyboardInterrupt:
            self.abort_run(run_id=run_id, reason="interrupted by KeyboardInterrupt")
            raise
        if proc.returncode == 0:
            measurements = _parse_safe_measurements(proc.stdout)
            has_metrics = bool(measurements)
            measurements["exit_code"] = 0
            conclusion = (
                "Команда завершилась (exit_code=0); получены измерения JSON."
                if has_metrics
                else "Команда завершилась (exit_code=0); научные метрики не переданы."
            )
            return 0, self.finish_run(
                run_id=run_id,
                result={
                    "executor": executor,
                    "measurements": measurements,
                    "conclusion": conclusion,
                    "limitations": ["автоматически собранный исход команды"],
                    "dead_ends": [],
                    "next_question": "Проверить содержательные метрики результата.",
                },
            )
        partial = _parse_safe_measurements(proc.stdout)
        partial_txt = (
            f" partial={json.dumps(partial, ensure_ascii=False)}" if partial else ""
        )
        err_tail = _redact_secrets((proc.stderr or proc.stdout).strip()[:400])
        reason = f"exit_code={proc.returncode}:{partial_txt} {err_tail or 'command failed'}"
        return proc.returncode, self.fail_run(run_id=run_id, reason=reason.strip())

    def gap_map(self) -> GapReport:
        self.index_store.ensure_readable()
        self._ensure_ledger()
        buckets = _new_gap_buckets()
        counted_paths: set[str] = set()
        for rec in self.ledger_repo.list_records():
            bucket = buckets.get(rec.topic) or buckets["architecture"]
            _tally_record_into_bucket(bucket, rec, counted_paths)
        for row in self.index_repo.iter_gap_sources():
            path = str(row["path"])
            if path in counted_paths:
                continue
            bucket = buckets.get(str(row["topic"])) or buckets["architecture"]
            bucket["sources"].add(path)
            if str(row["evidence_class"]) == EvidenceClass.NORM.value:
                bucket["norm"].add(path)
            else:
                bucket["unclassified"].add(path)
        return GapReport(generated_at=utc_now(), topics=tuple(_build_gap_topics(buckets)))
