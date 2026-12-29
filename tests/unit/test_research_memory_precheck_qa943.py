"""Красные/зелёные тесты закрытия 4 пробелов QA по gf#943."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from research_memory.service import MemoryService


def _setup(tmp_path: Path) -> MemoryService:
    from research_memory.service import MemoryService
    root = tmp_path / "repo"
    target = root.joinpath("docs/research/sample.md")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        "# Опыт палитры\n\nУсловия: синтетика.\nИтог: метрика 0.9.\n", encoding="utf-8"
    )
    svc = MemoryService(repo_root=root, state_dir=tmp_path / "state")
    svc.build_index()
    return svc


def test_pr_workflow_passes_docs_not_only_docs_research() -> None:
    """CI diff должен захватывать docs/research-memory/memory_cards.json и источники в docs/."""
    yml = Path(".github/workflows/pr.yml").read_text(encoding="utf-8")
    assert "-- docs/" in yml
    assert "-- docs/research/" not in yml


def _make_proto(question: str, method: str, n: int = 48) -> dict:
    return {
        "question": question,
        "method": method,
        "code_revision": "rev1",
        "dataset_split": f"val-{n}",
        "weights": "auto",
        "settings": {"n": n},
        "metrics": ["acc"],
        "budget": {"runs": 1},
        "seed": 1,
    }


def test_register_run_persists_check_id_and_matches_similarity_rule(tmp_path: Path) -> None:
    """register_run атомарно сохраняет check_id; похожим считается тот же method+question."""
    from research_memory.generated.enums import CheckDecision
    svc = _setup(tmp_path)
    proto1 = _make_proto("Вопрос один", "same-method", 48)
    run1 = svc.register_run(protocol=proto1, executor="alice", worktree="wt-a")
    assert run1.check_id.startswith("chk-")
    saved_chk = svc.get_precheck(run1.check_id)
    assert saved_chk.protocol_hash == run1.protocol_hash

    # Другой вопрос с тем же method не должен помечаться SIMILAR_NEEDS_DIFF в precheck
    proto2 = {**proto1, "question": "Совсем другой вопрос", "settings": {"n": 96}}
    chk2 = svc.precheck(
        query=proto2["question"], protocol=proto2, executor="alice", worktree="wt-a"
    )
    assert chk2.decision is not CheckDecision.SIMILAR_NEEDS_DIFF


def test_precheck_scans_corpus_only_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """precheck не должен вызывать search дважды (search + render_context)."""
    svc = _setup(tmp_path)
    calls = 0
    orig = svc.search

    def counted_search(*args, **kwargs):  # type: ignore[no-untyped-def]
        nonlocal calls
        calls += 1
        return orig(*args, **kwargs)

    monkeypatch.setattr(svc, "search", counted_search)
    svc.precheck(query="Опыт палитры", executor="alice", worktree="wt-a")
    assert calls == 1


def test_timeout_preserves_bytes_partial_measurements_and_redacts_secrets(
    tmp_path: Path,
) -> None:
    """TimeoutExpired сохраняет частичные измерения из bytes stdout и скрывает секреты."""
    from research_memory.generated.enums import RunState
    svc = _setup(tmp_path)
    fake_tok = "".join(("ghp", "_", "12345678", "90123456"))
    script = (
        "import json, sys, time; "
        f'print(json.dumps({{"partial": 0.61, "note": "token={fake_tok}"}}), flush=True); '
        "time.sleep(5)"
    )
    code, run = svc.run_managed(
        question="Долгий опыт с секретом",
        method="slow-method",
        command=[sys.executable, "-c", script],
        dataset_split="val-48",
        seed=7,
        executor="alice",
        timeout_s=0.6,
    )
    assert code == 124
    assert run.state is RunState.FAILED
    assert "0.61" in run.failure_reason
    assert fake_tok not in run.failure_reason
    drafts = [c for c in svc.ledger_repo.list_records() if run.run_id in c.title]
    assert drafts
    assert "Долгий опыт с секретом" in drafts[0].body
    assert "slow-method" in drafts[0].title
    assert "ghp_1234567890123456" not in drafts[0].body


def test_adapter_format_agent_context_persists_precheck_with_exclude_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """format_agent_context сохраняет precheck с exclude_paths и без рекурсии."""
    from research_memory.adapter import format_agent_context
    from research_memory.generated.enums import CheckDecision
    svc = _setup(tmp_path)
    monkeypatch.setenv("RESEARCH_MEMORY_STATE_DIR", str(svc.state_dir))
    ctx = format_agent_context(
        repo_root=svc.repo_root,
        query="Опыт палитры",
        limit=5,
        exclude_paths={"docs/research/sample.md"},
    )
    assert "не доказывает новизну" in ctx.lower()
    checks = svc.list_prechecks()
    assert len(checks) == 1
    assert checks[0].decision is CheckDecision.EMPTY_CONTEXT
    assert "docs/research/sample.md" not in checks[0].matched_paths
    assert json.dumps(list(checks[0].matched_paths)) == "[]"


def test_index_version_changes_on_same_second_same_count_edit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Версия индекса зависит от SHA источников, а не от времени и числа файлов."""
    from research_memory import service

    monkeypatch.setattr(service, "utc_now", lambda: "2026-12-29T12:00:00Z")
    svc = _setup(tmp_path)
    v1 = svc.index_repo.get_index_version()
    (svc.repo_root / "docs" / "research" / "sample.md").write_text(
        "# Опыт палитры v2\n\nУсловия: синтетика.\nИтог: метрика 0.9.\n", encoding="utf-8"
    )
    svc.build_index()
    v2 = svc.index_repo.get_index_version()
    assert v1 != v2


