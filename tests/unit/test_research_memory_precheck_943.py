"""Красные/зелёные тесты gf#943: обязательная проверка до исследования и передача итога."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from research_memory.service import MemoryService


def _make_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    docs = repo / "docs" / "research"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "palette-note.md").write_text(
        "# Исследование палитры OKLCH\n\n"
        "Условия: синтетические фасады.\n"
        "Итог: контраст выдержан на 12 вариантах.\n"
        "Ограничения: не проверено на реальных домах.\n",
        encoding="utf-8",
    )
    return repo


def _proto(question: str = "Проверка палитры", dataset_split: str = "val-48") -> dict:
    return {
        "question": question,
        "method": "oklch-check",
        "code_revision": "abc12345",
        "dataset_split": dataset_split,
        "weights": "auto",
        "settings": {"plans": dataset_split},
        "metrics": ["contrast"],
        "budget": {"runs": 1},
        "seed": 42,
    }


def test_review_without_code_saves_precheck_even_on_empty_results(tmp_path: Path) -> None:
    """Обзор без кода и номера задачи сохраняет запрос, версию индекса и решение."""
    from research_memory.service import MemoryService
    repo = _make_repo(tmp_path)
    state = tmp_path / "state"
    svc = MemoryService(repo_root=repo, state_dir=state)
    svc.build_index()

    check = svc.precheck(query="Обзор палитры OKLCH", executor="alice", worktree="wt-a")
    assert check.check_id.startswith("chk-")
    assert check.index_version
    assert check.protocol_hash == ""
    assert "docs/research/palette-note.md" in check.matched_paths
    assert "синтетические" in check.context_text.lower() or "палитры" in check.context_text.lower()

    empty = svc.precheck(
        query="абсолютнонесуществующийтерминxyz987", executor="alice", worktree="wt-a"
    )
    assert empty.decision.value == "empty_context"
    assert "не доказывает новизну" in empty.context_text.lower()
    saved = svc.get_precheck(empty.check_id)
    assert saved.query == empty.query
    assert saved.index_version == empty.index_version


def _make_svc(tmp_path: Path, *, build: bool = True) -> tuple[Path, MemoryService]:
    from research_memory.service import MemoryService

    repo = _make_repo(tmp_path)
    svc = MemoryService(repo_root=repo, state_dir=tmp_path / "state")
    if build:
        svc.build_index()
    return repo, svc


def test_precheck_invalidated_when_protocol_changes(tmp_path: Path) -> None:
    """Основание от 48 планов не разрешает запуск для 96 планов."""
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    _repo, svc = _make_svc(tmp_path)

    p48 = _proto(dataset_split="val-48")
    check = svc.precheck(
        query=p48["question"], protocol=p48, executor="alice", worktree="wt-a"
    )
    assert check.protocol_hash

    p96 = _proto(dataset_split="val-96")
    with pytest.raises(MemoryRefusal) as err:
        svc.register_run(
            protocol=p96, executor="alice", worktree="wt-a", check_id=check.check_id
        )
    assert err.value.code is RefusalCode.PRECHECK_STALE


def test_precheck_invalidated_when_index_updates(tmp_path: Path) -> None:
    """После обновления индекса старое основание не разрешает запуск."""
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    repo, svc = _make_svc(tmp_path)

    proto = _proto()
    check = svc.precheck(
        query=proto["question"], protocol=proto, executor="alice", worktree="wt-a"
    )

    # Обновляем индекс
    (repo / "docs" / "research" / "new-doc.md").write_text(
        "# Новый отчёт\n\nДополнение корпуса.\n", encoding="utf-8"
    )
    svc.build_index()

    with pytest.raises(MemoryRefusal) as err:
        svc.register_run(
            protocol=proto, executor="alice", worktree="wt-a", check_id=check.check_id
        )
    assert err.value.code is RefusalCode.PRECHECK_STALE


def test_precheck_refusal_saved_when_index_unreadable(tmp_path: Path) -> None:
    """При отсутствии или порче индекса сохраняется отказ blocked_index."""
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    _repo, svc = _make_svc(tmp_path, build=False)

    with pytest.raises(MemoryRefusal) as err:
        svc.precheck(query="Обзор палитры", executor="alice", worktree="wt-a")
    assert err.value.code in (RefusalCode.INDEX_MISSING, RefusalCode.INDEX_UNREADABLE)

    checks = svc.list_prechecks()
    assert checks
    assert checks[0].decision.value == "blocked_index"


def _built_svc(tmp_path: Path) -> MemoryService:
    from research_memory.service import MemoryService
    svc = MemoryService(repo_root=_make_repo(tmp_path), state_dir=tmp_path / "state")
    svc.build_index()
    return svc


def test_run_managed_prints_context_before_command_and_saves_draft(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Управляемый запуск показывает контекст ДО команды и создаёт черновик."""
    from research_memory.generated.enums import RunState, Verdict
    svc = _built_svc(tmp_path)

    script = 'import json; print("COMMAND_RAN"); print(json.dumps({"score": 0.77}))'
    code, run = svc.run_managed(
        question="Проверка палитры OKLCH",
        method="oklch-check",
        command=[sys.executable, "-c", script],
        dataset_split="val-48",
        seed=1,
        executor="alice",
    )
    assert code == 0
    assert run.state is RunState.COMPLETED
    captured = capsys.readouterr()
    assert "Контекст Research Memory" in captured.out or "Контекст Research Memory" in captured.err
    assert run.result is not None
    assert run.result["measurements"]["score"] == 0.77

    # Черновик карточки создан и остаётся кандидатом
    cards = svc.ledger_repo.list_records()
    drafts = [c for c in cards if run.run_id in c.title or run.run_id in c.body]
    assert drafts
    assert drafts[0].verdict is Verdict.CANDIDATE


