"""Сценарии ядра research_memory из openspec/specs/research-memory/spec.md."""

from __future__ import annotations

import concurrent.futures
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _sample_protocol(
    *,
    question: str = "Даёт ли DPP больше строгих троек?",
    method: str = "dpp-logdet",
    dataset_split: str = "ResPlan/val-48",
    seed: int = 863,
    diff_description: str | None = None,
    reproduces_run_id: str | None = None,
    reason: str | None = None,
    retry_of_run_id: str | None = None,
) -> dict:
    payload: dict = {
        "question": question,
        "method": method,
        "code_revision": "ba85490d",
        "dataset_split": dataset_split,
        "weights": "multi-135788",
        "settings": {"budget": 8, "temp": 0.8},
        "metrics": ["strict_triples", "fgw"],
        "budget": {"plans": 48, "attempts": 8},
        "seed": seed,
    }
    if diff_description is not None:
        payload["diff_description"] = diff_description
    if reproduces_run_id is not None:
        payload["reproduces_run_id"] = reproduces_run_id
    if reason is not None:
        payload["reason"] = reason
    if retry_of_run_id is not None:
        payload["retry_of_run_id"] = retry_of_run_id
    return payload


def _git(repo: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=repo,
        check=True,
        capture_output=True,
    )


def _init_git_branch(repo: Path, branch: str, rel: str, content: str) -> None:
    _git(repo, "checkout", "-B", branch)
    dest = repo / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(content, encoding="utf-8")
    _git(repo, "add", rel)
    _git(
        repo, "-c", "user.name=rm", "-c", "user.email=rm@local",
        "commit", "--allow-empty", "-m", branch,
    )


def test_inventory_deduplicates_across_branches_and_reports_missing_archive(tmp_path):
    from research_memory.inventory import build_inventory

    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    text = "# Report\n\nSame evidence content.\n"
    _init_git_branch(repo, "branch-a", "docs/research/shared.md", text)
    _init_git_branch(repo, "branch-b", "docs/research/shared.md", text)
    missing_archive = tmp_path / "no-such-archive.tar.zst"

    first = build_inventory(repo_root=repo, archives=[missing_archive])
    second = build_inventory(repo_root=repo, archives=[missing_archive])
    assert first.model_dump() == second.model_dump()

    matches = [item for item in first.items if "shared.md" in " ".join(item.locations)]
    assert len(matches) == 1
    assert len(matches[0].locations) >= 2
    assert any(str(missing_archive) in gap for gap in first.missing_archives)


def test_inventory_and_build_read_sibling_worktree_and_zip_archive(tmp_path):
    import zipfile

    from research_memory.inventory import build_inventory

    repo_a = tmp_path / "a"
    repo_a.mkdir()
    _git(repo_a, "init")
    _init_git_branch(repo_a, "main", "docs/research/base.md", "# Base\n\nInitial doc.\n")
    repo_b = tmp_path / "b"
    _git(repo_a, "worktree", "add", "--detach", str(repo_b), "HEAD")
    uncommitted = repo_b / "docs" / "research" / "elsewhere.md"
    uncommitted.parent.mkdir(parents=True, exist_ok=True)
    uncommitted.write_text(
        "# Elsewhere\n\nUnique marker AmphiteatrumCinnabar in sibling worktree.\n",
        encoding="utf-8",
    )

    zip_path = tmp_path / "bundle.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("docs/research/from_zip.md", "# FromZip\n\nArchived marker ZephyrObsidian.\n")

    bad_archive = tmp_path / "unsupported.rar"
    bad_archive.write_bytes(b"not a supported archive")

    inv = build_inventory(repo_root=repo_a, archives=[zip_path, bad_archive])
    all_locs = " ".join(loc for item in inv.items for loc in item.locations)
    assert "elsewhere.md" in all_locs
    assert "from_zip.md" in all_locs
    assert any("unsupported.rar" in gap for gap in inv.missing_archives)

    svc = _built_mini_service(repo_a, tmp_path / "rm")
    hits = svc.search("AmphiteatrumCinnabar", limit=5)
    assert any("elsewhere.md" in h.path for h in hits)