def test_guard_blocks_python_flags_and_env_prefix() -> None:
    """Сторож ловит `python3 -u -m genfacade eval` и `env VAR=x python3 tools/train_editor.py`."""
    sys.path.insert(0, str(Path(".agents/guards").resolve()))
    import guard

    for cmd in (
        "python3 -u -m genfacade eval",
        "env VAR=x python3 tools/train_editor.py",
    ):
        verdict, _ = guard.decide(guard.Call(command=cmd))
        assert verdict is guard.Verdict.DENY, cmd


def test_transition_redacts_secrets_in_events_failure_and_draft_atomically(
    tmp_path: Path,
) -> None:
    """Секреты чистятся в run_events, failure_reason и черновиках; noop не дублирует черновик."""
    svc = _setup(tmp_path)
    secret = "ghp_" + "9988776655443322"
    proto1 = _make_proto("Ручной тест секрета", "manual-finish", 48)
    run1 = svc.register_run(protocol=proto1, executor="alice", worktree="wt-a")
    res = {
        "executor": "alice",
        "measurements": {"acc": 0.85, "note": f"token={secret}"},
        "conclusion": f"Готово, ключ Bearer {secret}",
        "limitations": ["одно дерево"],
        "dead_ends": [],
        "next_question": "проверить дальше",
    }
    done = svc.finish_run(run_id=run1.run_id, result=res)
    # Идемпотентный повтор не создаёт второй черновик
    svc.finish_run(run_id=run1.run_id, result=res)

    assert done.result is not None
    assert secret not in json.dumps(done.result, ensure_ascii=False)
    with svc.ledger_store._managed_conn() as conn:
        events = conn.execute(
            "SELECT payload_json FROM run_events WHERE run_id = ?", (run1.run_id,)
        ).fetchall()
    assert len(events) == 1
    assert secret not in str(events[0]["payload_json"])
    drafts = [c for c in svc.ledger_repo.list_records() if c.record_id == f"draft-{run1.run_id}"]
    assert len(drafts) == 1
    assert secret not in drafts[0].body
    assert "0.85" in drafts[0].body

    # Ручной fail_run также чистит секрет и создаёт черновик атомарно
    proto2 = {**proto1, "question": "Сбой с секретом", "method": "manual-fail"}
    run2 = svc.register_run(protocol=proto2, executor="alice", worktree="wt-a")
    failed = svc.fail_run(run_id=run2.run_id, reason=f"crash api_key={secret}")
    assert secret not in failed.failure_reason
    with svc.ledger_store._managed_conn() as conn:
        fev = conn.execute(
            "SELECT payload_json FROM run_events WHERE run_id = ?", (run2.run_id,)
        ).fetchone()
    assert fev is not None and secret not in str(fev["payload_json"])
    fail_drafts = [
        c for c in svc.ledger_repo.list_records() if c.record_id == f"draft-{run2.run_id}"
    ]
    assert len(fail_drafts) == 1
    assert secret not in fail_drafts[0].body
    assert "Сбой с секретом" in fail_drafts[0].body