def test_interrupted_run_preserves_partial_measurements_and_draft(tmp_path: Path) -> None:
    """Сбой с частичными измерениями сохраняет их и черновик, без опровержения."""
    from research_memory.generated.enums import RunState
    svc = _built_svc(tmp_path)

    script = (
        'import json, sys; print(json.dumps({"partial_acc": 0.42})); '
        'sys.stderr.write("stopped mid-way\\n"); sys.exit(130)'
    )
    code, run = svc.run_managed(
        question="Проверка палитры с прерыванием",
        method="oklch-partial",
        command=[sys.executable, "-c", script],
        dataset_split="val-48",
        seed=2,
        executor="alice",
    )
    assert code == 130
    assert run.state is RunState.FAILED
    assert "0.42" in run.failure_reason or (
        run.result is not None and run.result.get("measurements", {}).get("partial_acc") == 0.42
    )

    ctx = svc.render_context("Проверка палитры с прерыванием", limit=5)
    assert "0.42" in ctx
    assert run.run_id in ctx


def test_review_result_visible_to_sibling_agent_as_candidate(tmp_path: Path) -> None:
    """Обзор без кода виден соседнему агенту как кандидат со ссылкой и версией."""
    from research_memory.generated.enums import Verdict
    from research_memory.service import MemoryService
    repo = _make_repo(tmp_path)
    state = tmp_path / "state"
    svc_a = MemoryService(repo_root=repo, state_dir=state)
    svc_a.build_index()

    chk = svc_a.precheck(query="палитра OKLCH обзор", executor="alice", worktree="wt-a")
    rec = svc_a.record_review(
        title="Обзор OKLCH без запуска кода",
        body="На синтетике контраст выдержан, реальные дома не проверены.",
        source_path="docs/research/palette-note.md",
        locator="line:1-5",
        quote="контраст выдержан на 12 вариантах.",
        applicability="синтетика",
        revision_trigger="проверка на реальной выборке",
        limitations="нет замеров на реальных домах",
        topic="palette",
        evidence_scope="synthetic",
        check_id=chk.check_id,
    )
    assert rec.verdict is Verdict.CANDIDATE

    # Второй агент в соседнем дереве получает результат без ручного переноса
    svc_b = MemoryService(repo_root=repo, state_dir=state)
    ctx_b = svc_b.render_context("палитра OKLCH обзор", limit=5)
    assert "Обзор OKLCH без запуска кода" in ctx_b
    assert "candidate" in ctx_b.lower()
    assert "docs/research/palette-note.md" in ctx_b