def test_same_named_sibling_worktrees_get_unique_source_ids(tmp_path):
    primary = tmp_path / "main" / "gen-facade"
    primary.mkdir(parents=True)
    _git(primary, "init")
    _init_git_branch(primary, "main", "docs/research/note.md", "# Note\n\nPrimary version.\n")

    wt1 = tmp_path / "p1" / "gen-facade"
    wt2 = tmp_path / "p2" / "gen-facade"
    wt1.parent.mkdir(parents=True)
    wt2.parent.mkdir(parents=True)
    _git(primary, "worktree", "add", "--detach", str(wt1), "HEAD")
    _git(primary, "worktree", "add", "--detach", str(wt2), "HEAD")

    (wt1 / "docs" / "research" / "note.md").write_text(
        "# Note\n\nUniqueTokenAlpha from wt1.\n", encoding="utf-8"
    )
    (wt2 / "docs" / "research" / "note.md").write_text(
        "# Note\n\nUniqueTokenBeta from wt2.\n", encoding="utf-8"
    )

    svc = _built_mini_service(primary, tmp_path / "rm")
    hits_a = svc.search("UniqueTokenAlpha", limit=5)
    hits_b = svc.search("UniqueTokenBeta", limit=5)
    assert any("note.md" in h.path for h in hits_a)
    assert any("note.md" in h.path for h in hits_b)
    assert {h.source_id for h in hits_a} != {h.source_id for h in hits_b}


def test_card_without_sha256_or_broken_locator_stays_candidate(tmp_path):
    import json

    from research_memory.generated.enums import Verdict

    repo, _ = _make_research_repo(tmp_path, "doc.md", "# Title\n\nReal line two.\n")
    cards_dir = repo / "docs" / "research-memory"
    cards_dir.mkdir(parents=True)
    (cards_dir / "memory_cards.json").write_text(
        json.dumps({
            "schema_version": "1.0.0",
            "cards": [
                {
                    "record_id": "card-no-sha",
                    "kind": "claim",
                    "verdict": "verified",
                    "evidence_class": "proven_fact",
                    "topic": "architecture",
                    "title": "No sha",
                    "body": "Missing sha256",
                    "source_path": "docs/research/doc.md",
                    "locator": "line:2",
                    "quote": "Real line two.",
                    "applicability": "literature",
                    "revision_trigger": "update",
                },
                {
                    "record_id": "card-broken-loc",
                    "kind": "claim",
                    "verdict": "verified",
                    "evidence_class": "proven_fact",
                    "topic": "architecture",
                    "title": "Broken locator",
                    "body": "Bad line range",
                    "source_path": "docs/research/doc.md",
                    "locator": "line:broken",
                    "quote": "Real line two.",
                    "source_sha256": "0" * 64,
                    "applicability": "literature",
                    "revision_trigger": "update",
                },
            ],
        }),
        encoding="utf-8",
    )
    svc = _built_mini_service(repo, tmp_path / "rm")
    assert svc.get_record("card-no-sha").verdict is Verdict.CANDIDATE
    assert svc.get_record("card-broken-loc").verdict is Verdict.CANDIDATE


def test_reimport_card_preserves_version_and_changes_create_new_version(tmp_path):
    import hashlib
    import json

    from research_memory.generated.enums import Verdict

    repo, src = _make_research_repo(tmp_path, "doc.md", "# Title\n\nVerified line.\n")
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    cards_dir = repo / "docs" / "research-memory"
    cards_dir.mkdir(parents=True)
    card = {
        "record_id": "card-v",
        "kind": "claim",
        "verdict": "verified",
        "evidence_class": "proven_fact",
        "topic": "architecture",
        "title": "Versioned card",
        "body": "Initial body",
        "source_path": "docs/research/doc.md",
        "locator": "line:3",
        "quote": "Verified line.",
        "source_sha256": sha,
        "applicability": "literature",
        "revision_trigger": "update",
    }
    cards_file = cards_dir / "memory_cards.json"
    cards_file.write_text(json.dumps({"schema_version": "1.0.0", "cards": [card]}))

    svc = _built_mini_service(repo, tmp_path / "rm")
    assert svc.get_record("card-v").version == 1
    assert svc.get_record("card-v").verdict is Verdict.VERIFIED

    # Повторный импорт той же карточки не наращивает версию
    svc.build_index()
    assert svc.get_record("card-v").version == 1

    # Изменение текста наращивает версию и сохраняет историю
    card["body"] = "Updated body"
    cards_file.write_text(json.dumps({"schema_version": "1.0.0", "cards": [card]}))
    svc.build_index()
    updated = svc.get_record("card-v")
    assert updated.version == 2
    assert updated.body == "Updated body"

    # Изменение только версии файла (source_sha256) при той же цитате наращивает версию
    src.write_text("# Title\n\nVerified line.\nExtra v2 line.\n", encoding="utf-8")
    card["source_sha256"] = hashlib.sha256(src.read_bytes()).hexdigest()
    cards_file.write_text(json.dumps({"schema_version": "1.0.0", "cards": [card]}))
    svc.build_index()
    assert svc.get_record("card-v").version == 3