def test_record_review_saves_exact_quote_and_reads_file_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """record_review атомарно сохраняет точную цитату (отличную от body) и читает файл 1 раз."""
    svc = _setup(tmp_path)
    chk = svc.precheck(query="Опыт палитры", executor="alice", worktree="wt-a")

    reads = 0
    orig_read_bytes = Path.read_bytes

    def counted_read_bytes(self: Path) -> bytes:
        nonlocal reads
        if self.name == "sample.md":
            reads += 1
        return orig_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", counted_read_bytes)
    rec = svc.record_review(
        title="Обзор с отдельной цитатой",
        body="Краткое резюме своими словами без копии строки.",
        source_path="docs/research/sample.md",
        locator="line:3",
        quote="Условия: синтетика.",
        limitations="только синтетика",
        check_id=chk.check_id,
    )
    assert reads == 1
    with svc.ledger_store._managed_conn() as conn:
        cit = conn.execute(
            "SELECT quote, source_sha256, verified FROM citations WHERE record_id = ?",
            (rec.record_id,),
        ).fetchone()
        ver = conn.execute(
            "SELECT source_sha256 FROM record_versions WHERE record_id = ? AND version = 1",
            (rec.record_id,),
        ).fetchone()
    assert cit is not None
    assert str(cit["quote"]) == "Условия: синтетика."
    assert int(cit["verified"]) == 1
    assert str(cit["source_sha256"]) == str(ver["source_sha256"])


def _seed_ab_runs(tmp_path: Path) -> tuple[MemoryService, dict, str, str]:
    svc = _setup(tmp_path)
    res = {
        "executor": "alice",
        "measurements": {"acc": 0.9},
        "conclusion": "done",
        "limitations": [],
        "dead_ends": [],
        "next_question": "next",
    }
    proto_a = _make_proto("Один вопрос", "same-m", 48)
    run_a = svc.register_run(protocol=proto_a, executor="alice", worktree="wt-a")
    svc.finish_run(run_id=run_a.run_id, result=res)
    proto_b = {**proto_a, "budget": {"runs": 2}, "diff_description": "другой бюджет"}
    run_b = svc.register_run(protocol=proto_b, executor="alice", worktree="wt-a")
    svc.finish_run(run_id=run_b.run_id, result=res)
    return svc, proto_a, run_a.run_id, run_b.run_id


def test_valid_reproduction_ignores_other_similar_budget_without_diff(tmp_path: Path) -> None:
    """Явное валидное воспроизведение A не требует diff от похожего опыта B."""
    from research_memory.generated.enums import CheckDecision
    svc, proto_a, run_a_id, _ = _seed_ab_runs(tmp_path)
    repro = {**proto_a, "reproduces_run_id": run_a_id, "reason": "повторная проверка A"}
    chk = svc.precheck(query=repro["question"], protocol=repro, executor="bob", worktree="wt-b")
    assert chk.decision is CheckDecision.REPRODUCE
    run_a2 = svc.register_run(
        protocol=repro, executor="bob", worktree="wt-b", check_id=chk.check_id
    )
    assert run_a2.reproduces_run_id == run_a_id

    # Пока A2 активен, active имеет приоритет над valid_repro
    chk_active = svc.precheck(
        query=repro["question"], protocol=repro, executor="carol", worktree="wt-c"
    )
    assert chk_active.decision is CheckDecision.DUPLICATE_ACTIVE


def test_fake_or_foreign_reproduces_id_never_gives_reproduce(tmp_path: Path) -> None:
    """Выдуманный или чужой reproduces_run_id не даёт решение REPRODUCE."""
    from research_memory.generated.enums import CheckDecision
    svc, proto_a, _, run_b_id = _seed_ab_runs(tmp_path)
    for bad_ref in ("run-nonexistent", run_b_id):
        repro_bad = {
            **proto_a,
            "reproduces_run_id": bad_ref,
            "reason": "попытка с чужой ссылкой",
        }
        chk = svc.precheck(
            query=repro_bad["question"], protocol=repro_bad, executor="bob", worktree="wt-b"
        )
        assert chk.decision is not CheckDecision.REPRODUCE