def test_guard_blocks_direct_research_command_and_allows_pytest(tmp_path: Path) -> None:
    """Сторож блокирует реальные команды исследований и разрешает тесты/чтение/--help."""
    guard_dir = Path(".agents/guards").resolve()
    if str(guard_dir) not in sys.path:
        sys.path.insert(0, str(guard_dir))
    import guard

    blocked = (
        "genfacade train --source tokens",
        "python3 -m genfacade eval --source tokens",
        "python3 tools/train_editor.py",
        "python3 -m tools.final_eval",
        "python3 tools/facadebench_defects.py",
        "sh tools/retrain.sh",
    )
    for cmd in blocked:
        verdict, reason = guard.decide(guard.Call(command=cmd, cwd=str(tmp_path)))
        assert verdict is guard.Verdict.DENY, cmd
        assert "research_memory" in reason

    allowed = (
        "python3 -m pytest -q tests/unit/",
        "echo tools/train_editor.py",
        "git diff -- tools/train_editor.py",
        "python3 -m genfacade eval --help",
        "python3 -m research_memory run --question q --method m -- genfacade eval",
    )
    for cmd in allowed:
        verdict, _ = guard.decide(guard.Call(command=cmd, cwd=str(tmp_path)))
        assert verdict is guard.Verdict.ALLOW, cmd


def test_record_review_refuses_missing_fake_or_stale_check_id(tmp_path: Path) -> None:
    """record_review отклоняет пустой, выдуманный и устаревший check_id без записи."""
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal
    svc = _built_svc(tmp_path)
    before = len(svc.ledger_repo.list_records())
    for bad_id in ("", "chk-made-up"):
        with pytest.raises(MemoryRefusal) as err:
            svc.record_review(
                title="Bad review",
                body="Body",
                source_path="docs/research/palette-note.md",
                locator="line:4",
                quote="контраст выдержан на 12 вариантах.",
                check_id=bad_id,
            )
        assert err.value.code is RefusalCode.PRECHECK_REQUIRED
    assert len(svc.ledger_repo.list_records()) == before

    chk = svc.precheck(query="палитра", executor="alice", worktree="wt-a")
    (svc.repo_root / "docs" / "research" / "extra.md").write_text("# Extra\n", encoding="utf-8")
    svc.build_index()
    with pytest.raises(MemoryRefusal) as err:
        svc.record_review(
            title="Stale review",
            body="Body",
            source_path="docs/research/palette-note.md",
            locator="line:4",
            quote="контраст выдержан на 12 вариантах.",
            check_id=chk.check_id,
        )
    assert err.value.code is RefusalCode.PRECHECK_STALE
    assert len(svc.ledger_repo.list_records()) == before


def test_ci_rejects_verified_card_with_broken_citation_or_sha(tmp_path: Path) -> None:
    """CI отклоняет подтверждённую карточку с несовпадающим SHA."""
    from research_memory.ci_check import check_research_diff

    repo = _make_repo(tmp_path)
    cards_dir = repo / "docs" / "research-memory"
    cards_dir.mkdir(parents=True, exist_ok=True)
    (cards_dir / "memory_cards.json").write_text(
        json.dumps(
            {
                "schema_version": "1.0.0",
                "cards": [
                    {
                        "record_id": "bad-card-1",
                        "kind": "experiment",
                        "verdict": "verified",
                        "evidence_class": "proven_fact",
                        "evidence_scope": "synthetic",
                        "topic": "palette",
                        "title": "Bad SHA card",
                        "body": "Body",
                        "source_path": "docs/research/palette-note.md",
                        "locator": "line:4",
                        "quote": "контраст выдержан на 12 вариантах.",
                        "source_sha256": "0000deadbeef",
                        "applicability": "synthetic",
                        "revision_trigger": "recheck",
                        "linked_results": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    findings = check_research_diff(
        repo_root=repo, changed_paths=["docs/research-memory/memory_cards.json"]
    )
    assert any(f.kind == "broken_citation" for f in findings)

    # Изменение самого источника без правки memory_cards.json тоже ловится CI
    src_findings = check_research_diff(
        repo_root=repo, changed_paths=["docs/research/palette-note.md"]
    )
    assert any(f.kind == "broken_citation" for f in src_findings)
