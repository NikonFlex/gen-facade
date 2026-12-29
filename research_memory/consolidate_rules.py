"""Чистые детерминированные правила классификации и группировки консолидации (без SQL)."""

from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from research_memory.consolidate_models import (
    CONSOLIDATE_RULES_VERSION,
    CONSOLIDATED_SCHEMA_VERSION,
    CardExtraPayload,
    ConsolidatedCandidate,
    ConsolidationReport,
    ExperimentGroup,
    MaterialClass,
    RawHistoryCardRow,
)

_WS_RE = re.compile(r"\s+")
_TEMPLATE_MARKERS = (
    "> верх файла — из github",
    "поле=**состояние**",
    "поле=**доска**",
    "поле=**метки**",
    "локальный повтор:",
    "спек-интервью:",
    "ниже наше: скрипт эту часть не трогает",
)
_REGISTRY_NAMES = frozenset(
    {"index.md", "registry.json", "manifest.json", "memory_cards.json", "pilot.sha256"}
)
_EXCLUDED_PATH_PREFIXES = (
    "docs/agents/",
    "docs/shared/",
    "docs/examples/",
    "docs/research-memory/",
)
_EXCLUDED_EXACT_NAMES = frozenset({"why.md", "dev-plan.md", "plan.md"})
_NUMERIC_ONLY_RE = re.compile(r"^[\s|,;:.\-+−0-9%/=()\[\]]+$")


def is_non_research_path(path: str) -> bool:
    """Единый фильтр служебных правил и примеров для выдачи search/export."""
    norm = path.replace("\\", "/").lstrip("./")
    low = norm.lower()
    if low == "docs/readme.md" or any(low.startswith(p) for p in _EXCLUDED_PATH_PREFIXES):
        return True
    name = Path(low).name
    if name in _EXCLUDED_EXACT_NAMES:
        return True
    return name.startswith("clean-contour") and name.endswith(".md")


def normalize_fragment(text: str) -> str:
    return _WS_RE.sub(" ", text.strip().lower())


def compute_group_key(path: str, body: str, conditions: str) -> str:
    """Ключ дедупликации внутри одного пути при совпадении текста и контекста условий."""
    norm_body = normalize_fragment(body)
    norm_cond = normalize_fragment(conditions)
    seed = f"{path}\x00{norm_body}\x00{norm_cond}".encode()
    return hashlib.sha1(seed, usedforsecurity=False).hexdigest()


def compute_cand_id(group_key: str) -> str:
    return f"cc-{group_key[:14]}"


def compute_protocol_key(path: str, extra: CardExtraPayload) -> str:
    comp = extra.comparison_type.strip()
    if comp:
        return f"{path}::{comp}"
    return ""


def _is_registry_path(path: str) -> bool:
    name = Path(path).name.lower()
    return name in _REGISTRY_NAMES or "manifest" in name


def _is_template_text(body: str) -> bool:
    low = body.lower()
    return any(marker in low for marker in _TEMPLATE_MARKERS)


def classify_material_class(
    *, path: str, kind: str, body: str, extra: CardExtraPayload
) -> MaterialClass:
    """Отделяет служебные шаблоны, реестры и сырые данные от содержательных тезисов и опытов."""
    if _is_registry_path(path):
        return "registry"
    if _is_template_text(body):
        return "service_template"
    low_path = path.lower()
    if low_path.startswith("docs/tasks/"):
        return "task"
    if low_path.startswith("docs/journal/"):
        return "journal"
    if extra.comparison_type in ("budget_method", "json_budget"):
        return "substantive_experiment"
    if Path(low_path).suffix in (".json", ".csv", ".tsv"):
        return "raw_data"
    if kind == "experiment":
        return "substantive_experiment"
    stripped = body.strip()
    if stripped and _NUMERIC_ONLY_RE.match(stripped):
        return "numeric_row"
    return "substantive_claim"


def _parse_extra(extra_json: str) -> CardExtraPayload:
    if not extra_json or extra_json == "{}":
        return CardExtraPayload()
    try:
        parsed = json.loads(extra_json)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Повреждённый extra_json: {exc.msg}") from exc
    if not isinstance(parsed, dict):
        raise ValueError(f"extra_json должен быть объектом JSON, получено {type(parsed).__name__}")
    try:
        return CardExtraPayload.model_validate(parsed)
    except ValidationError as exc:
        raise ValueError(f"Неверная схема extra_json: {exc}") from exc


def select_verification_candidates(
    rows: list[dict[str, Any]], limit: int
) -> list[dict[str, Any]]:
    """Детерминированный round-robin по разным путям с приоритетом substantive_experiment."""
    if limit <= 0 or not rows:
        return []
    exp_by_path: dict[str, list[dict[str, Any]]] = defaultdict(list)
    claim_by_path: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        bucket = (
            exp_by_path if row["material_class"] == "substantive_experiment" else claim_by_path
        )
        bucket[str(row["path"])].append(row)

    selected: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for bucket in (exp_by_path, claim_by_path):
        paths = sorted(bucket)
        round_idx = 0
        while len(selected) < limit:
            progressed = False
            for path in paths:
                items = bucket[path]
                if round_idx < len(items):
                    item = items[round_idx]
                    cid = str(item["cand_id"])
                    if cid not in seen_ids:
                        seen_ids.add(cid)
                        selected.append(item)
                        progressed = True
                        if len(selected) >= limit:
                            break
            if not progressed:
                break
            round_idx += 1
    return selected


