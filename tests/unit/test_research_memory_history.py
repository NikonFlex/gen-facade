"""Юнит-тесты локального детерминированного переноса истории (gf#944)."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=repo,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _make_git_repo(tmp_path: Path, name: str) -> Path:
    repo = tmp_path / name
    (repo / "docs").mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "T")
    return repo


def _sample_dpp_json() -> str:
    return json.dumps(
        {
            "primary_metric": "triple",
            "means": {
                "3": {"independent": {"triple": 1 / 48}, "dpp": {"triple": 2 / 48}},
                "4": {"independent": {"triple": 7 / 48}, "dpp": {"triple": 4 / 48}},
                "8": {"independent": {"triple": 34 / 48}, "dpp": {"triple": 27 / 48}},
            },
        },
        ensure_ascii=False,
    )


def _init_mini_repo(tmp_path: Path) -> tuple[Path, Path, Path]:
    repo = _make_git_repo(tmp_path, "repo")
    docs = repo / "docs"
    research = docs / "research"
    research.mkdir(parents=True)

    # Старый отчёт, который потом будет удалён
    deleted_report = research / "old-removed.md"
    deleted_report.write_text(
        "# Старый опыт палитры\n\n"
        "[не проверено] Изначально выбрали эвристику палитры.\n"
        "Тупик: простая эвристика дала конфликт контраста на 4 домах.\n",
        encoding="utf-8",
    )

    # Версия 1 отчёта о сравнении бюджетов (потом обновится)
    study = research / "study-budgets.md"
    study.write_text(
        "# Сравнение бюджетов\n\n"
        "## Условия\n\n"
        "Сравнение DPP с независимой генерацией на 48 планах.\n\n"
        "| N | Метод | Тройки / 48 | Валидны | мс/дом |\n"
        "|---:|---|---:|---:|---:|\n"
        "| 3 | Независимо, T=0,80 | 1 | 60,42% | 72 |\n"
        "| 3 | DPP | 2 | 68,06% | 130 |\n"
        "| 4 | Независимо | 7 | 60,42% | 95 |\n"
        "| 4 | DPP | 4 | 62,50% | 204 |\n"
        "| 8 | Независимо | 34 | 52,34% | 122 |\n"
        "| 8 | DPP | 27 | 47,14% | 209 |\n\n"
        "## Вопросы\n\n"
        "- Нужна ли проверка на реальных домах?\n",
        encoding="utf-8",
    )

    # Внешняя рекомендация и противоречащее наблюдение
    ext = research / "external-color.md"
    ext.write_text(
        "# Внешняя рекомендация по цвету\n\n"
        "Источник: статья в интернете. Рекомендация: использовать яркий акцент 40%.\n"
        "Противоречие: наше наблюдение показало падение читаемости на 12%.\n",
        encoding="utf-8",
    )

    # JSON сводка с бюджетами 3, 4, 8
    (research / "dpp-summary.json").write_text(_sample_dpp_json(), encoding="utf-8")

    # TSV и CSV
    (research / "styles.tsv").write_text(
        "style\tcount\tnote\nклассика\t12\tпроверено на синтетике\nмодерн\t8\tнеизвестно\n",
        encoding="utf-8",
    )
    (research / "runs.csv").write_text(
        "run,metric,unit\nr1,0.75,fgw\nr2,120,ms\n",
        encoding="utf-8",
    )

    # Повреждённый JSON
    (research / "broken.json").write_text("{not valid json", encoding="utf-8")

    # Файл без исследовательского содержания
    (docs / "placeholder.md").write_text("", encoding="utf-8")

    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial docs")

    # Вторая ветка с тем же содержимым (копия)
    _git(repo, "checkout", "-b", "research/mirror")
    _git(repo, "checkout", "main")

    # Второй коммит: удаляем old-removed.md и меняем study-budgets.md
    deleted_report.unlink()
    study.write_text(
        study.read_text(encoding="utf-8")
        + "\n## Вывод\n\n"
        + "При N=8 независимая выдача 34/48 выше DPP 27/48.\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "update study and remove old report")

    # Исключаемые материалы в рабочем дереве (не в коммите)
    incoming = docs / "incoming"
    incoming.mkdir()
    (incoming / "private.md").write_text("секретные заметки", encoding="utf-8")

    fake_api_key = "API_" + "KEY=" + "sk" + "-" + "1234567890abcdef" + "12345678"
    (docs / "secret.env").write_text(f"{fake_api_key}\n", encoding="utf-8")
    (docs / "leaked-token.md").write_text(
        "# Случайный ключ\n\ntoken=ghp_abcdefghijklmnopqrstuvwxyz123456\n",
        encoding="utf-8",
    )
    link_target = tmp_path / "outside.md"
    link_target.write_text("outside secret", encoding="utf-8")
    (docs / "outside-link.md").symlink_to(link_target)

    # Архивы: валидный zip и битый zip
    good_zip = tmp_path / "archive_ok.zip"
    with zipfile.ZipFile(good_zip, "w") as zf:
        zf.writestr("docs/research/from-archive.md", "# Архивный отчёт\n\nЗамер: 5 м.\n")

    bad_zip = tmp_path / "archive_bad.zip"
    bad_zip.write_bytes(b"not-a-zip-file")

    return repo, good_zip, bad_zip


def test_sql_only_in_history_repository() -> None:
    pkg = Path(__file__).resolve().parents[2] / "research_memory"
    for path in sorted(pkg.glob("history*.py")):
        if path.name == "history_repository.py":
            continue
        text = path.read_text(encoding="utf-8")
        assert "import sqlite3" not in text, f"sqlite3 leak in {path.name}"
        assert "SELECT " not in text, f"SQL leak in {path.name}"
        assert "INSERT " not in text, f"SQL leak in {path.name}"


def test_import_tracks_versions_copies_exclusions_and_budget(tmp_path: Path) -> None:
    from research_memory.history import build_history_report, import_history

    repo, good_zip, bad_zip = _init_mini_repo(tmp_path)
    missing_zip = tmp_path / "missing.zip"
    state_dir = tmp_path / "state"

    result = import_history(
        state_dir=state_dir,
        repo_root=repo,
        archives=[good_zip, bad_zip, missing_zip],
    )
    assert (state_dir / "history.sqlite3").is_file()
    assert result.db_size_bytes < 1024 * 1024 * 1024

    report = build_history_report(state_dir)
    assert report.total_locations > report.unique_blobs
    assert report.parse_errors >= 1  # broken.json
    assert report.excluded_count >= 4  # incoming, .env, leaked-token, symlink, bad/missing zip

    # Проверяем, что секреты не попали в БД
    conn = sqlite3.connect(state_dir / "history.sqlite3")
    try:
        excl_reasons = {row[0] for row in conn.execute("SELECT reason FROM exclusions").fetchall()}
        assert "symlink" in excl_reasons
        assert "forbidden_path" in excl_reasons
        assert "secret_content" in excl_reasons
        assert any(r.startswith("archive_") for r in excl_reasons)

        # Старый удалённый отчёт сохранён как исторический (is_current=0)
        old_rows = conn.execute(
            "SELECT path, is_current FROM locations WHERE path = 'docs/research/old-removed.md'"
        ).fetchall()
        assert old_rows
        assert all(is_cur == 0 for _, is_cur in old_rows)

        # У изменённого отчёта две разные версии с predecessor_sha256
        vers = conn.execute(
            "SELECT sha256, version_num, predecessor_sha256, is_current "
            "FROM locations WHERE path = 'docs/research/study-budgets.md' "
            "ORDER BY version_num"
        ).fetchall()
        unique_shas = {v[0] for v in vers}
        assert len(unique_shas) >= 2
        assert any(v[2] for v in vers)
        assert any(v[3] == 1 for v in vers)
        assert any(v[3] == 0 for v in vers)

        # Архивный файл учтён
        arch_rows = conn.execute(
            "SELECT origin FROM locations WHERE path = 'docs/research/from-archive.md'"
        ).fetchall()
        assert arch_rows
        assert any("archive:" in r[0] for r in arch_rows)

        # Ошибка разбора НЕ засчитана как покрытая
        err_row = conn.execute(
            "SELECT po.status FROM parse_outcomes po "
            "JOIN locations l ON l.sha256 = po.sha256 "
            "WHERE l.path = 'docs/research/broken.json'"
        ).fetchone()
        assert err_row is not None and err_row[0] == "error"
    finally:
        conn.close()


def test_extracts_gf863_budget_comparisons_and_json_tsv_csv(tmp_path: Path) -> None:
    from research_memory.generated.enums import Verdict
    from research_memory.history_extract import extract_from_blob

    md = (
        "# GF863\n\n"
        "| N | Метод | Тройки / 48 | Валидны |\n"
        "|---:|---|---:|---:|\n"
        "| 3 | Независимо, T=0,80 | 1 | 60,42% |\n"
        "| 3 | DPP | 2 | 68,06% |\n"
        "| 4 | Независимо | 7 | 60,42% |\n"
        "| 4 | DPP | 4 | 62,50% |\n"
        "| 8 | Независимо | 34 | 52,34% |\n"
        "| 8 | DPP | 27 | 47,14% |\n"
    )
    out = extract_from_blob("docs/research/gf863-results.md", md, "a" * 64)
    comps = [c for c in out.cards if c.extra.get("comparison_type") == "budget_method"]
    assert len(comps) == 3
    by_n = {str(c.extra["budget"]): c for c in comps}
    assert set(by_n.keys()) == {"3", "4", "8"}
    assert "2" in by_n["3"].body and "1" in by_n["3"].body
    assert "4" in by_n["4"].body and "7" in by_n["4"].body
    assert "27" in by_n["8"].body and "34" in by_n["8"].body
    for comp in comps:
        assert comp.locator.startswith("line:")
        assert comp.quote_verified is True
        assert comp.verdict is Verdict.CANDIDATE

    jout = extract_from_blob("docs/research/gf863-dpp-summary.json", _sample_dpp_json(), "b" * 64)
    jlocs = {c.locator for c in jout.cards}
    assert "json:/means/3" in jlocs
    assert "json:/means/4" in jlocs
    assert "json:/means/8" in jlocs

    tout = extract_from_blob(
        "docs/research/styles.tsv",
        "style\tcount\tnote\nклассика\t12\tпроверено\n",
        "c" * 64,
    )
    assert any(c.locator == "row:2" and "style=" in c.body and "12" in c.body for c in tout.cards)

    cout = extract_from_blob(
        "docs/research/runs.csv",
        "run,metric,unit\nr1,0.75,fgw\n",
        "d" * 64,
    )
    assert any(c.locator == "row:2" and "metric=" in c.body and "fgw" in c.body for c in cout.cards)


def test_external_recommendation_and_number_mismatch_stay_candidates() -> None:
    from research_memory.history_extract import verify_card_evidence

    quote = "| 8 | DPP | 27 | 47,14% |"
    ok_check = verify_card_evidence(
        full_text=quote,
        locator="line:1-1",
        quote=quote,
        claim_text="При N=8 DPP дал 27 из 48 (47,14%).",
        context_text="| N | Метод | Тройки / 48 | Валидны |",
    )
    assert ok_check.quote_verified is True
    assert not ok_check.issues

    bad_num = verify_card_evidence(
        full_text=quote,
        locator="line:1-1",
        quote=quote,
        claim_text="При N=8 DPP дал 34 из 48.",
    )
    assert bad_num.quote_verified is True
    assert any(i.startswith("number_mismatch:") for i in bad_num.issues)

    missing_quote = verify_card_evidence(
        full_text="другая строка",
        locator="line:1-1",
        quote=quote,
        claim_text="DPP дал 27.",
    )
    assert missing_quote.quote_verified is False
    assert "quote_not_found" in missing_quote.issues


def test_idempotent_rerun_and_resume_cache(tmp_path: Path) -> None:
    from research_memory.history import build_history_report, import_history

    repo, good_zip, _ = _init_mini_repo(tmp_path)
    state_dir = tmp_path / "state"

    r1 = import_history(state_dir=state_dir, repo_root=repo, archives=[good_zip])
    rep1 = build_history_report(state_dir)

    r2 = import_history(state_dir=state_dir, repo_root=repo, archives=[good_zip])
    rep2 = build_history_report(state_dir)

    assert r2.parsed_fresh == 0
    assert r2.cache_hits == r1.parsed_fresh + r1.cache_hits
    assert rep1.model_dump() == rep2.model_dump()


def test_search_history_and_get_history_source_contract(tmp_path: Path) -> None:
    from research_memory.generated.enums import EvidenceClass
    from research_memory.history import get_history_source, import_history, search_history
    from research_memory.models import SearchHit

    repo, _, _ = _init_mini_repo(tmp_path)
    state_dir = tmp_path / "state"
    import_history(state_dir=state_dir, repo_root=repo)

    hits = search_history(state_dir, "DPP N=8 27 34", limit=5)
    assert hits
    assert all(isinstance(h, SearchHit) for h in hits)
    assert all(h.source_id.startswith("history:") for h in hits)
    assert all(h.evidence_class is not EvidenceClass.PROVEN_FACT for h in hits)

    src = get_history_source(state_dir, hits[0].source_id)
    assert {"source_id", "path", "version", "sha256", "title", "topic", "body"}.issubset(src.keys())
    assert {"locator", "quote", "verdict"}.issubset(src.keys())
    assert src["source_id"] == hits[0].source_id
    assert isinstance(src["version"], str)
    assert len(src["sha256"]) == 64
    assert src["body"]


def test_pilot_mode_and_cli(tmp_path: Path) -> None:
    repo, _, _ = _init_mini_repo(tmp_path)
    state_dir = tmp_path / "state_pilot"
    import hashlib

    target = repo / "docs/research/study-budgets.md"
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    pilot_file = tmp_path / "pilot.sha256"
    pilot_file.write_text(f"{digest}  docs/research/study-budgets.md\n", encoding="utf-8")

    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "import",
            "--state-dir",
            str(state_dir),
            "--repo-root",
            str(repo),
            "--pilot",
            str(pilot_file),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    payload = json.loads(proc.stdout)
    assert payload["pilot_mode"] is True
    assert payload["extracted_blobs"] == 1

    rep_proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "report",
            "--state-dir",
            str(state_dir),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    rep = json.loads(rep_proc.stdout)
    assert rep["extracted_blobs"] == 1
    assert rep["skipped_pilot"] >= 1

    srch_proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "search",
            "--state-dir",
            str(state_dir),
            "--query",
            "DPP",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    hits = json.loads(srch_proc.stdout)
    assert hits and hits[0]["source_id"].startswith("history:")

    show_proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "show",
            "--state-dir",
            str(state_dir),
            "--id",
            hits[0]["source_id"],
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    shown = json.loads(show_proc.stdout)
    assert shown["source_id"] == hits[0]["source_id"]


def test_no_silent_truncation_large_tsv_csv_multiline_and_json() -> None:
    from research_memory.history_extract import extract_from_blob, verify_card_evidence

    # TSV > 200 строк (имитация mode2-openings.tsv на 380 строк)
    tsv_lines = ["id\tvalue\tnote"] + [f"r{i}\t{i}\titem" for i in range(380)]
    tsv_out = extract_from_blob("docs/research/mode2-openings.tsv", "\n".join(tsv_lines), "1" * 64)
    assert tsv_out.status == "extracted"
    assert len(tsv_out.cards) == 380
    assert tsv_out.cards[-1].locator == "row:381"

    # Многострочный CSV: проверяем точный диапазон строк по csv.reader.line_num
    csv_text = 'id,note\n1,"первая строка\nвторая строка"\n2,короткая\n'
    csv_out = extract_from_blob("docs/research/multi.csv", csv_text, "2" * 64)
    assert len(csv_out.cards) == 2
    assert csv_out.cards[0].locator == "line:2-3"
    assert csv_out.cards[0].quote_verified is True
    assert csv_out.cards[1].locator == "row:4"
    assert csv_out.cards[1].quote_verified is True

    # Большой JSON-массив (> 50 элементов) и вложенный dict (> 800 символов)
    payload = {
        "registry": [{"idx": i, "payload": "x" * 30} for i in range(65)],
        "big_obj": {f"k{i}": f"value-{i}-{'y' * 25}" for i in range(40)},
    }
    raw_json = json.dumps(payload, ensure_ascii=False)
    jout = extract_from_blob("docs/research/registry.json", raw_json, "3" * 64)
    assert jout.status == "extracted"
    locs = {c.locator for c in jout.cards}
    assert "json:/registry/64" in locs
    assert "json:/big_obj/k39" in locs

    # Отрицательный тест: цитата с чужим числом не проходит проверку значения указателя JSON
    bad_json_q = verify_card_evidence(
        full_text=raw_json,
        locator="json:/registry/0/idx",
        quote="999",
        claim_text="idx = 999",
    )
    assert bad_json_q.quote_verified is False
    assert "quote_not_found" in bad_json_q.issues

    # Частичный разбор обязан иметь статус partial и НЕ считаться полным
    part = extract_from_blob(
        "docs/research/mode2-openings.tsv",
        "\n".join(tsv_lines),
        "4" * 64,
        max_cards_per_blob=10,
    )
    assert part.status == "partial"
    assert len(part.cards) == 10
    assert part.reason == "truncated_limit"


def test_partial_blob_not_counted_as_covered(tmp_path: Path) -> None:
    from research_memory.history_extract import extract_from_blob
    from research_memory.history_models import RULES_VERSION, HistoryBlobRecord, HistoryOccurrence
    from research_memory.history_repository import HistoryRepository

    state_dir = tmp_path / "state_partial"
    raw = "\n".join(["a\tb"] + [f"{i}\t{i}" for i in range(20)])
    digest = "5" * 64
    res = extract_from_blob("docs/research/big.tsv", raw, digest, max_cards_per_blob=5)
    assert res.status == "partial"

    with HistoryRepository(state_dir) as repo:
        repo.upsert_blob(
            HistoryBlobRecord(
                sha256=digest,
                size_bytes=len(raw),
                encoding="utf-8",
                doc_type="research",
                title="big.tsv",
                topic="data",
            ),
            raw.encode("utf-8"),
        )
        repo.replace_locations_and_exclusions(
            [
                HistoryOccurrence(
                    sha256=digest,
                    path="docs/research/big.tsv",
                    source_kind="worktree",
                    origin="worktree:docs/research/big.tsv",
                    is_current=True,
                )
            ],
            [],
        )
        repo.save_extraction_atomic(
            rules_version=RULES_VERSION,
            result=res,
            is_current=True,
            updated_at="2026-12-29T15:00:00Z",
        )
        report = repo.build_report()
        assert report.partial_blobs == 1
        assert report.covered_blobs == 0
        assert report.extracted_blobs == 0


def test_worktree_same_basename_and_no_fake_cross_branch_predecessor(tmp_path: Path) -> None:
    from research_memory.history_inventory import _assign_versions, _worktree_label
    from research_memory.history_models import HistoryOccurrence

    primary = tmp_path / "main-repo"
    wt1 = tmp_path / "dir-a" / "same-name"
    wt2 = tmp_path / "dir-b" / "same-name"
    assert _worktree_label(wt1, primary) != _worktree_label(wt2, primary)
    assert _worktree_label(primary, primary) == "worktree"

    # Коммиты разных веток без общего old_git_blob_sha НЕ связываются как предок/потомок
    o1 = HistoryOccurrence(
        sha256="a" * 64,
        path="docs/r.md",
        source_kind="git_history",
        origin="git:111:docs/r.md",
        git_blob_sha="1" * 40,
        old_git_blob_sha="",
        commit_ts=100,
    )
    o2 = HistoryOccurrence(
        sha256="b" * 64,
        path="docs/r.md",
        source_kind="git_history",
        origin="git:222:docs/r.md",
        git_blob_sha="2" * 40,
        old_git_blob_sha="",
        commit_ts=200,
    )
    # А настоящий потомок с old_git_blob_sha = 1*40 ДОЛЖЕН получить predecessor = a*64
    o3 = HistoryOccurrence(
        sha256="c" * 64,
        path="docs/r.md",
        source_kind="git_history",
        origin="git:333:docs/r.md",
        git_blob_sha="3" * 40,
        old_git_blob_sha="1" * 40,
        commit_ts=300,
    )
    res = {o.sha256: o for o in _assign_versions([o1, o2, o3])}
    assert res["a" * 64].predecessor_sha256 == ""
    assert res["b" * 64].predecessor_sha256 == ""
    assert res["c" * 64].predecessor_sha256 == "a" * 64


def test_list_items_split_and_no_false_real_scope_or_header_mismatch() -> None:
    from research_memory.generated.enums import EvidenceScope
    from research_memory.history_extract import extract_from_blob

    insights = (
        "# Инсайты\n\n"
        "- Первое наблюдение про сетку фасада.\n"
        "- Второе наблюдение: реальные дома не проверены.\n"
        "- Третье наблюдение про проверку осей.\n"
    )
    out = extract_from_blob("docs/journal/INSIGHTS.md", insights, "6" * 64)
    assert len(out.cards) == 3
    assert out.cards[0].locator == "line:3-3"
    assert out.cards[1].locator == "line:4-4"
    assert out.cards[1].evidence_scope is EvidenceScope.UNSPECIFIED
    assert out.cards[2].locator == "line:5-5"

    # В таблице сравнений и в JSON /means/8 нет ложных number_mismatch
    md = (
        "| N | Метод | Тройки / 48 |\n"
        "|---:|---|---:|\n"
        "| 8 | Независимо | 34 |\n"
        "| 8 | DPP | 27 |\n"
    )
    mout = extract_from_blob("docs/research/gf863-results.md", md, "7" * 64)
    assert len(mout.cards) == 1
    assert not any(i.startswith("number_mismatch:") for i in mout.cards[0].issues)

    raw_json = json.dumps(
        {"means": {"8": {"independent": {"triple": 0.7083}, "dpp": {"triple": 0.5625}}}}
    )
    jout = extract_from_blob("docs/research/gf863-dpp-summary.json", raw_json, "8" * 64)
    assert len(jout.cards) == 1
    assert not any(i.startswith("number_mismatch:") for i in jout.cards[0].issues)


def test_reimport_replace_and_delete_snapshot_no_orphans(tmp_path: Path) -> None:
    from research_memory.generated.enums import RefusalCode
    from research_memory.history import (
        build_history_report,
        get_history_source,
        import_history,
        search_history,
    )
    from research_memory.state import MemoryRefusal

    repo = _make_git_repo(tmp_path, "snap_repo")
    note = repo / "docs" / "note.md"
    note.write_text("# Заметка\n\nУникальный маркер TestAmberUnique.\n", encoding="utf-8")
    state_dir = tmp_path / "snap_state"

    r1 = import_history(state_dir=state_dir, repo_root=repo)
    assert r1.unique_blobs == 1
    assert r1.total_cards == 1
    amber_hits = search_history(state_dir, "TestAmberUnique", limit=5)
    assert len(amber_hits) == 1
    assert amber_hits[0].path == "docs/note.md"
    src = get_history_source(state_dir, amber_hits[0].source_id)
    assert isinstance(src["version"], str)

    # Заменяем файл и переимпортируем ту же БД
    note.write_text("# Заметка\n\nУникальный маркер TestCinnabarUnique.\n", encoding="utf-8")
    r2 = import_history(state_dir=state_dir, repo_root=repo)
    assert r2.unique_blobs == 1
    assert r2.total_cards == 1
    assert search_history(state_dir, "TestAmberUnique", limit=5) == []
    cinnabar_hits = search_history(state_dir, "TestCinnabarUnique", limit=5)
    assert len(cinnabar_hits) == 1
    assert cinnabar_hits[0].path == "docs/note.md"

    # Удаляем файл и переимпортируем ту же БД
    note.unlink()
    r3 = import_history(state_dir=state_dir, repo_root=repo)
    assert r3.unique_blobs == 0
    assert r3.total_cards == 0
    assert search_history(state_dir, "TestCinnabarUnique", limit=5) == []
    rep3 = build_history_report(state_dir)
    assert rep3.unique_blobs == 0
    assert rep3.total_cards == 0

    # Возврат старого содержимого использует кэш без повторного разбора
    note.write_text("# Заметка\n\nУникальный маркер TestAmberUnique.\n", encoding="utf-8")
    r4 = import_history(state_dir=state_dir, repo_root=repo)
    assert r4.cache_hits == 1
    assert r4.parsed_fresh == 0

    # Неизвестный history:... -> MemoryRefusal RECORD_NOT_FOUND без создания пустой БД
    empty_dir = tmp_path / "does_not_exist"
    try:
        get_history_source(empty_dir, "history:hc-missing")
        raise AssertionError("Expected MemoryRefusal")
    except MemoryRefusal as exc:
        assert exc.code is RefusalCode.RECORD_NOT_FOUND
    assert not empty_dir.exists()


def test_search_deduplicates_identical_claim_across_versions(tmp_path: Path) -> None:
    from research_memory.history import import_history, search_history

    repo = _make_git_repo(tmp_path, "dup_repo")
    doc = repo / "docs" / "study.md"
    shared = "Одинаковый абзац DuplicateClaimToken про фасадный ритм."
    doc.write_text(f"# Опыт\n\n{shared}\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v1")
    doc.write_text(f"# Опыт\n\n{shared}\n\nДополнительная строка v2.\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "v2")

    state_dir = tmp_path / "dup_state"
    import_history(state_dir=state_dir, repo_root=repo)
    hits = search_history(state_dir, "DuplicateClaimToken", limit=5)
    assert len(hits) == 1


def test_cli_manifest_and_review_export(tmp_path: Path) -> None:
    repo, good_zip, bad_zip = _init_mini_repo(tmp_path)
    state_dir = tmp_path / "cli_state"
    manifest_out = tmp_path / "manifest.json"
    review_out = tmp_path / "review.json"

    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "import",
            "--state-dir",
            str(state_dir),
            "--repo-root",
            str(repo),
            "--archive",
            str(good_zip),
            "--archive",
            str(bad_zip),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "manifest",
            "--state-dir",
            str(state_dir),
            "--output",
            str(manifest_out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    manifest = json.loads(manifest_out.read_text(encoding="utf-8"))
    assert "locations" in manifest and manifest["locations"]
    assert "exclusions" in manifest and manifest["exclusions"]

    subprocess.run(  # noqa: S603
        [
            sys.executable,
            "-m",
            "research_memory.history",
            "review",
            "--state-dir",
            str(state_dir),
            "--output",
            str(review_out),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    review = json.loads(review_out.read_text(encoding="utf-8"))
    assert review["total_review_items"] >= 1
    item = review["items"][0]
    assert {"card_id", "path", "sha256", "locator", "issues", "quote"}.issubset(item.keys())


def test_git_log_raw_keeps_first_file_of_single_file_commit_and_full_secret_scan(
    tmp_path: Path,
) -> None:
    from research_memory.history_inventory import collect_history_inventory

    repo = _make_git_repo(tmp_path, "single_file_repo")

    only = repo / "docs" / "only.md"
    only.write_text("# Единственный файл\n\nВажный результат.\n", encoding="utf-8")
    _git(repo, "add", "docs/only.md")
    _git(repo, "commit", "-m", "add only file")

    only.unlink()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "remove only file")

    # Файл с секретом ПОСЛЕ 64 КБ в рабочем дереве обязан быть исключён
    late_secret = repo / "docs" / "late-secret.md"
    fake_api_key = "API_" + "KEY=" + "sk" + "-" + "1234567890abcdef" + "12345678"
    late_secret.write_text(("x" * 70_000) + f"\n{fake_api_key}\n", encoding="utf-8")

    bundle = collect_history_inventory(repo, include_branches=False, include_history=True)
    only_occs = [o for o in bundle.occurrences if o.path == "docs/only.md"]
    assert len(only_occs) == 1, "First (only) file of commit must not be dropped!"
    assert only_occs[0].source_kind == "git_history"

    secret_excls = [e for e in bundle.exclusions if e.path == "docs/late-secret.md"]
    assert secret_excls and secret_excls[0].reason == "secret_content"
    assert not any(o.path == "docs/late-secret.md" for o in bundle.occurrences)


def test_merge_conflict_resolution_captured_without_fake_parent(tmp_path: Path) -> None:
    from research_memory.history_inventory import collect_history_inventory

    repo = _make_git_repo(tmp_path, "merge_repo")

    f = repo / "docs" / "conflict.md"
    f.write_text("# Заголовок\n\nбаза\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")

    _git(repo, "checkout", "-b", "side")
    f.write_text("# Заголовок\n\nветка side\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "side edit")

    _git(repo, "checkout", "main")
    f.write_text("# Заголовок\n\nветка main\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "main edit")

    # Конфликт при merge -> разрешаем уникальным содержимым (нет ни у одного родителя)
    subprocess.run(  # noqa: S603
        ["git", "merge", "--no-ff", "side"],  # noqa: S607
        cwd=repo,
        capture_output=True,
        check=False,
    )
    f.write_text("# Заголовок\n\nуникальное разрешение конфликта\n", encoding="utf-8")
    _git(repo, "add", "docs/conflict.md")
    _git(repo, "commit", "-m", "merge resolution")

    bundle = collect_history_inventory(repo, include_branches=False, include_history=True)
    resolved_shas = [
        o
        for o in bundle.occurrences
        if o.path == "docs/conflict.md"
        and o.source_kind == "git_history"
        and "уникальное разрешение".encode() in bundle.blobs[o.sha256]
    ]
    assert resolved_shas, "Merge conflict resolution blob must be captured!"
    assert resolved_shas[0].old_git_blob_sha == ""


def test_cached_reimport_restores_derived_from_links_and_hides_skipped_pilot(
    tmp_path: Path,
) -> None:
    import hashlib

    from research_memory.history import import_history, search_history

    repo = _make_git_repo(tmp_path, "links_repo")
    a = repo / "docs" / "alpha.md"
    b = repo / "docs" / "beta.md"
    a.write_text("# Alpha\n\nAlphaToken уникальная запись.\n", encoding="utf-8")
    b.write_text("# Beta\n\nBetaToken уникальная запись.\n", encoding="utf-8")

    state_dir = tmp_path / "links_state"
    import_history(state_dir=state_dir, repo_root=repo)
    r2 = import_history(state_dir=state_dir, repo_root=repo)
    assert r2.cache_hits == 2

    conn = sqlite3.connect(state_dir / "history.sqlite3")
    try:
        derived_cnt = conn.execute(
            "SELECT COUNT(*) FROM links WHERE link_kind = 'derived_from'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert derived_cnt >= 2

    # Теперь pilot с только alpha.md: BetaToken не должен попадать в поиск
    pilot = tmp_path / "pilot.sha256"
    alpha_sha = hashlib.sha256(a.read_bytes()).hexdigest()
    pilot.write_text(f"{alpha_sha}  docs/alpha.md\n", encoding="utf-8")
    import_history(state_dir=state_dir, repo_root=repo, pilot_path=pilot)
    assert search_history(state_dir, "BetaToken", limit=5) == []
    assert search_history(state_dir, "AlphaToken", limit=5)


def test_csv_tsv_numbers_extracted_from_cells_and_tamper_detected() -> None:
    from research_memory.history_extract import extract_from_blob, verify_card_evidence

    csv_text = (
        "split,src,val_split,dst,a,b,c,dist,count,d,kind,note\n"
        "train,st-100804,val,st-104890,0,0,0,6.5,16,0,overlap,unknown\n"
        'val,st-200,val,st-201,1,2,3,"47,14%",16,0,ok,done\n'
    )
    out = extract_from_blob("docs/research/pairs.csv", csv_text, "9" * 64)
    assert out.status == "extracted"
    assert len(out.cards) == 2
    for card in out.cards:
        assert card.quote_verified is True
        assert not any(i.startswith("number_mismatch:") for i in card.issues), card.issues
    assert "6.5" in out.cards[0].numbers
    assert "16" in out.cards[0].numbers
    assert "47.14" in out.cards[1].numbers

    # Подмена 16 -> 17 обязана ловиться
    bad = verify_card_evidence(
        full_text=csv_text,
        locator="row:2",
        quote="train,st-100804,val,st-104890,0,0,0,6.5,16,0,overlap,unknown",
        claim_text="dist=6.5, count=17",
        context_text="split,src,val_split,dst,a,b,c,dist,count,d,kind,note",
        quote_cells=["train", "st-100804", "val", "st-104890", "0", "0", "0", "6.5", "16", "0"],
    )
    assert bad.quote_verified is True
    assert "number_mismatch:17" in bad.issues

    # TSV с числами и десятичной запятой
    tsv_text = "id\trate\tcount\nr1\t47,14%\t16\n"
    tout = extract_from_blob("docs/research/pairs.tsv", tsv_text, "a" * 64)
    assert tout.status == "extracted"
    assert tout.cards[0].quote_verified is True
    assert not any(i.startswith("number_mismatch:") for i in tout.cards[0].issues)
    assert "47.14" in tout.cards[0].numbers and "16" in tout.cards[0].numbers


def test_per_format_rules_version_reextracts_only_csv_and_updates_fts(tmp_path: Path) -> None:
    import hashlib

    from research_memory.history import import_history, search_history
    from research_memory.history_models import RULES_VERSION
    from research_memory.history_repository import HistoryRepository

    repo = _make_git_repo(tmp_path, "ver_repo")
    md = repo / "docs" / "keep.md"
    csv_f = repo / "docs" / "pairs.csv"
    md.write_text("# Keep\n\nKeepUnchangedToken стабильный текст.\n", encoding="utf-8")
    csv_text = (
        "split,src,val_split,dst,a,b,c,dist,count,d,kind,note\n"
        "train,st-100804,val,st-104890,0,0,0,6.5,16,0,overlap,unknown\n"
    )
    csv_f.write_text(csv_text, encoding="utf-8")
    csv_sha = hashlib.sha256(csv_f.read_bytes()).hexdigest()
    md_sha = hashlib.sha256(md.read_bytes()).hexdigest()

    state_dir = tmp_path / "ver_state"
    import_history(state_dir=state_dir, repo_root=repo)

    # Имитируем прежнюю БД hist-v1.1.0 для csv: кладём cache_key со старой версией
    conn = sqlite3.connect(state_dir / "history.sqlite3")
    try:
        conn.execute("DELETE FROM fragment_cache WHERE sha256 = ?", (csv_sha,))
        conn.execute(
            "INSERT INTO fragment_cache "
            "(cache_key, rules_version, sha256, status, reason, error_detail, updated_at) "
            "VALUES (?, ?, ?, 'extracted', 'ok', '', '2026-12-29T15:00:00Z')",
            (f"hist-v1.1.0:{csv_sha}", "hist-v1.1.0", csv_sha),
        )
        conn.execute(
            "UPDATE cards SET body = 'StaleCsvToken', issues_json = '[\"number_mismatch:16\"]' "
            "WHERE sha256 = ?",
            (csv_sha,),
        )
        conn.commit()
    finally:
        conn.close()

    res = import_history(state_dir=state_dir, repo_root=repo)
    assert res.cache_hits == 1  # только md
    assert res.parsed_fresh == 1  # только csv

    # FTS обновлён: новое значение находится, старые ложные issues ушли
    hits = search_history(state_dir, "st-104890", limit=5)
    assert hits and hits[0].path == "docs/pairs.csv"
    assert search_history(state_dir, "StaleCsvToken", limit=5) == []

    # Проверка защиты от ложного cache hit без карточек для status='extracted'
    with HistoryRepository(state_dir) as hrepo:
        conn = sqlite3.connect(state_dir / "history.sqlite3")
        try:
            conn.execute("DELETE FROM cards WHERE sha256 = ?", (md_sha,))
            conn.commit()
        finally:
            conn.close()
        assert hrepo.has_cached_extraction(RULES_VERSION, md_sha) is None


def test_units_require_number_and_detect_unit_mismatch() -> None:
    from research_memory.history_extract import verify_card_evidence

    # Слова без чисел не дают ложных единиц
    words = verify_card_evidence(
        full_text="Поле=**Состояние**, Значение=OPEN, Метки=—",
        locator="line:1-1",
        quote="Поле=**Состояние**, Значение=OPEN, Метки=—",
        claim_text="Поле=**Состояние**, Значение=OPEN, Метки=—",
    )
    assert words.units == ()
    assert not any(i.startswith("unit_mismatch:") for i in words.issues)

    # Настоящие измерения с числом (с пробелом и без)
    for sample, expected in [("25 мс", "мс"), ("25м", "м"), ("25 мм", "мм")]:
        res = verify_card_evidence(
            full_text=sample,
            locator="line:1-1",
            quote=sample,
            claim_text=f"Время/размер: {sample}.",
        )
        assert expected in res.units, (sample, res.units)
        assert not any(i.startswith("unit_mismatch:") for i in res.issues)

    # Подмена единицы при том же числе: "25 мс" -> "25 м"
    mismatch = verify_card_evidence(
        full_text="Медиана: 25 мс.",
        locator="line:1-1",
        quote="Медиана: 25 мс.",
        claim_text="Медиана: 25 м.",
    )
    assert "unit_mismatch:25:м" in mismatch.issues


def test_issue_label_decoder_unit_mismatch_count_and_readonly_reads(tmp_path: Path) -> None:
    from research_memory import history
    from research_memory.generated.enums import RecordKind, RefusalCode
    from research_memory.history_models import (
        BlobExtractionResult,
        HistoryBlobRecord,
        HistoryCard,
        HistoryOccurrence,
        parse_issue_label,
    )
    from research_memory.history_repository import HistoryRepository
    from research_memory.state import MemoryRefusal

    # Точный разбор кода метки до ":" (без ложного совпадения похожего префикса)
    assert parse_issue_label("number_mismatch:16") == ("number_mismatch", "16")
    assert parse_issue_label("number_mismatch_other:16") == ("number_mismatch_other", "16")
    assert parse_issue_label("unit_mismatch:25:м") == ("unit_mismatch", "25:м")
    assert parse_issue_label("contradiction_marker") == ("contradiction_marker", "")

    # report на отсутствующей БД -> MemoryRefusal INDEX_MISSING без создания БД
    missing_dir = tmp_path / "no_history_db"
    try:
        history.build_history_report(missing_dir)
        raise AssertionError("Expected MemoryRefusal")
    except MemoryRefusal as exc:
        assert exc.code is RefusalCode.INDEX_MISSING
    assert not missing_dir.exists()

    # read-only вызовы report/search/show НЕ перезаписывают meta
    repo = _make_git_repo(tmp_path, "ro_repo")
    doc = repo / "docs" / "a.md"
    doc.write_text("# Заголовок\n\nReadOnlyCheckToken 25 мс.\n", encoding="utf-8")
    state_dir = tmp_path / "ro_state"
    history.import_history(state_dir=state_dir, repo_root=repo)

    conn = sqlite3.connect(state_dir / "history.sqlite3")
    try:
        conn.execute("UPDATE meta SET value = 'hist-legacy-sentinel' WHERE key = 'rules_version'")
        conn.commit()
    finally:
        conn.close()

    rep = history.build_history_report(state_dir)
    assert rep.unit_mismatch_count == 0
    hits = history.search_history(state_dir, "ReadOnlyCheckToken", limit=5)
    assert hits
    history.get_history_source(state_dir, hits[0].source_id)

    conn = sqlite3.connect(state_dir / "history.sqlite3")
    try:
        rv = conn.execute("SELECT value FROM meta WHERE key = 'rules_version'").fetchone()[0]
    finally:
        conn.close()
    assert rv == "hist-legacy-sentinel"

    # Проверка unit_mismatch_count и отсутствия ложного счёта на похожих префиксах

    d = "f" * 64
    card = HistoryCard(
        card_id="hc-unit-test",
        sha256=d,
        kind=RecordKind.CLAIM,
        topic="architecture",
        title="unit check",
        body="25 м",
        locator="line:1-1",
        quote="25 мс",
        quote_verified=True,
        issues=(
            "number_mismatch_custom:1",
            "unit_mismatch_custom:2:м",
            "unit_mismatch:25:м",
            "number_mismatch:99",
            "contradiction_marker",
        ),
    )
    with HistoryRepository(tmp_path / "cnt_state") as hrepo:
        hrepo.upsert_blob(
            HistoryBlobRecord(
                sha256=d,
                size_bytes=10,
                encoding="utf-8",
                doc_type="doc",
                title="t",
                topic="architecture",
            ),
            b"25 ms test",
        )
        # Два разных пути с одним sha256 и разными version_num -> path и version из одной строки
        hrepo.replace_locations_and_exclusions(
            [
                HistoryOccurrence(
                    sha256=d,
                    path="docs/a_latest.md",
                    source_kind="worktree",
                    origin="worktree:a",
                    is_current=True,
                    commit_ts=200,
                    version_num=1,
                ),
                HistoryOccurrence(
                    sha256=d,
                    path="docs/b_old.md",
                    source_kind="git_history",
                    origin="git:b",
                    is_current=False,
                    commit_ts=100,
                    version_num=5,
                ),
            ],
            [],
        )
        hrepo.save_extraction_atomic(
            rules_version="hist-v1.3.0",
            result=BlobExtractionResult(sha256=d, status="extracted", cards=(card,)),
            is_current=True,
            updated_at="2026-12-29T15:30:00Z",
        )
        crep = hrepo.build_report()
        assert crep.number_mismatch_count == 1
        assert crep.unit_mismatch_count == 1
        assert crep.contradiction_count == 1
        src_row = hrepo.get_source_by_identifier("history:hc-unit-test")
        assert src_row is not None
        assert src_row["path"] == "docs/a_latest.md"
        assert src_row["version_num"] == 1


def _assert_no_direct_driver_access(module_name: str, targets: set[str]) -> None:
    import ast

    mod_path = Path(__file__).resolve().parents[2] / "research_memory" / module_name
    tree = ast.parse(mod_path.read_text(encoding="utf-8"))
    forbidden_attrs = {"_conn", "execute", "executemany", "executescript", "fetchall", "fetchone"}
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name in targets:
            found.add(node.name)
            for child in ast.walk(node):
                if isinstance(child, ast.Attribute) and child.attr in forbidden_attrs:
                    raise AssertionError(
                        f"Direct driver access {child.attr!r} inside {node.name}"
                    )
                if isinstance(child, ast.Name) and child.id == "sqlite3":
                    raise AssertionError(f"Direct sqlite3 reference inside {node.name}")
    assert targets.issubset(found), f"Missing separated functions: {sorted(targets - found)}"


def test_c18_repository_calculations_do_not_call_driver_directly() -> None:
    _assert_no_direct_driver_access(
        "history_repository.py",
        {
            "build_report",
            "search_cards",
            "has_cached_extraction",
            "_count_issue_flags",
            "_topic_coverage",
            "_resolve_cache_entry",
            "_dedupe_search_rows",
            "_aggregate_issue_flags",
            "_build_topic_coverage",
            "_build_coverage_report",
        },
    )


def test_csv_tsv_physical_lines_with_vt_ff_gs_crlf_and_multiline() -> None:
    from research_memory.history_extract import extract_from_blob, verify_card_evidence
    from research_memory.history_models import FORMAT_RULES_VERSIONS, RULES_VERSION

    assert RULES_VERSION == "hist-v1.3.0"
    assert FORMAT_RULES_VERSIONS == {".csv": "hist-v1.3.1", ".tsv": "hist-v1.3.1"}

    tsv_text = (
        "id\tnote\tval\r\n"
        "1\tbefore\vvt\fform\x1dgs\t10\r\n"
        "2\tafter_control\t20\r\n"
    )
    tout = extract_from_blob("docs/generation-study/search/B.tsv", tsv_text, "1" * 64)
    assert tout.status == "extracted"
    assert len(tout.cards) == 2
    assert tout.cards[0].locator == "row:2"
    assert tout.cards[0].quote == "1\tbefore\vvt\fform\x1dgs\t10"
    assert tout.cards[0].quote_verified is True
    assert tout.cards[1].locator == "row:3"
    assert tout.cards[1].quote == "2\tafter_control\t20"
    assert tout.cards[1].quote_verified is True

    # Автономная проверка без передачи lines= должна совпадать
    standalone = verify_card_evidence(
        full_text=tsv_text,
        locator="row:3",
        quote="2\tafter_control\t20",
        claim_text="id=2, note=after_control, val=20",
        context_text="id\tnote\tval",
        quote_cells=["2", "after_control", "20"],
    )
    assert standalone.quote_verified is True

    # CSV с CRLF, \v/\f/\x1d и многострочным полем в кавычках
    csv_text = (
        "id,note,val\r\n"
        '1,"lineA\v\f\x1dpart\r\nlineB",30\r\n'
        "2,final_row,40\r\n"
    )
    cout = extract_from_blob("docs/research/ctrl.csv", csv_text, "2" * 64)
    assert cout.status == "extracted"
    assert len(cout.cards) == 2
    assert cout.cards[0].locator == "line:2-3"
    assert cout.cards[0].quote == '1,"lineA\v\f\x1dpart\nlineB",30' or cout.cards[0].quote == (
        '1,"lineA\v\f\x1dpart\r\nlineB",30'
    )
    assert cout.cards[0].quote_verified is True
    assert cout.cards[1].locator == "row:4"
    assert cout.cards[1].quote == "2,final_row,40"
    assert cout.cards[1].quote_verified is True
