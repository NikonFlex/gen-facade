"""Доставка переносимых решений только для той версии, которую нашёл поиск."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from research_memory.coverage_models import DEFAULT_REGISTRY_REL, CoverageItem, part_id_for
from research_memory.generated.enums import RefusalCode
from research_memory.models import SearchHit
from research_memory.state import MemoryRefusal
from research_memory.text import tokenize
from research_memory.verification_models import extract_line_slice


@dataclass(frozen=True)
class Finding:
    key: str
    quote: str
    reason: str
    verdict: str
    locator: str


@lru_cache(maxsize=2)
def _by_path(data: bytes) -> dict[str, list[CoverageItem]]:
    grouped: dict[str, list[CoverageItem]] = {}
    for line in data.splitlines():
        if line.strip():
            item = CoverageItem.model_validate_json(line)
            if item.stage == "full":
                grouped.setdefault(item.path, []).append(item)
    return grouped


def read_release(root: Path) -> tuple[str, dict[str, list[CoverageItem]]]:
    path = root / DEFAULT_REGISTRY_REL
    signature = path.with_suffix(".sha256")
    if not path.exists() and not signature.exists():
        return "", {}
    try:
        if path.resolve() != path or signature.resolve() != signature:
            raise ValueError("симлинк в пути реестра")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if signature.read_text(encoding="ascii").strip() != digest:
            raise ValueError("контрольная сумма не совпала")
        return digest, _by_path(data)
    except (OSError, ValueError) as exc:
        raise MemoryRefusal(
            RefusalCode.INDEX_UNREADABLE, detail="Проверьте реестр research_memory.coverage check"
        ) from exc


def _findings(item: CoverageItem, text: str) -> list[Finding]:
    source = extract_line_slice(text, item.locator)
    start = 0
    findings: list[Finding] = []
    for index, part in enumerate(item.parts):
        quote = source[start:part.end].strip()
        if not quote or part.end > len(source):
            raise ValueError("часть за пределами цитаты")
        start = part.end
        findings.append(Finding(
            part_id_for(item.id, index), quote, part.reason, part.verdict, item.locator
        ))
    if start != len(source):
        raise ValueError("неполное покрытие")
    return findings


@lru_cache(maxsize=96)
def _document(data: bytes, items: tuple[CoverageItem, ...]) -> tuple[Finding, ...]:
    text = data.decode("utf-8")
    return tuple(f for item in items for f in _findings(item, text))


def _choose(query: str, findings: tuple[Finding, ...]) -> list[Finding]:
    terms = set(tokenize(query))
    best: dict[str, tuple[int, Finding]] = {}
    for finding in findings:
        score = len(terms.intersection(tokenize(finding.quote)))
        if score < min(len(terms), 2) or not score:
            continue
        if finding.verdict == "superseded":
            continue
        if finding.verdict not in best or best[finding.verdict][0] < score:
            best[finding.verdict] = score, finding
    return [entry[1] for entry in best.values()]


def attach_findings(
    root: Path, hit: SearchHit, query: str, digest: str, rows: list[CoverageItem]
) -> SearchHit:
    matching = tuple(row for row in rows if row.source_sha256 == digest)
    if not matching:
        return hit
    path = root / hit.path
    try:
        if path.resolve() != path or not path.is_file():
            return hit
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            return hit
        findings = _choose(query, _document(data, matching))
    except (OSError, ValueError) as exc:
        raise MemoryRefusal(
            RefusalCode.INDEX_UNREADABLE, detail=f"Ошибка чтения разбора {hit.path}"
        ) from exc
    if not findings:
        return hit
    ids = list(hit.related_ids)
    outcome, limits = hit.outcome, hit.limitations
    for finding in findings:
        ids.append(finding.key)
        summary = f"[{finding.verdict}] {finding.locator} — {finding.reason}"
        if finding.verdict == "verified":
            outcome = " | ".join(filter(None, (outcome, summary)))
        else:
            limits = " | ".join(filter(None, (limits, summary)))
    return hit.model_copy(update={
        "outcome": outcome, "limitations": limits, "related_ids": tuple(ids),
    })