@pytest.fixture
def mini_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "mini-repo"
    (repo / "docs" / "research").mkdir(parents=True)
    (repo / "docs" / "research" / "gf863-results.md").write_text(
        "# GF863 · Что выдержало проверку\n\nDPP 27/48 против 34/48 при N=8.\n",
        encoding="utf-8",
    )
    (repo / "docs" / "styles-research.md").write_text(
        "# Каталог 12 стилей\n\nПалитра OKLCH для частных домов.\n",
        encoding="utf-8",
    )
    return repo


def test_external_recommendation_stays_candidate_with_contradiction(tmp_path, mini_repo):
    from research_memory.generated.enums import EvidenceClass, LinkKind, RecordKind, Verdict
    from research_memory.service import MemoryService

    svc = MemoryService(repo_root=mini_repo, state_dir=tmp_path / "rm")
    svc.build_index()

    rec = svc.add_record(
        kind=RecordKind.CLAIM,
        title="Рекомендация по цвету из аннотации",
        body="Использовать яркий акцент на 30% стены.",
        evidence_class=EvidenceClass.RECOMMENDATION,
        source_path="docs/research/styles.md",
        locator="line:1",
        applicability="annotation",
        revision_trigger="проверка на реальных домах",
    )
    obs = svc.add_record(
        kind=RecordKind.EXPERIMENT,
        title="Наблюдение против рекомендации",
        body="На 12 домах яркий акцент нарушает палитру 60-30-10.",
        evidence_class=EvidenceClass.OBSERVATION,
        source_path="docs/research/styles.md",
        locator="line:2",
        applicability="real_houses",
        revision_trigger="новая выборка",
    )
    svc.add_link(src_id=obs.record_id, dst_id=rec.record_id, link_kind=LinkKind.CONTRADICTS)

    fetched = svc.get_record(rec.record_id)
    assert fetched.verdict is Verdict.CANDIDATE
    assert fetched.verdict is not Verdict.VERIFIED
    links = svc.get_links(rec.record_id)
    assert any(link.link_kind is LinkKind.CONTRADICTS for link in links)


def _make_research_repo(tmp_path: Path, name: str, text: str) -> tuple[Path, Path]:
    repo = tmp_path / "repo"
    (repo / "docs" / "research").mkdir(parents=True)
    src = repo / "docs" / "research" / name
    src.write_text(text, encoding="utf-8")
    return repo, src