def _has_real_issues(issues_json: str) -> bool:
    return bool(issues_json and issues_json.strip() not in ("", "[]"))


def _short_summary(body: str, max_len: int = 360) -> str:
    compact = _WS_RE.sub(" ", body).strip()
    return compact[:max_len]


def consolidate_row_batch(
    rows: list[RawHistoryCardRow],
    groups: dict[str, dict[str, Any]],
) -> int:
    """Вливает порцию активных карточек в аккумулятор групп; возвращает число прочитанных строк."""
    count = 0
    for row in rows:
        count += 1
        extra = _parse_extra(row.extra_json)
        gkey = compute_group_key(row.path, row.body, row.conditions)
        entry = groups.get(gkey)
        if entry is None:
            mat_class = classify_material_class(
                path=row.path, kind=row.kind, body=row.body, extra=extra
            )
            groups[gkey] = {
                "group_key": gkey,
                "path": row.path,
                "topic": row.topic,
                "kind": row.kind,
                "verdict": row.verdict,
                "evidence_class": row.evidence_class,
                "material_class": mat_class,
                "title": row.title,
                "summary": _short_summary(row.body),
                "conditions": _short_summary(row.conditions, 240),
                "outcome": _short_summary(row.outcome, 240),
                "limitations": _short_summary(row.limitations, 240),
                "protocol_key": compute_protocol_key(row.path, extra),
                "budget": extra.budget,
                "is_current": row.is_current,
                "has_issues": _has_real_issues(row.issues_json),
                "issues_json": row.issues_json,
                "primary_card_id": row.card_id,
                "primary_sha256": row.sha256,
                "primary_locator": row.locator,
                "card_ids": [row.card_id],
            }
            continue
        entry["card_ids"].append(row.card_id)
        if row.is_current and not entry["is_current"]:
            entry["is_current"] = True
            entry["primary_card_id"] = row.card_id
            entry["primary_sha256"] = row.sha256
            entry["primary_locator"] = row.locator
            entry["verdict"] = row.verdict
        if _has_real_issues(row.issues_json) and not entry["has_issues"]:
            entry["has_issues"] = True
            entry["issues_json"] = row.issues_json
    return count


def finalize_candidates_and_groups(
    groups: dict[str, dict[str, Any]],
) -> tuple[list[ConsolidatedCandidate], list[ExperimentGroup]]:
    """Преобразует аккумулятор в детерминированные списки кандидатов и групп опытов."""
    candidates: list[ConsolidatedCandidate] = []
    proto_buckets: dict[str, list[ConsolidatedCandidate]] = defaultdict(list)
    for gkey in sorted(groups):
        e = groups[gkey]
        unique_ids = tuple(dict.fromkeys(e["card_ids"]))
        cand = ConsolidatedCandidate(
            cand_id=compute_cand_id(gkey),
            group_key=gkey,
            path=e["path"],
            topic=e["topic"],
            kind=e["kind"],
            verdict=e["verdict"],
            evidence_class=e["evidence_class"],
            material_class=e["material_class"],
            title=e["title"],
            summary=e["summary"],
            conditions=e["conditions"],
            outcome=e["outcome"],
            limitations=e["limitations"],
            protocol_key=e["protocol_key"],
            budget=e["budget"],
            is_current=bool(e["is_current"]),
            version_count=len(unique_ids),
            has_issues=bool(e["has_issues"]),
            issues_json=e["issues_json"],
            primary_card_id=e["primary_card_id"],
            primary_sha256=e["primary_sha256"],
            primary_locator=e["primary_locator"],
            card_ids=unique_ids,
        )
        candidates.append(cand)
        if cand.protocol_key:
            proto_buckets[cand.protocol_key].append(cand)

    exp_groups: list[ExperimentGroup] = []
    for pkey in sorted(proto_buckets):
        members = proto_buckets[pkey]
        if len(members) < 2:
            continue
        gid = f"eg-{hashlib.sha1(pkey.encode(), usedforsecurity=False).hexdigest()[:12]}"
        budgets = tuple(sorted({m.budget for m in members if m.budget}))
        exp_groups.append(
            ExperimentGroup(
                group_id=gid,
                path=members[0].path,
                protocol_key=pkey,
                title=f"{Path(members[0].path).stem}: {len(members)} измерений",
                budgets=budgets,
                cand_ids=tuple(m.cand_id for m in members),
                is_current=any(m.is_current for m in members),
            )
        )
    return candidates, exp_groups


