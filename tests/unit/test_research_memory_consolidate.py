"""Юнит-тесты детерминированной консолидации истории (gf#944)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from test_research_memory_history import _git, _make_git_repo

if TYPE_CHECKING:
    from research_memory.generated.enums import Verdict


def _make_synthetic_archive(tmp_path: Path) -> tuple[Path, Path]:
    repo = _make_git_repo(tmp_path, "repo")
    research = repo / "docs" / "research"
    tasks = repo / "docs" / "tasks"
    journal = repo / "docs" / "journal"
    for d in (research, tasks, journal):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Исследовательский отчёт с двумя версиями (один общий фрагмент + новый вывод)
    study = research / "gf863-results.md"
    shared_para = "Условия: 48 планов ResPlan/val, CPU, один запуск на вариант."
    study.write_text(
        "# GF863 · Что выдержало проверку\n\n"
        f"{shared_para}\n\n"
        "| N | Метод | Тройки / 48 | Валидны |\n"
        "|---:|---|---:|---:|\n"
        "| 3 | Независимо | 1 | 60,42% |\n"
        "| 3 | DPP | 2 | 68,06% |\n"
        "| 4 | Независимо | 7 | 60,42% |\n"
        "| 4 | DPP | 4 | 62,50% |\n"
        "| 8 | Независимо | 34 | 52,34% |\n"
        "| 8 | DPP | 27 | 47,14% |\n",
        encoding="utf-8",
    )

    # 2. Сырой JSON и CSV
    (research / "yard-plans.json").write_text(
        json.dumps({"items": [{"id": i, "w": 10 + i} for i in range(5)]}),
        encoding="utf-8",
    )
    (research / "metrics.csv").write_text("run,val\nr1,0.5\nr2,0.8\n", encoding="utf-8")

    # 3. Служебный шаблон, задача, журнал, реестр
    (tasks / "gf-0100.md").write_text(
        "# gf#100 — Служебная задача\n\n"
        "> Верх файла — из GitHub, снят 2026-12-29.\n\n"
        "Поле=**Состояние**, Значение=OPEN\n\n"
        "Локальный повтор: воспроизведён.\n\n"
        "Цель задачи — проверить порядок запуска локальных проверок.\n",
        encoding="utf-8",
    )
    (journal / "INSIGHTS.md").write_text(
        "# Инсайты\n\n- Всегда проверять границы осей.\n",
        encoding="utf-8",
    )
    (tasks / "INDEX.md").write_text(
        "# Индекс задач\n\n| id | title |\n|---|---|\n| 100 | test |\n", encoding="utf-8"
    )

    # 4. Повреждённый JSON (ошибка разбора — обязан быть скрыт в консолидации)
    (research / "broken.json").write_text("{broken", encoding="utf-8")

    # Архивный удалённый отчёт (есть в history/consolidated, отсутствует в основном индексе)
    archived = research / "archived-dpp.md"
    archived.write_text(
        "# Архивный отчёт ArchivedDppToken\n\nDPP на 48 планах: 27 против 34.\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")

    # Вторая версия: общий абзац НЕ изменился, добавлен новый вывод; архивный отчёт удалён
    archived.unlink()
    study.write_text(
        study.read_text(encoding="utf-8")
        + "\nПри N=8 независимая генерация дала 34 против 27 у DPP.\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    state_dir = tmp_path / "state"
    from research_memory.history import import_history

    import_history(state_dir=state_dir, repo_root=repo)
    return repo, state_dir


def test_consolidation_deduplicates_versions_groups_budgets_and_separates_classes(
    tmp_path: Path,
) -> None:
    from research_memory.consolidate import (
        build_consolidation,
        get_consolidation_report,
        search_consolidated,
    )

    _repo, state_dir = _make_synthetic_archive(tmp_path)
    hist_mtime_before = (state_dir / "history.sqlite3").stat().st_mtime_ns

    res = build_consolidation(state_dir)
    assert res.db_size_bytes > 0
    assert (state_dir / "consolidated.sqlite3").is_file()
    # history.sqlite3 НЕ изменялась (строго read_only)
    assert (state_dir / "history.sqlite3").stat().st_mtime_ns == hist_mtime_before

    rep = get_consolidation_report(state_dir)
    assert rep.unique_candidates < rep.active_cards_seen
    assert rep.deduplicated_version_dups >= 1
    assert rep.hidden_skipped_or_error >= 1
    assert rep.source_history_fingerprint
    assert rep.by_material_class.get("substantive_experiment", 0) >= 3
    assert rep.by_material_class.get("raw_data", 0) >= 1
    assert rep.by_material_class.get("task", 0) >= 1
    assert rep.by_material_class.get("journal", 0) >= 1
    assert rep.by_material_class.get("registry", 0) >= 1
    assert rep.experiment_groups_count >= 1

    # Поиск находит DPP и все три бюджета видны раздельно
    hits = search_consolidated(state_dir, "DPP", limit=10)
    assert hits
    assert all(h.source_id.startswith("history:") for h in hits)
    joined = " ".join(f"{h.title} {h.snippet}" for h in hits)
    for token in ("3", "4", "8", "27", "34"):
        assert token in joined

    # Повторная сборка детерминирована
    rep2 = get_consolidation_report(state_dir)
    assert rep.model_dump() == rep2.model_dump()


def test_consolidation_atomic_swap_preserves_previous_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import research_memory.consolidate
    from research_memory.consolidate import build_consolidation, get_consolidation_report

    _repo, state_dir = _make_synthetic_archive(tmp_path)
    build_consolidation(state_dir)
    prev_report = get_consolidation_report(state_dir)
    prev_bytes = (state_dir / "consolidated.sqlite3").read_bytes()

    # Имитируем сбой во время записи новой проекции
    orig_write = research_memory.consolidate._write_projection_atomic

    def _boom(*args, **kwargs):
        raise RuntimeError("simulated build crash")

    monkeypatch.setattr(research_memory.consolidate, "_write_projection_atomic", _boom)
    with pytest.raises(RuntimeError, match="simulated build crash"):
        build_consolidation(state_dir)
    monkeypatch.setattr(research_memory.consolidate, "_write_projection_atomic", orig_write)

    assert (state_dir / "consolidated.sqlite3").read_bytes() == prev_bytes
    assert get_consolidation_report(state_dir).model_dump() == prev_report.model_dump()


def _mark_skipped_pilot(state_dir: Path, rel_path: str) -> None:
    conn = sqlite3.connect(state_dir / "history.sqlite3")
    try:
        conn.execute(
            "UPDATE parse_outcomes SET status = 'skipped_pilot' "
            "WHERE sha256 IN (SELECT sha256 FROM locations WHERE path = ?)",
            (rel_path,),
        )
        conn.commit()
    finally:
        conn.close()


def test_consolidation_hides_skipped_pilot_and_keeps_service_compatible(tmp_path: Path) -> None:
    from research_memory.consolidate import build_consolidation, search_consolidated
    from research_memory.service import MemoryService

    repo, state_dir = _make_synthetic_archive(tmp_path)
    svc = MemoryService(repo_root=repo, state_dir=state_dir)
    svc.build_index()

    # Без consolidated.sqlite3 render_context и precheck работают как раньше
    ctx_no_cons = svc.render_context("DPP", limit=3)
    assert "Сводка кандидатов" not in ctx_no_cons

    # Помечаем broken.json как error уже есть; имитируем skipped_pilot на metrics.csv
    _mark_skipped_pilot(state_dir, "docs/research/metrics.csv")

    build_consolidation(state_dir)
    csv_hits = search_consolidated(state_dir, "r2 0.8", limit=10)
    assert not any(h.path == "docs/research/metrics.csv" for h in csv_hits)

    # После сборки render_context включает сводку кандидатов ДО блока сырых history:
    ctx = svc.render_context("ArchivedDppToken DPP 27 34", limit=3)
    assert "кандидаты" in ctx.lower()
    assert "Сводка кандидатов" in ctx
    if "Дополнение из архива истории" in ctx:
        assert ctx.index("Сводка кандидатов") < ctx.index("Дополнение из архива истории")

    # exclude_paths уважается
    ctx_excl = svc.render_context(
        "ArchivedDppToken DPP 27 34",
        limit=3,
        exclude_paths={"docs/research/archived-dpp.md"},
    )
    assert "docs/research/archived-dpp.md" not in ctx_excl

    # precheck включает блок сводки кандидатов, сохраняет matched_* и не дублирует путь
    chk = svc.precheck(query="ArchivedDppToken DPP 27 34", executor="test", worktree="wt")
    assert "кандидаты" in chk.context_text.lower()
    assert "docs/research/archived-dpp.md" in chk.matched_paths
    assert any(sid.startswith("history:") for sid in chk.matched_source_ids)
    assert chk.context_text.count("docs/research/archived-dpp.md") == 1


def test_consolidation_cli(tmp_path: Path) -> None:
    _repo, state_dir = _make_synthetic_archive(tmp_path)
    for args in (
        ["build", "--state-dir", str(state_dir), "--json"],
        ["report", "--state-dir", str(state_dir), "--json"],
        ["search", "--state-dir", str(state_dir), "--query", "DPP", "--limit", "5", "--json"],
    ):
        proc = subprocess.run(  # noqa: S603
            [sys.executable, "-m", "research_memory.consolidate", *args],
            capture_output=True,
            text=True,
            timeout=60,
            check=True,
        )
        assert json.loads(proc.stdout) is not None


def test_qa_material_class_and_broken_extra_json() -> None:
    from research_memory.consolidate_models import CardExtraPayload, RawHistoryCardRow
    from research_memory.consolidate_rules import classify_material_class, consolidate_row_batch

    empty = CardExtraPayload()
    # task/journal/registry/template НЕ должны попадать в substantive_experiment по kind=experiment
    assert (
        classify_material_class(
            path="docs/tasks/gf-0999.md",
            kind="experiment",
            body="Описание эксперимента в задаче.",
            extra=empty,
        )
        == "task"
    )
    assert (
        classify_material_class(
            path="docs/journal/INSIGHTS.md",
            kind="experiment",
            body="Заметка про опыт.",
            extra=empty,
        )
        == "journal"
    )
    assert (
        classify_material_class(
            path="docs/tasks/INDEX.md",
            kind="experiment",
            body="Реестр.",
            extra=empty,
        )
        == "registry"
    )
    assert (
        classify_material_class(
            path="docs/research/note.md",
            kind="experiment",
            body="Поле=**Состояние**, Значение=OPEN",
            extra=empty,
        )
        == "service_template"
    )
    # Сырая строка CSV/JSON с kind=experiment без comparison_type остаётся raw_data
    assert (
        classify_material_class(
            path="docs/research/raw.json",
            kind="experiment",
            body='{"a": 1}',
            extra=empty,
        )
        == "raw_data"
    )
    # Структурированное сравнение JSON попадает в substantive_experiment
    assert (
        classify_material_class(
            path="docs/research/gf863-dpp-summary.json",
            kind="experiment",
            body='{"dpp": 27}',
            extra=CardExtraPayload(comparison_type="json_budget", budget="8"),
        )
        == "substantive_experiment"
    )

    # Битый extra_json НЕ проглатывается молча
    bad_row = RawHistoryCardRow(
        card_id="hc-bad",
        sha256="a" * 64,
        path="docs/research/x.md",
        kind="claim",
        verdict="candidate",
        evidence_class="candidate",
        topic="architecture",
        title="t",
        body="b",
        locator="line:1-1",
        conditions="",
        outcome="",
        limitations="",
        issues_json="[]",
        extra_json="{broken",
        is_current=True,
    )
    with pytest.raises(ValueError, match="extra_json"):
        consolidate_row_batch([bad_row], {})


def test_qa_stale_projection_detected_and_verification_export(tmp_path: Path) -> None:
    from research_memory.consolidate import (
        build_consolidation,
        export_verification_queue,
        get_consolidation_report,
        search_consolidated,
    )
    from research_memory.generated.enums import RefusalCode
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal
    from research_memory.verification_models import VerificationInputItem

    repo, state_dir = _make_synthetic_archive(tmp_path)
    svc = MemoryService(repo_root=repo, state_dir=state_dir)
    svc.build_index()
    build_consolidation(state_dir)

    # 1. Экспорт очереди проверки возвращает валидные VerificationInputItem с точным текстом
    items = export_verification_queue(state_dir, limit=5)
    assert items
    assert all(isinstance(it, VerificationInputItem) for it in items)
    assert all(it.locator.startswith("line:") for it in items)
    assert len({it.id for it in items}) == len(items)
    out_file = tmp_path / "verify-queue.json"
    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.consolidate",
            "export",
            "--state-dir",
            str(state_dir),
            "--output",
            str(out_file),
            "--limit",
            "5",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    exported = json.loads(out_file.read_text(encoding="utf-8"))
    assert len(exported) == len(items)
    assert set(exported[0].keys()) == {"id", "source_sha256", "locator", "text"}

    # 2. После изменения статуса в history.sqlite3 проекция считается устаревшей
    _mark_skipped_pilot(state_dir, "docs/research/metrics.csv")

    with pytest.raises(MemoryRefusal) as err:
        get_consolidation_report(state_dir)
    assert err.value.code is RefusalCode.PRECHECK_STALE

    with pytest.raises(MemoryRefusal) as err2:
        search_consolidated(state_dir, "DPP", limit=5)
    assert err2.value.code is RefusalCode.PRECHECK_STALE

    # В render_context показывается явное предупреждение об устаревании и fallback в историю
    ctx = svc.render_context("ArchivedDppToken DPP", limit=3)
    assert "устарела" in ctx.lower()
    assert "Дополнение из архива истории" in ctx


def test_c20_extra_payload_strict_and_corrupt_projection_fallback(tmp_path: Path) -> None:
    from pydantic import ValidationError

    from research_memory.consolidate import build_consolidation, search_consolidated
    from research_memory.consolidate_models import CardExtraPayload
    from research_memory.consolidate_rules import classify_material_class
    from research_memory.service import MemoryService

    # Нерелевантные поля игнорируются, неправильные типы отвергаются strict-режимом
    ok = CardExtraPayload.model_validate(
        {"comparison_type": "json_budget", "budget": "8", "heading": "H", "row_num": 3}
    )
    assert ok.comparison_type == "json_budget"
    assert ok.budget == "8"
    with pytest.raises(ValidationError):
        CardExtraPayload.model_validate({"comparison_type": 123})
    with pytest.raises(ValidationError):
        CardExtraPayload.model_validate({"budget": 8})

    assert (
        classify_material_class(
            path="docs/research/a.json",
            kind="experiment",
            body="{}",
            extra=ok,
        )
        == "substantive_experiment"
    )

    # Поиск consolidated возвращает только substantive_experiment / substantive_claim
    repo, state_dir = _make_synthetic_archive(tmp_path)
    svc = MemoryService(repo_root=repo, state_dir=state_dir)
    svc.build_index()
    build_consolidation(state_dir)
    non_subst = search_consolidated(state_dir, "Состояние OPEN Служебная", limit=10)
    assert all(
        h.path not in ("docs/tasks/gf-0100.md", "docs/tasks/INDEX.md", "docs/journal/INSIGHTS.md")
        for h in non_subst
    )

    # Повреждённая consolidated.sqlite3 не рушит precheck/render_context
    (state_dir / "consolidated.sqlite3").write_bytes(b"not-a-sqlite-db")
    chk = svc.precheck(query="ArchivedDppToken DPP", executor="test", worktree="wt")
    assert "повреждена" in chk.context_text.lower() or "устарела" in chk.context_text.lower()
    assert "Дополнение из архива истории" in chk.context_text


def test_non_research_path_filter_in_search_and_export(tmp_path: Path) -> None:
    from research_memory.consolidate import (
        build_consolidation,
        export_verification_queue,
        search_consolidated,
    )
    from research_memory.consolidate_rules import is_non_research_path

    for excluded in (
        "docs/agents/code.md",
        "docs/shared/SDD.md",
        "docs/examples/tasks/g-0012.md",
        "docs/research-memory/README.md",
        "docs/README.md",
        "docs/WHY.md",
        "docs/clean-contour.md",
        "docs/clean-contour-extra.md",
        "docs/dev-plan.md",
        "docs/plan.md",
    ):
        assert is_non_research_path(excluded), excluded
    for allowed in (
        "docs/research/gf863-results.md",
        "docs/datasets.md",
        "docs/papers.md",
        "docs/decisions.md",
    ):
        assert not is_non_research_path(allowed), allowed

    repo, state_dir = _make_synthetic_archive(tmp_path)
    (repo / "docs" / "agents").mkdir(parents=True, exist_ok=True)
    (repo / "docs" / "examples").mkdir(parents=True, exist_ok=True)
    (repo / "docs" / "agents" / "code.md").write_text(
        "# Правила агента FilterTokenUnique\n\nСлужебный регламент FilterTokenUnique.\n",
        encoding="utf-8",
    )
    (repo / "docs" / "examples" / "sample.md").write_text(
        "# Пример задачи FilterTokenUnique\n\nУчебный пример FilterTokenUnique.\n",
        encoding="utf-8",
    )
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "add agents and examples")
    from research_memory.history import import_history

    import_history(state_dir=state_dir, repo_root=repo)
    build_consolidation(state_dir)

    assert search_consolidated(state_dir, "FilterTokenUnique", limit=10) == []
    exported = export_verification_queue(state_dir, limit=50)
    assert exported
    assert all(it.id for it in exported)


def test_c18_consolidate_repository_separates_driver_from_rules() -> None:
    from test_research_memory_history import _assert_no_direct_driver_access

    _assert_no_direct_driver_access(
        "consolidate_repository.py",
        {
            "read_history_fingerprint",
            "read_hidden_count",
            "_read_best_paths_by_sha",
            "iter_active_extracted_batches",
            "read_export_candidates",
            "read_search_rows",
        },
    )


def _setup_evovec_two_versions(tmp_path: Path) -> tuple[Path, Path, str, str]:
    """Синтетический архив EvoVec: v1 (устаревшая строка 24% + соседняя) и v2 (исправленная 31%)."""
    from research_memory.consolidate import build_consolidation
    from research_memory.history import import_history

    repo = tmp_path / "repo_evovec"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Tester")
    doc = repo / "docs" / "research" / "evovec.md"
    doc.parent.mkdir(parents=True)
    v1_text = (
        "# Отчёт EvoVec\n\n"
        "Результат EvoVec устаревший прогон дал 24% точности.\n\n"
        "Соседняя строка EvoVec: стабильная настройка сетки.\n"
    )
    doc.write_text(v1_text, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "evovec v1")
    v1_sha = hashlib.sha256(v1_text.encode("utf-8")).hexdigest()

    v2_text = (
        "# Отчёт EvoVec\n\n"
        "Результат EvoVec исправленный прогон дал 31% точности.\n\n"
        "Соседняя строка EvoVec: стабильная настройка сетки.\n"
    )
    doc.write_text(v2_text, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "evovec v2")
    v2_sha = hashlib.sha256(v2_text.encode("utf-8")).hexdigest()

    state_dir = tmp_path / "state_evovec"
    import_history(state_dir=state_dir, repo_root=repo)
    build_consolidation(state_dir)
    return repo, state_dir, v1_sha, v2_sha


def _record_verdict_row(
    state_dir: Path, *, item_id: str, sha256: str, locator: str, verdict: Verdict
) -> None:
    from research_memory.verification_repository import VerificationRepository

    repo = VerificationRepository(state_dir)
    repo.initialize()
    repo.append_decision(
        item_id=item_id,
        cache_key=f"ck-{sha256[:12]}-{locator}",
        source_sha256=sha256,
        locator=locator,
        verdict=verdict,
        author="reviewer",
        reason=f"оценка {verdict.value}",
        created_at="2026-12-29T22:00:00Z",
    )


def _find_card_locator(state_dir: Path, needle: str, sha256: str) -> str:
    import sqlite3

    conn = sqlite3.connect(str(state_dir / "history.sqlite3"))
    rows = conn.execute(
        "SELECT locator, body, quote FROM cards WHERE sha256 = ?", (sha256,)
    ).fetchall()
    conn.close()
    for loc, body, quote in rows:
        if needle in str(body) or needle in str(quote):
            return str(loc)
    raise AssertionError(f"не найдена карточка с '{needle}' в sha={sha256[:12]}")


def _prepare_superseded_evovec(tmp_path: Path) -> tuple[Path, str, str, str]:
    from research_memory.generated.enums import Verdict
    _repo, state_dir, v1_sha, v2_sha = _setup_evovec_two_versions(tmp_path)
    obsolete_loc = _find_card_locator(state_dir, "24%", v1_sha)
    _record_verdict_row(
        state_dir,
        item_id="evo-v1-24",
        sha256=v1_sha,
        locator=obsolete_loc,
        verdict=Verdict.SUPERSEDED,
    )
    return state_dir, v1_sha, v2_sha, obsolete_loc


def test_superseded_fragment_excluded_from_search_and_consolidated_but_kept_in_archive(
    tmp_path: Path,
) -> None:
    """Устаревший фрагмент (sha+locator) скрыт в history/consolidated search, но читается в show."""
    from research_memory.consolidate import search_consolidated
    from research_memory.history_service import get_history_source, search_history

    state_dir, v1_sha, v2_sha, _obsolete_loc = _prepare_superseded_evovec(tmp_path)

    hist_hits = search_history(state_dir, "EvoVec", limit=10)
    cons_hits = search_consolidated(state_dir, "EvoVec", limit=10)
    assert all("24%" not in h.snippet for h in hist_hits), hist_hits
    assert any("31%" in h.snippet for h in hist_hits), hist_hits
    assert any("сетки" in h.snippet for h in hist_hits), hist_hits
    assert all("24%" not in h.snippet for h in cons_hits), cons_hits
    assert any("31%" in h.snippet for h in cons_hits), cons_hits

    raw = get_history_source(state_dir, f"history:{v1_sha}")
    assert "24%" in raw["body"]
    assert v2_sha != v1_sha


def test_re_evaluation_after_superseded_restores_candidate_and_keeps_both_decisions(
    tmp_path: Path,
) -> None:
    """Новое решение insufficient после superseded возвращает фрагмент кандидатом."""
    from research_memory.generated.enums import EvidenceClass, Verdict
    from research_memory.history_service import search_history
    from research_memory.verification_repository import VerificationRepository

    state_dir, v1_sha, _v2_sha, obsolete_loc = _prepare_superseded_evovec(tmp_path)
    assert all("24%" not in h.snippet for h in search_history(state_dir, "EvoVec", limit=10))

    _record_verdict_row(
        state_dir, item_id="evo-v1-24", sha256=v1_sha, locator=obsolete_loc,
        verdict=Verdict.INSUFFICIENT,
    )
    hits = search_history(state_dir, "EvoVec", limit=10)
    restored = [h for h in hits if "24%" in h.snippet]
    assert restored, hits
    assert all(h.evidence_class is EvidenceClass.CANDIDATE for h in restored)
    vrepo = VerificationRepository(state_dir)
    decisions = vrepo.fetch_stats()["decisions_total"]
    assert decisions == 2


def test_missing_or_corrupted_verification_db_behavior(tmp_path: Path) -> None:
    """Без verification.sqlite3 архив доступен без создания файла; битый даёт отказ."""
    from research_memory.consolidate import search_consolidated
    from research_memory.generated.enums import RefusalCode
    from research_memory.history_service import search_history
    from research_memory.state import MemoryRefusal

    _repo, state_dir, _v1_sha, _v2_sha = _setup_evovec_two_versions(tmp_path)
    ver_db = state_dir / "verification.sqlite3"
    assert not ver_db.exists()
    assert search_history(state_dir, "EvoVec", limit=5)
    assert search_consolidated(state_dir, "EvoVec", limit=5)
    assert not ver_db.exists()

    ver_db.write_bytes(b"not a sqlite database")
    for fn in (search_history, search_consolidated):
        with pytest.raises(MemoryRefusal) as exc_info:
            fn(state_dir, "EvoVec", limit=5)
        assert exc_info.value.code is RefusalCode.INDEX_UNREADABLE
        assert "verification.sqlite3" in exc_info.value.message

    ver_db.unlink()
    from research_memory.verification_repository import VerificationRepository

    vrepo = VerificationRepository(state_dir)
    vrepo.initialize()
    conn = sqlite3.connect(str(ver_db))
    conn.execute(
        "INSERT INTO decisions "
        "(item_id, cache_key, source_sha256, locator, verdict, author, reason, created_at) "
        "VALUES ('x','ck','sha','line:1','bogus_verdict','a','r','2026-12-29T00:00:00Z')"
    )
    conn.commit()
    conn.close()
    with pytest.raises(MemoryRefusal) as exc_info:
        search_history(state_dir, "EvoVec", limit=5)
    assert exc_info.value.code is RefusalCode.INDEX_UNREADABLE
    assert "bogus_verdict" in exc_info.value.message
