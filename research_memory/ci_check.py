"""CI-проверки исследовательских изменений по Git-реестрам и ссылкам."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from research_memory.citations import load_memory_cards, verify_card_citation
from research_memory.generated.enums import Verdict
from research_memory.service import MemoryService
from research_memory.state import MemoryRefusal

LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#\s]+)(?:#[^)]+)?\)")


class ManifestDocument(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    path: str


class ManifestRegistry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    documents: tuple[ManifestDocument, ...] = ()


def _load_manifest(path: Path) -> ManifestRegistry:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return ManifestRegistry.model_validate(raw)


@dataclass(frozen=True)
class DiffFinding:
    kind: str
    path: str
    message: str


def _is_external(target: str) -> bool:
    return target.startswith(("http://", "https://", "mailto:", "file://"))


def _registered_git_results(root: Path) -> set[str]:
    registered: set[str] = set()
    cards_path = root / "docs" / "research-memory" / "memory_cards.json"
    if cards_path.is_file():
        registry = load_memory_cards(cards_path)
        for card in registry.cards:
            registered.update(card.linked_results)
            registered.add(card.source_path)
    manifest_path = root / "docs" / "research" / "manifest.json"
    if manifest_path.is_file():
        manifest = _load_manifest(manifest_path)
        for doc in manifest.documents:
            registered.add(doc.path)
    return registered


def _broken_links_in_md(target: Path, rel: str) -> list[DiffFinding]:
    text = target.read_text(encoding="utf-8", errors="replace")
    findings: list[DiffFinding] = []
    for link in LINK_RE.findall(text):
        if _is_external(link):
            continue
        if not (target.parent / link).resolve().exists():
            findings.append(
                DiffFinding(
                    kind="broken_link",
                    path=rel,
                    message=f"Битая ссылка `{link}` в {rel}",
                )
            )
    return findings


def _check_verified_cards(
    root: Path, cards_path: Path, rel: str, *, only_sources: set[str] | None = None
) -> list[DiffFinding]:
    findings: list[DiffFinding] = []
    registry = load_memory_cards(cards_path)
    for card in registry.cards:
        if card.verdict is not Verdict.VERIFIED:
            continue
        if only_sources is not None and card.source_path not in only_sources:
            continue
        try:
            verify_card_citation(root, card)
        except MemoryRefusal as exc:
            findings.append(
                DiffFinding(
                    kind="broken_citation",
                    path=rel,
                    message=f"{card.record_id}: {exc.message}",
                )
            )
    return findings


def check_research_diff(
    *,
    repo_root: Path,
    changed_paths: list[str],
    state_dir: Path | None = None,
) -> list[DiffFinding]:
    root = Path(repo_root).resolve()
    findings: list[DiffFinding] = []
    recorded_paths = _registered_git_results(root)
    if state_dir is not None and Path(state_dir).exists():
        svc = MemoryService(repo_root=root, state_dir=state_dir)
        for run in svc.list_runs():
            recorded_paths.update(str(v) for v in run.settings.values())

    cards_rel = "docs/research-memory/memory_cards.json"
    cards_path = root / cards_rel
    if cards_path.is_file():
        if cards_rel in changed_paths:
            findings.extend(_check_verified_cards(root, cards_path, cards_rel))
        else:
            findings.extend(
                _check_verified_cards(
                    root, cards_path, cards_rel, only_sources=set(changed_paths)
                )
            )

    for rel in changed_paths:
        target = root / rel
        if not target.is_file():
            continue
        if rel.startswith("docs/research/") and rel.endswith(".md"):
            findings.extend(_broken_links_in_md(target, rel))
        if rel.startswith("docs/research/") and rel.endswith("-summary.json"):
            if rel not in recorded_paths:
                findings.append(
                    DiffFinding(
                        kind="unrecorded_result",
                        path=rel,
                        message=(
                            f"Результат `{rel}` не зарегистрирован"
                            " в memory_cards.json или manifest.json"
                        ),
                    )
                )
    return findings