def build_consolidation_report(
    *,
    source_history_rules_version: str,
    source_history_fingerprint: str,
    active_cards_seen: int,
    hidden_skipped_or_error: int,
    by_exclusion_reason: dict[str, int],
    candidates: list[ConsolidatedCandidate],
    exp_groups: list[ExperimentGroup],
    db_size_bytes: int,
) -> ConsolidationReport:
    """Строит воспроизводимую сводку покрытия и распределения кандидатов."""
    by_class: dict[str, int] = defaultdict(int)
    by_topic: dict[str, int] = defaultdict(int)
    by_kind: dict[str, int] = defaultdict(int)
    cur_cnt = 0
    review_cnt = 0
    for c in candidates:
        by_class[c.material_class] += 1
        by_topic[c.topic] += 1
        by_kind[c.kind] += 1
        if c.is_current:
            cur_cnt += 1
        if c.has_issues:
            review_cnt += 1
    unique_cnt = len(candidates)
    return ConsolidationReport(
        schema_version=CONSOLIDATED_SCHEMA_VERSION,
        rules_version=CONSOLIDATE_RULES_VERSION,
        source_history_rules_version=source_history_rules_version,
        source_history_fingerprint=source_history_fingerprint,
        active_cards_seen=active_cards_seen,
        hidden_skipped_or_error=hidden_skipped_or_error,
        unique_candidates=unique_cnt,
        deduplicated_version_dups=max(0, active_cards_seen - unique_cnt),
        current_candidates=cur_cnt,
        historical_candidates=max(0, unique_cnt - cur_cnt),
        review_queue_unique=review_cnt,
        by_material_class=dict(sorted(by_class.items())),
        by_topic=dict(sorted(by_topic.items())),
        by_kind=dict(sorted(by_kind.items())),
        by_exclusion_reason=dict(sorted(by_exclusion_reason.items())),
        experiment_groups_count=len(exp_groups),
        db_size_bytes=db_size_bytes,
    )


def build_fts_query(query: str) -> str:
    tokens = [tok.lower() for tok in re.findall(r"[a-zA-Zа-яА-ЯёЁ0-9]+", query) if tok]
    unique = list(dict.fromkeys(tokens))[:12]
    return " OR ".join(f'"{t}"' for t in unique)


def compute_history_fingerprint(
    active_loc_count: int, digest_hex: str, rules_version: str
) -> str:
    seed = f"{rules_version}:{active_loc_count}:{digest_hex}".encode()
    return hashlib.sha256(seed).hexdigest()


ACTIVE_PARSE_STATUS = "extracted"
HIDDEN_PARSE_STATUSES = ("skipped_pilot", "error", "partial")
SUBSTANTIVE_CLASSES = ("substantive_experiment", "substantive_claim")
PRIORITY_CLASS = "substantive_experiment"


def digest_history_snapshot(
    rules_version: str,
    location_rows: Any,
    outcome_rows: Any,
) -> str:
    """Вычисляет детерминированный fingerprint снимка истории без вызовов драйвера БД."""
    hasher = hashlib.sha256()
    count = 0
    for row in location_rows:
        count += 1
        hasher.update(f"L:{row[0]}:{row[1]}:{row[2]}\n".encode())
    for row in outcome_rows:
        count += 1
        hasher.update(f"P:{row[0]}:{row[1]}:{row[2]}\n".encode())
    return compute_history_fingerprint(count, hasher.hexdigest(), rules_version)


def select_best_paths_by_sha(location_rows: Any) -> dict[str, str]:
    """Однопроходный отбор лучшего path на уникальный sha256."""
    best: dict[str, tuple[int, int, str]] = {}
    for sha_raw, path_raw, cur_raw, ts_raw in location_rows:
        sha = str(sha_raw)
        cur_val = int(cur_raw or 0)
        ts_val = int(ts_raw or 0)
        path = str(path_raw or "")
        prev = best.get(sha)
        if prev is None or (cur_val, ts_val) > (prev[0], prev[1]) or (
            cur_val == prev[0] and ts_val == prev[1] and path < prev[2]
        ):
            best[sha] = (cur_val, ts_val, path)
    return {sha: info[2] for sha, info in best.items()}


def map_active_card_rows(
    raw_rows: list[Any], path_map: dict[str, str]
) -> list[RawHistoryCardRow]:
    batch: list[RawHistoryCardRow] = []
    for r in raw_rows:
        sha = str(r["sha256"])
        path = path_map.get(sha)
        if path is None:
            continue
        batch.append(
            RawHistoryCardRow(
                card_id=str(r["card_id"]),
                sha256=sha,
                path=path,
                kind=str(r["kind"]),
                verdict=str(r["verdict"]),
                evidence_class=str(r["evidence_class"]),
                topic=str(r["topic"]),
                title=str(r["title"]),
                body=str(r["body"]),
                locator=str(r["locator"]),
                conditions=str(r["conditions"]),
                outcome=str(r["outcome"]),
                limitations=str(r["limitations"]),
                issues_json=str(r["issues_json"]),
                extra_json=str(r["extra_json"]),
                is_current=bool(r["is_current"]),
            )
        )
    return batch
