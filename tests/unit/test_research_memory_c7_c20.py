"""Красные/зелёные тесты этапа C7/C20 для research_memory (gf#942)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from research_memory.service import MemoryService


def _make_mini_repo(root: Path) -> Path:
    docs = root / "docs" / "research"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "sample.md").write_text(
        "# Sample Study\n\nУсловия: синтетика.\nРезультат: метрика 0.9.\n",
        encoding="utf-8",
    )
    return root


def _build_mini_svc(tmp_path: Path) -> MemoryService:
    from research_memory.service import MemoryService
    repo = _make_mini_repo(tmp_path / "repo")
    svc = MemoryService(repo_root=repo, state_dir=tmp_path / "state")
    svc.build_index()
    return svc


def test_c7_gap_map_uses_explicit_evidence_scope_only(tmp_path: Path) -> None:
    """Сценарий: Происхождение проверки (evidence_scope, не текст applicability)."""
    svc = _build_mini_svc(tmp_path)

    # Подтверждённая карточка на синтетике, в applicability упомянуты "реальные дома"
    svc.add_record(
        kind="experiment",
        title="Опыт на синтетике",
        body="Проверка палитры на синтетических фасадах.",
        source_path="docs/research/sample.md",
        locator="line:1",
        applicability="синтетика; реальные дома ещё не проверялись",
        revision_trigger="новый тест",
        evidence_class="observation",
        evidence_scope="synthetic",
        topic="palette",
    )
    # Явное подтверждение первой карточки (для имитации verified в карте)
    with svc.ledger_store.transaction() as conn:
        conn.execute(
            "UPDATE records SET verdict = 'verified' WHERE title = ?",
            ("Опыт на синтетике",),
        )

    # Неподтверждённая карточка (candidate) с evidence_scope='real' НЕ считается
    svc.add_record(
        kind="experiment",
        title="Кандидат проверки на реальных домах",
        body="Не проверено.",
        source_path="docs/research/sample.md",
        locator="line:1",
        applicability="real",
        revision_trigger="подтверждение",
        evidence_class="observation",
        evidence_scope="real",
        topic="palette",
    )

    gaps = svc.gap_map()
    palette = next(t for t in gaps.topics if t.topic == "palette")
    assert palette.synthetic_count == 1
    assert palette.real_count == 0

    # Изменение текста applicability не меняет счётчики
    with svc.ledger_store.transaction() as conn:
        conn.execute(
            "UPDATE records SET applicability = 'real_houses литература' WHERE title = ?",
            ("Опыт на синтетике",),
        )
    gaps2 = svc.gap_map()
    palette2 = next(t for t in gaps2.topics if t.topic == "palette")
    assert palette2.synthetic_count == 1
    assert palette2.real_count == 0


def test_c7_legacy_card_scope_compatibility() -> None:
    """Устаревшие значения synthetic/real/literature в applicability маппятся в enum."""
    from research_memory.citations import MemoryCardInput
    card = MemoryCardInput.model_validate(
        {
            "record_id": "legacy-1",
            "kind": "claim",
            "verdict": "verified",
            "evidence_class": "proven_fact",
            "topic": "palette",
            "title": "Legacy synthetic",
            "body": "Body",
            "source_path": "docs/styles-research.md",
            "locator": "line:1",
            "applicability": "synthetic",
            "revision_trigger": "recheck",
        }
    )
    assert card.evidence_scope.value == "synthetic"

    # Явный evidence_scope игнорирует текст applicability
    explicit = MemoryCardInput.model_validate(
        {
            "record_id": "explicit-1",
            "kind": "claim",
            "verdict": "verified",
            "evidence_class": "proven_fact",
            "topic": "palette",
            "title": "Explicit unspecified",
            "body": "Body",
            "source_path": "docs/styles-research.md",
            "locator": "line:1",
            "applicability": "synthetic",
            "evidence_scope": "unspecified",
            "revision_trigger": "recheck",
        }
    )
    assert explicit.evidence_scope.value == "unspecified"


def test_c20_load_contract_returns_typed_spec() -> None:
    """load_contract возвращает типизированный ContractSpec, а не сырой dict."""
    from research_memory.codegen import ContractSpec, load_contract
    contract = load_contract()
    assert isinstance(contract, ContractSpec)
    assert contract.contract_version == "1.0.0"
    assert len(contract.run_lifecycle.transitions) >= 3
    assert contract.mcp_tools[0].name == "research_memory_search"


def test_c20_mcp_rejects_string_limit_and_extra_keys_without_search(tmp_path: Path) -> None:
    """Сценарий: Ошибка во входе инструмента (-32602, без вызова поиска, сеанс жив)."""
    from research_memory.mcp import handle_request
    svc = _build_mini_svc(tmp_path)

    called = False
    orig_search = svc.search

    def spy_search(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal called
        called = True
        return orig_search(*args, **kwargs)

    svc.search = spy_search  # type: ignore[method-assign]

    bad_resp = handle_request(
        svc,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "research_memory_search",
                "arguments": {"query": "синтетика", "limit": "5"},
            },
        },
    )
    assert bad_resp is not None
    assert bad_resp["error"]["code"] == -32602
    assert called is False

    extra_resp = handle_request(
        svc,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "research_memory_search",
                "arguments": {"query": "синтетика", "limit": 5, "unknown_key": True},
            },
        },
    )
    assert extra_resp is not None
    assert extra_resp["error"]["code"] == -32602
    assert called is False

    ok_resp = handle_request(
        svc,
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "research_memory_search",
                "arguments": {"query": "синтетика", "limit": 5},
            },
        },
    )
    assert ok_resp is not None
    assert "result" in ok_resp
    assert called is True


def test_old_index_without_chunks_fts_gives_clear_refusal(tmp_path: Path) -> None:
    """Старый индекс без chunks_fts даёт внятный отказ с упоминанием build."""
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal
    from research_memory.store import DB_FILENAME
    repo = _make_mini_repo(tmp_path / "repo")
    state = tmp_path / "state"
    state.mkdir(parents=True, exist_ok=True)
    db_path = state / DB_FILENAME
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE sources (source_id TEXT PRIMARY KEY)")
    conn.execute("CREATE VIRTUAL TABLE sources_fts USING fts5(source_id, path, title, body)")
    conn.commit()
    conn.close()

    svc = MemoryService(repo_root=repo, state_dir=state)
    with pytest.raises(MemoryRefusal) as exc_info:
        svc.search("синтетика", limit=5, mode="hybrid")
    assert "build" in exc_info.value.message.lower() or "build" in exc_info.value.detail.lower()


def test_legacy_ledger_migrates_without_losing_history(tmp_path: Path) -> None:
    """Старая БД records без evidence_scope мигрирует с сохранением строк."""
    from research_memory.store import MemoryStore
    db_path = tmp_path / "legacy_runs.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        "CREATE TABLE records ("
        "record_id TEXT PRIMARY KEY, kind TEXT, verdict TEXT, evidence_class TEXT,"
        "title TEXT, body TEXT, topic TEXT, source_path TEXT, locator TEXT,"
        "applicability TEXT, revision_trigger TEXT, version INTEGER,"
        "created_at TEXT, updated_at TEXT)"
    )
    conn.execute(
        "INSERT INTO records VALUES ('r1','claim','verified','proven_fact','T','B',"
        "'palette','docs/a.md','line:1','legacy','trig',1,'2026-01-01','2026-01-01')"
    )
    conn.commit()
    conn.close()

    store = MemoryStore(db_path)
    store.initialize()

    conn2 = sqlite3.connect(str(db_path))
    cols = {row[1] for row in conn2.execute("PRAGMA table_info(records)").fetchall()}
    row = conn2.execute("SELECT record_id, evidence_scope FROM records").fetchone()
    conn2.close()
    assert "evidence_scope" in cols
    assert row == ("r1", "unspecified")


def test_memory_cards_have_explicit_evidence_scope() -> None:
    cards = json.loads(Path("docs/research-memory/memory_cards.json").read_text(encoding="utf-8"))
    for card in cards["cards"]:
        assert "evidence_scope" in card
        if card["record_id"] == "claim-styles-12-catalog":
            assert card["evidence_scope"] == "unspecified"


def test_c7_gap_map_deduplicates_two_cards_on_same_source(tmp_path: Path) -> None:
    """Две подтверждённые карточки одного источника считаются как 1 опыт."""
    svc = _build_mini_svc(tmp_path)
    for title in ("Карточка А (итог)", "Карточка Б (строка таблицы)"):
        svc.add_record(
            kind="experiment",
            title=title,
            body="Описание одного и того же эксперимента.",
            source_path="docs/research/sample.md",
            locator="line:1",
            applicability="synthetic",
            revision_trigger="новый прогон",
            evidence_class="proven_fact",
            evidence_scope="synthetic",
            topic="algorithms",
        )
    with svc.ledger_store.transaction() as conn:
        conn.execute("UPDATE records SET verdict = 'verified' WHERE topic = 'algorithms'")

    gaps = svc.gap_map()
    algo = next(t for t in gaps.topics if t.topic == "algorithms")
    assert algo.synthetic_count == 1
    assert algo.sources == ("docs/research/sample.md",)


def test_attach_cards_skips_card_when_source_sha_differs(tmp_path: Path) -> None:
    """Карточка привязана к версии по SHA и не клеится к другой версии того же пути."""
    svc = _build_mini_svc(tmp_path)
    svc.add_record(
        kind="experiment",
        title="Старая карточка",
        body="Привязана к другому снимку файла.",
        source_path="docs/research/sample.md",
        locator="line:1",
        applicability="synthetic",
        revision_trigger="обновление",
        evidence_class="proven_fact",
        evidence_scope="synthetic",
        topic="algorithms",
    )
    with svc.ledger_store.transaction() as conn:
        conn.execute("UPDATE record_versions SET source_sha256 = '0000deadbeef'")

    hits = svc.search("Sample Study синтетика", limit=3, mode="hybrid")
    sample = next(h for h in hits if h.path == "docs/research/sample.md")
    assert sample.related_ids == ()


def test_attach_cards_conditions_from_verified_card_and_context_no_dup(tmp_path: Path) -> None:
    """Условия берутся из подтверждённой карточки (с 'Пересмотр'), без чужой шапки и дубля."""
    from research_memory.service import MemoryService
    repo = tmp_path / "repo"
    doc = repo / "docs" / "research" / "mixed.md"
    doc.parent.mkdir(parents=True, exist_ok=True)
    doc.write_text(
        "# Сводный отчёт\n\n"
        "Условия: метод ALPHA, чужая шапка на 10 планах.\n"
        "Итог: метод ALPHA дал 126 принятых исправлений.\n"
        "Ограничение: метод ALPHA требует Recall и FGW.\n\n"
        "## Метод BETA\n\n"
        "На 20 планах метод BETA дал 12/20.\n",
        encoding="utf-8",
    )
    svc = MemoryService(repo_root=repo, state_dir=tmp_path / "state")
    svc.build_index()

    rec = svc.add_record(
        kind="experiment",
        title="BETA при K=4",
        body="Метод BETA дал 12/20 против 15/20.",
        source_path="docs/research/mixed.md",
        locator="line:7-9",
        applicability="20 планов, CPU, K=4",
        revision_trigger="новый запуск на 40 планах",
        evidence_class="proven_fact",
        evidence_scope="synthetic",
        topic="algorithms",
    )
    with svc.ledger_store.transaction() as conn:
        conn.execute(
            "UPDATE records SET verdict = 'verified' WHERE record_id = ?",
            (rec.record_id,),
        )

    hits = svc.search("метод BETA", limit=3, mode="hybrid")
    mixed = next(h for h in hits if h.path == "docs/research/mixed.md")
    assert mixed.conditions == "20 планов, CPU, K=4"
    assert "Пересмотр: новый запуск на 40 планах" in mixed.limitations
    assert "Только для указанных условий" in mixed.limitations
    assert "ALPHA" not in mixed.conditions
    assert "ALPHA" not in mixed.outcome
    assert "ALPHA" not in mixed.limitations
    assert "126 принятых" not in mixed.outcome
    assert "FGW" not in mixed.limitations

    ctx = svc.render_context("метод BETA", limit=3)
    assert "Условия:" in ctx
    assert "20 планов, CPU, K=4" in ctx
    assert "Пересмотр: новый запуск на 40 планах" in ctx
    assert "Только для указанных условий" in ctx
    assert ctx.count("[verified] BETA при K=4") == 1