def test_citation_verification_refuses_missing_quote_on_version_1(tmp_path):
    from research_memory.generated.enums import RefusalCode, Verdict
    from research_memory.state import MemoryRefusal

    repo, _ = _make_research_repo(
        tmp_path, "note.md", "# Заголовок\n\nРеальная строка из версии 1.\n"
    )
    svc = _built_mini_service(repo, tmp_path / "rm")

    rec = svc.add_record(
        kind="claim",
        title="Утверждение с цитатой",
        body="Проверка цитаты",
        source_path="docs/research/note.md",
        locator="line:3",
        applicability="local",
        revision_trigger="правка источника",
    )
    def _expect_refusal(src_path: str, quote: str, loc: str, expected_code: RefusalCode) -> str:
        with pytest.raises(MemoryRefusal) as err:
            svc.verify_citation(
                record_id=rec.record_id, source_path=src_path, quote=quote, locator=loc
            )
        assert err.value.code is expected_code
        return err.value.message

    msg = _expect_refusal(
        "docs/research/note.md", "Этой цитаты нет в версии 1", "line:3",
        RefusalCode.CITATION_NOT_FOUND,
    )
    assert rec.record_id in msg
    assert svc.get_record(rec.record_id).verdict is Verdict.CANDIDATE

    ok = svc.verify_citation(
        record_id=rec.record_id,
        source_path="docs/research/note.md",
        quote="Реальная строка из версии 1.",
        locator="line:3",
    )
    assert ok.verified is True
    assert ok.source_sha256

    _expect_refusal("docs/research/note.md", "   ", "line:3", RefusalCode.CITATION_NOT_FOUND)
    _expect_refusal("../secret.txt", "anything", "line:1", RefusalCode.CITATION_SOURCE_MISSING)

    # Правка другой строки меняет SHA версии: повторная проверка должна отказать
    (repo / "docs" / "research" / "note.md").write_text(
        "# Заголовок v2\n\nРеальная строка из версии 1.\n", encoding="utf-8"
    )
    _expect_refusal(
        "docs/research/note.md", "Реальная строка из версии 1.", "line:3",
        RefusalCode.EXTERNAL_UNVERIFIED,
    )

    # Пустой сохранённый SHA не считается подтверждением
    with svc.ledger_store.transaction() as conn:
        conn.execute(
            "UPDATE record_versions SET source_sha256 = '' WHERE record_id = ?",
            (rec.record_id,),
        )
    _expect_refusal(
        "docs/research/note.md", "Реальная строка из версии 1.", "line:3",
        RefusalCode.EXTERNAL_UNVERIFIED,
    )


def test_verify_citation_enforces_exact_line_range_and_rejects_symlinks(tmp_path):
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    repo, _ = _make_research_repo(
        tmp_path,
        "gf863-results.md",
        "line 1\nline 2\n# Что выдержало проверку\nline 4\n| 8 | DPP | 27 |\n",
    )
    outside = tmp_path / "outside.md"
    outside.write_text("secret quote\n", encoding="utf-8")
    link = repo / "docs" / "research" / "link.md"
    link.symlink_to(outside)

    svc = _built_mini_service(repo, tmp_path / "rm")

    rec = svc.add_record(
        kind="experiment",
        title="DPP N=8",
        body="Проверка диапазона строк",
        source_path="docs/research/gf863-results.md",
        locator="line:5",
        applicability="ResPlan/val",
        revision_trigger="новый прогон",
    )
    # Цитата с line:3 не должна проходить проверку для locator="line:5"
    with pytest.raises(MemoryRefusal) as wrong_line_exc:
        svc.verify_citation(
            record_id=rec.record_id,
            source_path="docs/research/gf863-results.md",
            quote="Что выдержало проверку",
            locator="line:5",
        )
    assert wrong_line_exc.value.code is RefusalCode.CITATION_NOT_FOUND

    # Точная цитата в диапазоне line:5 проходит
    ok = svc.verify_citation(
        record_id=rec.record_id,
        source_path="docs/research/gf863-results.md",
        quote="| 8 | DPP | 27 |",
        locator="line:5",
    )
    assert ok.verified is True

    # Симлинк обязан отклоняться
    rec_sym = svc.add_record(
        kind="claim",
        title="Symlink test",
        body="Проверка симлинка",
        source_path="docs/research/link.md",
        locator="line:1",
        applicability="local",
        revision_trigger="none",
    )
    with pytest.raises(MemoryRefusal) as sym_exc:
        svc.verify_citation(
            record_id=rec_sym.record_id,
            source_path="docs/research/link.md",
            quote="secret quote",
            locator="line:1",
        )
    assert sym_exc.value.code is RefusalCode.CITATION_SOURCE_MISSING


def _built_mini_service(mini_repo: Path, state_dir: Path):
    from research_memory.service import MemoryService

    svc = MemoryService(repo_root=mini_repo, state_dir=state_dir)
    svc.build_index()
    return svc


