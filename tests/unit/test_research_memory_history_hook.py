"""Красные/зелёные тесты стыковки выдачи research_memory.history (gf#944)."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from research_memory.models import SearchHit
    from research_memory.service import MemoryService


def _make_mini_repo(tmp_path: Path) -> MemoryService:
    from research_memory.service import MemoryService
    repo = tmp_path / "repo"
    docs = repo / "docs" / "research"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "main.md").write_text(
        "# Главный отчёт\n\nУсловия: тест.\nИтог: метрика 0.8.\n", encoding="utf-8"
    )
    svc = MemoryService(repo_root=repo, state_dir=tmp_path / "state")
    svc.build_index()
    return svc


def _install_fake_history(monkeypatch: pytest.MonkeyPatch, calls: list[str]) -> None:
    from research_memory.generated.enums import EvidenceClass
    from research_memory.models import SearchHit
    mod = types.ModuleType("research_memory.history")

    def search_history(state_dir: Path, query: str, limit: int = 5) -> list[SearchHit]:
        calls.append(f"search:{state_dir.name}:{query}:{limit}")
        return [
            SearchHit(
                source_id="history:h1",
                path="docs/research/archived.md",
                title="Архивный опыт",
                topic="algorithms",
                score=1.5,
                evidence_class=EvidenceClass.CANDIDATE,
                conditions="старый сплит",
                outcome="черновик результата из истории",
                limitations="не подтверждено",
                snippet="архивный фрагмент",
            ),
            SearchHit(
                source_id="history:dup",
                path="docs/research/main.md",
                title="Дубликат основного",
                topic="algorithms",
                score=1.2,
                evidence_class=EvidenceClass.CANDIDATE,
                conditions="дубль",
                outcome="не должен дублироваться",
                limitations="",
                snippet="",
            ),
        ][:limit]

    def get_history_source(state_dir: Path, source_id: str) -> dict:
        calls.append(f"get:{state_dir.name}:{source_id}")
        return {
            "source_id": source_id,
            "path": "docs/research/archived.md",
            "version": "history:abc123",
            "sha256": "deadbeef",
            "title": "Архивный опыт",
            "topic": "algorithms",
            "body": "Текст из архива истории.",
        }

    mod.search_history = search_history  # type: ignore[attr-defined]
    mod.get_history_source = get_history_source  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "research_memory.history", mod)


def test_history_not_opened_when_db_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = _make_mini_repo(tmp_path)
    calls: list[str] = []
    _install_fake_history(monkeypatch, calls)

    hits = svc.search("Главный отчёт", limit=5, mode="hybrid")
    assert hits and hits[0].path == "docs/research/main.md"
    assert calls == []


def test_history_mode_and_fill_free_slots_without_duplicating_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc = _make_mini_repo(tmp_path)
    (svc.state_dir / "history.sqlite3").write_bytes(b"stub")
    calls: list[str] = []
    _install_fake_history(monkeypatch, calls)

    # В обычном поиске заполняются только свободные места, без дублирования main.md
    hits = svc.search("Главный отчёт", limit=3, mode="hybrid")
    paths = [h.path for h in hits]
    assert paths[0] == "docs/research/main.md"
    assert "docs/research/archived.md" in paths
    assert paths.count("docs/research/main.md") == 1

    # Явный режим history
    h_only = svc.search("Главный отчёт", limit=2, mode="history")
    assert len(h_only) == 2
    assert all(h.source_id.startswith("history:") for h in h_only)

    # get_source для history:*
    src = svc.get_source("history:h1")
    assert src["source_id"] == "history:h1"
    assert "get:" in calls[-1]

    # render_context показывает историю отдельным блоком с маркировкой "кандидаты"
    ctx = svc.render_context("Главный отчёт", limit=3)
    assert "кандидаты" in ctx.lower()
    assert "Архивный опыт" in ctx


def test_history_mode_declared_in_contract() -> None:
    from research_memory.generated.cli_spec import CLI_COMMANDS
    from research_memory.generated.mcp_tools import MCP_TOOLS

    search_cli = next(c for c in CLI_COMMANDS if c["name"] == "search")
    mode_arg = next(a for a in search_cli["args"] if a["name"] == "--mode")
    assert "history" in mode_arg["choices"]

    search_mcp = next(t for t in MCP_TOOLS if t["name"] == "research_memory_search")
    assert "history" in search_mcp["inputSchema"]["properties"]["mode"]["enum"]


def test_parse_source_ref_distinguishes_index_and_history_and_rejects_empty() -> None:
    """Единый разбор адреса отличает индекс от истории и отклоняет пустой 'history:'."""
    from research_memory.generated.enums import RefusalCode
    from research_memory.service import SourceKind, parse_source_ref
    from research_memory.state import MemoryRefusal

    idx_ref = parse_source_ref("abc123")
    assert idx_ref.kind is SourceKind.INDEX
    assert idx_ref.item_id == "abc123"

    hist_ref = parse_source_ref("history:h1")
    assert hist_ref.kind is SourceKind.HISTORY
    assert hist_ref.item_id == "h1"

    with pytest.raises(MemoryRefusal) as err:
        parse_source_ref("history:")
    assert err.value.code is RefusalCode.RECORD_NOT_FOUND


def test_present_history_db_with_import_error_refuses_explicitly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """При наличии history.sqlite3 ошибка импорта НЕ подавляется как пустая выдача."""
    import importlib

    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    svc = _make_mini_repo(tmp_path)
    (svc.state_dir / "history.sqlite3").write_bytes(b"stub")
    orig_import = importlib.import_module

    def broken_import(name: str, package: str | None = None):
        if name == "research_memory.history":
            raise ImportError("missing history module")
        return orig_import(name, package)

    monkeypatch.setattr(importlib, "import_module", broken_import)
    with pytest.raises(MemoryRefusal) as err:
        svc.search("тест", limit=3, mode="history")
    assert err.value.code is RefusalCode.INDEX_UNREADABLE
    assert "history" in err.value.message.lower()


def test_corrupted_history_db_blocks_precheck_and_saves_blocked_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """При порче history.sqlite3 precheck даёт MemoryRefusal и пишет blocked_index."""
    import sqlite3

    from research_memory.generated.enums import CheckDecision, RefusalCode
    from research_memory.state import MemoryRefusal

    svc = _make_mini_repo(tmp_path)
    (svc.state_dir / "history.sqlite3").write_bytes(b"not-a-sqlite-db")
    mod = types.ModuleType("research_memory.history")

    def failing_search(state_dir: Path, query: str, limit: int = 5) -> list[SearchHit]:
        raise sqlite3.DatabaseError("file is not a database")

    mod.search_history = failing_search  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "research_memory.history", mod)

    with pytest.raises(MemoryRefusal) as err:
        svc.precheck(query="необычныйзапросдляархива", executor="alice", worktree="wt-a")
    assert err.value.code is RefusalCode.INDEX_UNREADABLE
    assert "python3 -m research_memory.history import --state-dir" in err.value.message
    assert "history build" not in err.value.message

    checks = svc.list_prechecks()
    assert checks
    assert checks[0].decision is CheckDecision.BLOCKED_INDEX
    assert "python3 -m research_memory.history import --state-dir" in checks[0].context_text


def test_exclude_paths_filters_history_addendum_and_records_shown_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """exclude_paths отсекает самоцитирование и в архивном дополнении, сохраняя другой результат."""
    from research_memory.generated.enums import EvidenceClass
    from research_memory.models import SearchHit
    svc = _make_mini_repo(tmp_path)
    (svc.state_dir / "history.sqlite3").write_bytes(b"stub")
    hist_calls: list[int] = []
    mod = types.ModuleType("research_memory.history")

    def _hit(sid: str, path: str, title: str, score: float) -> SearchHit:
        return SearchHit(
            source_id=sid,
            path=path,
            title=title,
            topic="architecture",
            score=score,
            evidence_class=EvidenceClass.CANDIDATE,
            conditions="",
            outcome="",
            limitations="",
            snippet="",
        )

    def search_history(state_dir: Path, query: str, limit: int = 5) -> list[SearchHit]:
        hist_calls.append(limit)
        items = [
            _hit("history:self", "docs/tasks/gf-0944.md", "Самоцитирование задачи 944", 2.0),
            _hit("history:keep", "docs/research/archived.md", "Полезный архивный опыт", 1.5),
        ]
        return items[:limit]

    mod.search_history = search_history  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "research_memory.history", mod)

    excluded = {"docs/tasks/gf-0944.md"}
    ctx = svc.render_context("Главный отчёт", limit=3, exclude_paths=excluded)
    assert "docs/tasks/gf-0944.md" not in ctx
    assert "docs/research/archived.md" in ctx

    hist_calls.clear()
    chk = svc.precheck(
        query="Главный отчёт", executor="alice", worktree="wt-a", limit=3, exclude_paths=excluded
    )
    assert "docs/tasks/gf-0944.md" not in chk.context_text
    assert "docs/tasks/gf-0944.md" not in chk.matched_paths
    assert "docs/research/archived.md" in chk.context_text
    assert "history:keep" in chk.matched_source_ids
    assert "docs/research/archived.md" in chk.matched_paths
    assert len(chk.matched_source_ids) == len(set(chk.matched_source_ids))
    assert len(hist_calls) == 1


def test_precheck_refuses_corrupted_verification_db_and_excludes_without_creating(
    tmp_path: Path,
) -> None:
    """precheck не создаёт verification.sqlite3, а при порче отказывает с BLOCKED_INDEX."""
    from research_memory.generated.enums import CheckDecision, RefusalCode
    from research_memory.state import MemoryRefusal
    svc = _make_mini_repo(tmp_path)
    ver_db = svc.state_dir / "verification.sqlite3"
    assert not ver_db.exists()
    chk_ok = svc.precheck(query="Главный отчёт", executor="alice", worktree="wt-a", limit=3)
    assert chk_ok.decision is not CheckDecision.BLOCKED_INDEX
    assert not ver_db.exists()

    ver_db.write_bytes(b"corrupted verification ledger")
    with pytest.raises(MemoryRefusal) as exc_info:
        svc.precheck(query="Главный отчёт", executor="alice", worktree="wt-a", limit=3)
    assert exc_info.value.code is RefusalCode.INDEX_UNREADABLE
    assert "verification.sqlite3" in exc_info.value.message
    new_checks = [c for c in svc.list_prechecks() if c.check_id != chk_ok.check_id]
    assert len(new_checks) == 1
    assert new_checks[0].decision is CheckDecision.BLOCKED_INDEX
    assert "verification.sqlite3" in new_checks[0].context_text


def test_list_prechecks_orders_same_second_by_insertion_desc(tmp_path: Path) -> None:
    """При одном created_at и прямом лексическом check_id последним считается более поздний."""
    from research_memory.generated.enums import CheckDecision
    svc = _make_mini_repo(tmp_path)
    same_ts = "2026-12-29T22:00:00Z"
    svc.ledger_repo.insert_precheck(
        (
            "chk-aaa-first", "q1", "", "v1", "[]", "[]", "ctx1",
            CheckDecision.PROCEED.value, "alice", "wt", same_ts,
        )
    )
    svc.ledger_repo.insert_precheck(
        (
            "chk-zzz-second", "q2", "", "v1", "[]", "[]", "ctx2",
            CheckDecision.BLOCKED_INDEX.value, "alice", "wt", same_ts,
        )
    )
    listed = svc.list_prechecks(limit=10)
    assert [c.check_id for c in listed[:2]] == ["chk-zzz-second", "chk-aaa-first"]