def test_unreadable_index_refuses_launch_and_recovers(tmp_path, mini_repo):
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    state_dir = tmp_path / "rm"
    svc = _built_mini_service(mini_repo, state_dir)

    db_path = state_dir / "research_memory.sqlite3"
    backup = db_path.read_bytes()
    db_path.write_bytes(b"NOT A VALID SQLITE DATABASE")

    with pytest.raises(MemoryRefusal) as exc_info:
        svc.register_run(protocol=_sample_protocol(), executor="agent-1", worktree="wt-1")
    assert exc_info.value.code is RefusalCode.INDEX_UNREADABLE

    db_path.write_bytes(backup)
    hits = svc.search("DPP", limit=3)
    assert isinstance(hits, list)


def test_concurrent_registration_race_allows_only_one_active_run(tmp_path, mini_repo):
    from research_memory.generated.enums import RefusalCode
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal

    state_dir = tmp_path / "rm"
    _built_mini_service(mini_repo, state_dir)

    proto = _sample_protocol()

    def _try_register(idx: int):
        worker_svc = MemoryService(repo_root=mini_repo, state_dir=state_dir)
        try:
            run = worker_svc.register_run(
                protocol=proto,
                executor=f"worker-{idx}",
                worktree=f"wt-{idx}",
            )
            return ("ok", run.run_id, run.executor)
        except MemoryRefusal as exc:
            return (
                "refused",
                exc.code,
                exc.details.get("existing_run_id"),
                exc.details.get("executor"),
            )

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(_try_register, [1, 2]))

    ok = [r for r in results if r[0] == "ok"]
    refused = [r for r in results if r[0] == "refused"]
    assert len(ok) == 1
    assert len(refused) == 1
    assert refused[0][1] is RefusalCode.DUPLICATE_ACTIVE_RUN
    assert refused[0][2] == ok[0][1]
    assert refused[0][3] == ok[0][2]


def test_completed_duplicate_and_similar_protocol_rules(tmp_path, mini_repo):
    from research_memory.generated.enums import RefusalCode, RunState
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal

    svc = MemoryService(repo_root=mini_repo, state_dir=tmp_path / "rm")
    svc.build_index()

    run = svc.register_run(protocol=_sample_protocol(), executor="agent-a", worktree="wt-a")
    done_payload = {
        "executor": "agent-a",
        "measurements": {"strict_triples": 27, "plans": 48},
        "conclusion": "DPP не превзошёл независимую выдачу",
        "limitations": ["один запуск", "ResPlan/val"],
        "dead_ends": ["весовой сдвиг 0.5 без отложенной выборки"],
        "next_question": "Проверить на 96 планах",
    }
    first_finish = svc.finish_run(run_id=run.run_id, result=done_payload)
    second_finish = svc.finish_run(run_id=run.run_id, result=done_payload)
    assert first_finish.state is RunState.COMPLETED
    assert second_finish.run_id == first_finish.run_id
    assert second_finish.result == first_finish.result

    # Exact completed duplicate without reason -> refused with existing result
    with pytest.raises(MemoryRefusal) as dup_exc:
        svc.register_run(protocol=_sample_protocol(), executor="agent-b", worktree="wt-b")
    assert dup_exc.value.code is RefusalCode.DUPLICATE_COMPLETED_RUN
    assert dup_exc.value.details.get("existing_run_id") == run.run_id
    assert dup_exc.value.details.get("result") is not None

    # Explicit reproduction with reason & link -> allowed
    repro = svc.register_run(
        protocol=_sample_protocol(
            reproduces_run_id=run.run_id,
            reason="независимая проверка воспроизводимости",
        ),
        executor="agent-b",
        worktree="wt-b",
    )
    assert repro.reproduces_run_id == run.run_id

    # Similar protocol (48 -> 96 plans) without diff -> refused
    with pytest.raises(MemoryRefusal) as sim_exc:
        svc.register_run(
            protocol=_sample_protocol(dataset_split="ResPlan/val-96"),
            executor="agent-c",
            worktree="wt-c",
        )
    assert sim_exc.value.code is RefusalCode.SIMILAR_REQUIRES_DIFF

    # With diff_description -> allowed
    wider = svc.register_run(
        protocol=_sample_protocol(
            dataset_split="ResPlan/val-96",
            diff_description="увеличенная выборка с 48 до 96 планов",
        ),
        executor="agent-c",
        worktree="wt-c",
    )
    assert wider.state is RunState.RUNNING


def test_failure_does_not_refute_hypothesis_and_retry_links_original(tmp_path, mini_repo):
    from research_memory.generated.enums import RecordKind, RunState, Verdict
    from research_memory.service import MemoryService

    svc = MemoryService(repo_root=mini_repo, state_dir=tmp_path / "rm")
    svc.build_index()
    hyp = svc.add_record(
        kind=RecordKind.HYPOTHESIS,
        title="Гипотеза H1",
        body="Увеличение бюджета повысит разнообразие",
        source_path="docs/research/gf863-results.md",
        locator="line:1",
        applicability="ResPlan/val",
        revision_trigger="новый прогон",
    )

    run1 = svc.register_run(
        protocol=_sample_protocol(seed=101),
        executor="agent-a",
        worktree="wt-a",
        hypothesis_id=hyp.record_id,
    )
    failed = svc.fail_run(
        run_id=run1.run_id,
        reason="ошибка чтения входного файла",
        refusal_code="db_error",
    )
    assert failed.state is RunState.FAILED
    assert svc.get_record(hyp.record_id).verdict is Verdict.CANDIDATE

    run2 = svc.register_run(
        protocol=_sample_protocol(seed=101, retry_of_run_id=run1.run_id),
        executor="agent-a",
        worktree="wt-a",
        hypothesis_id=hyp.record_id,
    )
    assert run2.retry_of_run_id == run1.run_id
    assert svc.get_run(run1.run_id).failure_reason == "ошибка чтения входного файла"


def test_gap_map_identifies_missing_real_house_evidence_and_priority(tmp_path, mini_repo):
    import hashlib
    import json

    cards_dir = mini_repo / "docs" / "research-memory"
    cards_dir.mkdir(parents=True)
    src = mini_repo / "docs" / "styles-research.md"
    sha = hashlib.sha256(src.read_bytes()).hexdigest()
    (cards_dir / "memory_cards.json").write_text(
        json.dumps({
            "schema_version": "1.0.0",
            "cards": [
                {
                    "record_id": "exp-palette-synth",
                    "kind": "experiment",
                    "verdict": "verified",
                    "evidence_class": "observation",
                    "topic": "palette",
                    "title": "Проверка палитры на синтетике",
                    "body": "Опыт на синтетических фасадах по палитре OKLCH",
                    "source_path": "docs/styles-research.md",
                    "locator": "line:1",
                    "quote": "# Каталог 12 стилей",
                    "source_sha256": sha,
                    "applicability": "synthetic",
                    "revision_trigger": "проверка на реальных домах",
                }
            ],
        }),
        encoding="utf-8",
    )
    svc = _built_mini_service(mini_repo, tmp_path / "rm")

    report = svc.gap_map()
    palette_gaps = [row for row in report.topics if row.topic == "palette"]
    assert palette_gaps
    entry = palette_gaps[0]
    assert entry.synthetic_count >= 1
    assert entry.real_count == 0
    assert entry.priority_reason
    assert entry.sources


def test_corrupted_ledger_reports_db_error_not_index_unreadable(tmp_path, mini_repo):
    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    svc = _built_mini_service(mini_repo, tmp_path / "rm")
    (tmp_path / "rm" / "research_runs.sqlite3").write_bytes(b"CORRUPTED LEDGER DATABASE")
    with pytest.raises(MemoryRefusal) as exc_info:
        svc.list_runs()
    assert exc_info.value.code is RefusalCode.DB_ERROR


def test_candidate_record_does_not_count_as_verified_synthetic_experience(tmp_path, mini_repo):
    from research_memory.generated.enums import EvidenceClass, RecordKind

    svc = _built_mini_service(mini_repo, tmp_path / "rm")
    svc.add_record(
        topic="palette",
        revision_trigger="check",
        applicability="synthetic",
        locator="line:1",
        source_path="docs/styles-research.md",
        evidence_class=EvidenceClass.OBSERVATION,
        body="Наблюдение со статусом candidate не считается подтверждённым опытом",
        title="Неподтверждённый кандидат",
        kind=RecordKind.EXPERIMENT,
    )
    palette = [r for r in svc.gap_map().topics if r.topic == "palette"][0]
    assert palette.synthetic_count == 0
