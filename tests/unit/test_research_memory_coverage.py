"""Красные/зелёные тесты переносимого реестра разбора утверждений (gf#944)."""

from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    path.write_text(body, encoding="utf-8")


def _run_cli(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(PROJECT_ROOT)}
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "research_memory.coverage", *args],
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )


def _seed_repo(tmp_path: Path) -> tuple[Path, Path, dict[str, dict[str, object]]]:
    repo = tmp_path / "repo"
    docs = repo / "docs" / "research"
    docs.mkdir(parents=True)
    f1 = "Строка один.\nСтрока два.\n"
    f2 = "Единственный вывод."
    (docs / "a.md").write_text(f1, encoding="utf-8")
    (docs / "b.md").write_text(f2, encoding="utf-8")
    s1 = "Строка один.\nСтрока два."
    rows = [
        {
            "id": "cc-a1",
            "path": "docs/research/a.md",
            "topic": "algorithms",
            "source_sha256": _sha256(f1),
            "locator": "line:1-2",
            "stage": "full",
            "parts": [
                {
                    "end": len("Строка один."),
                    "verdict": "verified",
                    "reason": "ok",
                    "refs": ["a.md"],
                },
                {"end": len(s1), "verdict": "superseded", "reason": "replaced", "refs": []},
            ],
        },
        {
            "id": "cc-b1",
            "path": "docs/research/b.md",
            "topic": "evaluation",
            "source_sha256": _sha256(f2),
            "locator": "line:1",
            "stage": "partial",
            "parts": [
                {"end": 5, "verdict": "insufficient", "reason": "no baseline", "refs": []},
            ],
        },
    ]
    reg = repo / "docs" / "research-memory" / "coverage.jsonl"
    _write_jsonl(reg, rows)
    return repo, reg, {"a": {"text": s1, "sha": _sha256(f1)}, "b": {"text": f2, "sha": _sha256(f2)}}


def test_check_valid_registry_report_and_show_part_quote(tmp_path: Path) -> None:
    """check выдаёт отсортированный отчёт, а show отдаёт стабильный part_id и точную цитату."""
    repo, _reg, info = _seed_repo(tmp_path)
    proc = _run_cli(repo, "check", "--repo-root", str(repo), "--expected-count", "2")
    assert proc.returncode == 0, proc.stderr
    report = json.loads(proc.stdout)
    assert report["ok"] is True
    assert report["total"] == 2
    assert report["expected_count"] == 2
    assert report["by_stage"] == {"full": 1, "partial": 1}
    assert report["by_verdict"] == {"insufficient": 1, "superseded": 1, "verified": 1}
    assert "algorithms" in report["by_topic"]
    assert "evaluation" in report["by_topic"]
    assert report["errors"] == []

    show_item = _run_cli(repo, "show", "--repo-root", str(repo), "--id", "cc-a1")
    assert show_item.returncode == 0, show_item.stderr
    data = json.loads(show_item.stdout)
    assert len(data["parts"]) == 2
    assert data["parts"][0]["part_id"] == "cc-a1#p0"
    assert data["parts"][0]["quote"] == "Строка один."
    assert data["parts"][1]["part_id"] == "cc-a1#p1"
    assert data["parts"][1]["quote"] == "\nСтрока два."
    assert data["source_sha256"] == info["a"]["sha"]

    show_part = _run_cli(repo, "show", "--repo-root", str(repo), "--id", "cc-a1#p0")
    assert show_part.returncode == 0, show_part.stderr
    pdata = json.loads(show_part.stdout)
    assert pdata["part_id"] == "cc-a1#p0"
    assert pdata["quote"] == "Строка один."


def test_check_rejects_gaps_hash_mismatch_duplicates_unsafe_path_and_count(tmp_path: Path) -> None:
    """check отказывает с ненулевым кодом на пробелах, подмене SHA, дублях и ../ пути."""
    repo, reg, info = _seed_repo(tmp_path)
    bad_count = _run_cli(repo, "check", "--repo-root", str(repo), "--expected-count", "99")
    assert bad_count.returncode != 0
    assert json.loads(bad_count.stdout)["ok"] is False

    base_sha = str(info["b"]["sha"])
    bad_rows = [
        {
            "id": "cc-gap",
            "path": "docs/research/b.md",
            "topic": "evaluation",
            "source_sha256": base_sha,
            "locator": "line:1",
            "stage": "full",
            "parts": [{"end": 4, "verdict": "verified", "reason": "short", "refs": []}],
        },
        {
            "id": "cc-badpath",
            "path": "../secret.md",
            "topic": "evaluation",
            "source_sha256": "0" * 64,
            "locator": "line:1",
            "stage": "pending",
            "parts": [],
        },
        {
            "id": "cc-duploc",
            "path": "docs/research/b.md",
            "topic": "evaluation",
            "source_sha256": base_sha,
            "locator": "line:1",
            "stage": "partial",
            "parts": [{"end": 3, "verdict": "verified", "reason": "dup addr", "refs": []}],
        },
        {
            "id": "cc-gap",
            "path": "docs/research/a.md",
            "topic": "algorithms",
            "source_sha256": str(info["a"]["sha"]),
            "locator": "line:1",
            "stage": "pending",
            "parts": [],
        },
        {
            **{
                "id": "cc-emptyreason",
                "path": "docs/research/b.md",
                "topic": "evaluation",
                "source_sha256": base_sha,
                "locator": "line:1",
                "stage": "partial",
            },
            "parts": [{"end": 3, "verdict": "verified", "reason": "   ", "refs": []}],
        },
    ]
    _write_jsonl(reg, bad_rows)
    proc = _run_cli(repo, "check", "--repo-root", str(repo), "--expected-count", "5")
    assert proc.returncode != 0
    errors = "\n".join(json.loads(proc.stdout)["errors"])
    assert "gap" in errors or "не покрывает" in errors
    assert "дубликат id" in errors
    assert "дубликат адреса" in errors
    assert "небезопасный" in errors
    assert "reason must be non-empty" in errors


def _exp_item(item_id: str, sha: object, locator: str, text: object) -> dict[str, object]:
    return {"id": item_id, "source_sha256": sha, "locator": locator, "text": text}


def _run_delta_json(
    tmp_path: Path, repo: Path, payload: list[dict[str, object]]
) -> tuple[dict[str, object], Path]:
    inp = tmp_path / "export.json"
    out = tmp_path / "delta.json"
    inp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    proc = _run_cli(
        repo, "delta", "--repo-root", str(repo), "--input", str(inp), "--output", str(out)
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout), out


def test_delta_outputs_only_new_changed_incomplete_and_ignores_stale(tmp_path: Path) -> None:
    """delta не блокируется сменой SHA входа, пропускает full и не тащит stale в очередь."""
    repo, reg, info = _seed_repo(tmp_path)
    # Добавим stale запись, которой нет во входе
    existing = [json.loads(line) for line in reg.read_text(encoding="utf-8").splitlines() if line]
    existing.append(
        {
            "id": "cc-stale",
            "path": "docs/research/a.md",
            "topic": "algorithms",
            "source_sha256": "f" * 64,
            "locator": "line:99",
            "stage": "pending",
            "parts": [],
        }
    )
    _write_jsonl(reg, existing)

    changed_sha = "1" * 64
    new_sha = "2" * 64
    stats, out = _run_delta_json(
        tmp_path,
        repo,
        [
            _exp_item("cc-a1", info["a"]["sha"], "line:1-2", info["a"]["text"]),
            _exp_item("cc-b1", info["b"]["sha"], "line:1", info["b"]["text"]),
            _exp_item("cc-a1", changed_sha, "line:1-2", "new text"),
            _exp_item("cc-new", new_sha, "line:1", "fresh"),
        ],
    )
    assert stats["skipped_full"] == 1
    assert stats["incomplete"] == 1
    assert stats["changed"] == 1
    assert stats["new"] == 1
    assert stats["stale_not_carried"] == 1
    assert stats["output_count"] == 3

    queue = json.loads(out.read_text(encoding="utf-8"))
    ids = [(item["id"], item["source_sha256"]) for item in queue]
    assert ids == [
        ("cc-b1", info["b"]["sha"]),
        ("cc-a1", changed_sha),
        ("cc-new", new_sha),
    ]
    assert all(item["id"] != "cc-stale" for item in queue)


def test_load_coverage_returns_empty_when_missing_and_validates_strictly(tmp_path: Path) -> None:
    """load_coverage возвращает [] без файла, не читает исходники и строго валидирует модель."""
    from pydantic import ValidationError

    from research_memory.coverage import load_coverage

    empty_repo = tmp_path / "empty"
    empty_repo.mkdir()
    assert load_coverage(empty_repo) == []

    reg = empty_repo / "docs" / "research-memory" / "coverage.jsonl"
    _write_jsonl(
        reg,
        [
            {
                "id": "cc-mem-1",
                "path": "docs/research/absent.md",
                "topic": "architecture",
                "source_sha256": "a" * 64,
                "locator": "line:1",
                "stage": "full",
                "parts": [
                    {"end": 10, "verdict": "verified", "reason": "ok", "refs": []},
                ],
            }
        ],
    )
    items = load_coverage(empty_repo)
    assert len(items) == 1
    assert items[0].id == "cc-mem-1"
    assert isinstance(items[0].parts[0].verdict, str)
    assert items[0].parts[0].verdict == "verified"

    _write_jsonl(reg, [{"id": "cc-bad", "extra": 1}])
    with pytest.raises(ValidationError):
        load_coverage(empty_repo)


def test_coverage_modules_do_not_access_sqlite() -> None:
    """Модули coverage*.py не используют sqlite3."""
    found = sorted((PROJECT_ROOT / "research_memory").glob("coverage*.py"))
    assert found
    for path in found:
        nodes = list(ast.walk(ast.parse(path.read_text(encoding="utf-8"))))
        imports = [
            alias.name.split(".")[0]
            for n in nodes
            if isinstance(n, ast.Import)
            for alias in n.names
        ]
        from_imports = [
            n.module.split(".")[0] for n in nodes if isinstance(n, ast.ImportFrom) and n.module
        ]
        assert "sqlite3" not in imports, path
        assert "sqlite3" not in from_imports, path


def _write_lock(reg: Path) -> Path:
    lock = reg.parent / "coverage.sha256"
    lock.write_text(hashlib.sha256(reg.read_bytes()).hexdigest() + "\n", encoding="utf-8")
    return lock


def test_check_require_full_rejects_incomplete_whitespace_missing_ref_parent_symlink(
    tmp_path: Path,
) -> None:
    """check --require-full ловит pending/partial, пробельную часть, битый ref и симлинк."""
    repo = tmp_path / "repo"
    docs = repo / "docs" / "research"
    docs.mkdir(parents=True)
    text_ok = "Первая строка.   Вторая."
    (docs / "ok.md").write_text(text_ok, encoding="utf-8")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("Снаружи.", encoding="utf-8")
    (docs / "symdir").symlink_to(outside)

    rows = [
        {
            "id": "cc-part-ws",
            "path": "docs/research/ok.md",
            "topic": "algorithms",
            "source_sha256": _sha256(text_ok),
            "locator": "line:1",
            "stage": "full",
            "parts": [
                {"end": len("Первая строка."), "verdict": "verified", "reason": "ok", "refs": []},
                {
                    "end": len("Первая строка.   "),
                    "verdict": "insufficient",
                    "reason": "ws",
                    "refs": [],
                },
                {
                    "end": len(text_ok),
                    "verdict": "verified",
                    "reason": "ok",
                    "refs": ["docs/research/no-such-ref.md"],
                },
            ],
        },
        {
            "id": "cc-notfull",
            "path": "docs/research/ok.md",
            "topic": "algorithms",
            "source_sha256": _sha256(text_ok),
            "locator": "line:1",
            "stage": "partial",
            "parts": [{"end": 5, "verdict": "verified", "reason": "half", "refs": []}],
        },
        {
            "id": "cc-symparent",
            "path": "docs/research/symdir/x.md",
            "topic": "algorithms",
            "source_sha256": _sha256("Снаружи."),
            "locator": "line:1",
            "stage": "full",
            "parts": [{"end": len("Снаружи."), "verdict": "verified", "reason": "ok", "refs": []}],
        },
    ]
    reg = repo / "docs" / "research-memory" / "coverage.jsonl"
    _write_jsonl(reg, rows)
    _write_lock(reg)

    proc = _run_cli(
        repo, "check", "--repo-root", str(repo), "--expected-count", "3", "--require-full"
    )
    assert proc.returncode != 0
    errors = "\n".join(json.loads(proc.stdout)["errors"])
    assert "require-full" in errors or "stage=partial" in errors
    assert "пробельн" in errors or "пуст" in errors
    assert "no-such-ref.md" in errors
    assert "симлинк" in errors


def test_delta_counts_removed_when_file_changes_with_new_id(tmp_path: Path) -> None:
    """delta считает removed по отсутствующей паре sha+locator даже при новом id."""
    repo, _reg, info = _seed_repo(tmp_path)
    stats, _out = _run_delta_json(
        tmp_path,
        repo,
        [
            _exp_item("cc-a1-v2-new-id", "3" * 64, "line:1-2", "updated"),
            _exp_item("cc-b1", info["b"]["sha"], "line:1", info["b"]["text"]),
        ],
    )
    assert stats["removed"] == 1
    assert stats["new"] == 1
    assert stats["incomplete"] == 1


def test_sync_reads_all_from_consolidate_export_and_is_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """sync забирает все записи из export_verification_queue без усечения и идемпотентен."""
    from research_memory import consolidate, coverage
    from research_memory.verification_models import VerificationInputItem

    repo, reg, info = _seed_repo(tmp_path)
    out = tmp_path / "synced.json"
    seen_limits: list[int] = []
    exported = [
        VerificationInputItem(
            id="cc-a1",
            source_sha256=str(info["a"]["sha"]),
            locator="line:1-2",
            text=str(info["a"]["text"]),
        ),
        VerificationInputItem(
            id="cc-extra",
            source_sha256="4" * 64,
            locator="line:1",
            text="extra claim",
        ),
    ]

    def _fake_export(_state_dir: Path, *, limit: int = 20) -> list[VerificationInputItem]:
        seen_limits.append(limit)
        return exported[:limit]

    monkeypatch.setattr(consolidate, "export_verification_queue", _fake_export)
    stats1 = coverage.sync_coverage(
        repo_root=repo, state_dir=tmp_path / "st", output_path=out, registry=reg
    )
    stats2 = coverage.sync_coverage(
        repo_root=repo, state_dir=tmp_path / "st", output_path=out, registry=reg
    )
    assert seen_limits and seen_limits[0] >= 1024
    assert stats1.output_count == 1
    assert stats1.skipped_full == 1
    assert stats1.new == 1
    assert stats2 == stats1
    assert json.loads(out.read_text(encoding="utf-8"))[0]["id"] == "cc-extra"


def test_check_require_full_verifies_coverage_sha256_lock_file(tmp_path: Path) -> None:
    """check --require-full требует совпадения docs/research-memory/coverage.sha256."""
    repo = tmp_path / "repo"
    docs = repo / "docs" / "research"
    docs.mkdir(parents=True)
    body = "Точный текст."
    (docs / "s.md").write_text(body, encoding="utf-8")
    row = {
        "id": "cc-s1",
        "path": "docs/research/s.md",
        "topic": "evaluation",
        "source_sha256": _sha256(body),
        "locator": "line:1",
        "stage": "full",
        "parts": [{"end": len(body), "verdict": "verified", "reason": "initial", "refs": []}],
    }
    reg = repo / "docs" / "research-memory" / "coverage.jsonl"
    _write_jsonl(reg, [row])

    # Без coverage.sha256 -> отказ при --require-full
    missing_lock = _run_cli(
        repo, "check", "--repo-root", str(repo), "--expected-count", "1", "--require-full"
    )
    assert missing_lock.returncode != 0
    assert "coverage.sha256" in "\n".join(json.loads(missing_lock.stdout)["errors"])

    # С верным coverage.sha256 -> успех
    _write_lock(reg)
    ok = _run_cli(
        repo, "check", "--repo-root", str(repo), "--expected-count", "1", "--require-full"
    )
    assert ok.returncode == 0, ok.stderr

    # Подмена reason при допустимом диапазоне без обновления lock -> отказ
    tampered = {**row, "parts": [{**row["parts"][0], "reason": "tampered"}]}
    _write_jsonl(reg, [tampered])
    bad = _run_cli(
        repo, "check", "--repo-root", str(repo), "--expected-count", "1", "--require-full"
    )
    assert bad.returncode != 0
    assert "coverage.sha256" in "\n".join(json.loads(bad.stdout)["errors"])


def test_delta_and_sync_reject_mismatched_lock_without_writing_output(tmp_path: Path) -> None:
    """При наличии coverage.sha256 и подмене coverage.jsonl delta/sync отказывают без записи."""
    from research_memory import consolidate, coverage

    repo, reg, info = _seed_repo(tmp_path)
    _write_lock(reg)
    # Подменим файл после создания lock
    reg.write_text(reg.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    # Перезапишем первую строку чтобы точно сменить SHA
    first = json.loads(reg.read_text(encoding="utf-8").splitlines()[0])
    first["topic"] = "tampered-topic"
    _write_jsonl(reg, [first])

    out_delta = tmp_path / "delta_blocked.json"
    stats_err_out, _ = (None, None)
    inp = tmp_path / "exp.json"
    inp.write_text(
        json.dumps([_exp_item("cc-a1", info["a"]["sha"], "line:1-2", info["a"]["text"])]),
        encoding="utf-8",
    )
    proc = _run_cli(
        repo, "delta", "--repo-root", str(repo), "--input", str(inp), "--output", str(out_delta)
    )
    assert proc.returncode != 0
    assert "coverage.sha256" in proc.stderr
    assert not out_delta.exists()

    out_sync = tmp_path / "sync_blocked.json"
    called: list[int] = []
    # sync должен отказать до вызова export_verification_queue и без записи файла
    def _fail_if_called(_state_dir: Path, *, limit: int = 20) -> list[object]:
        called.append(limit)
        return []

    monkey = pytest.MonkeyPatch()
    monkey.setattr(consolidate, "export_verification_queue", _fail_if_called)
    try:
        with pytest.raises(ValueError, match=r"coverage\.sha256"):
            coverage.sync_coverage(
                repo_root=repo, state_dir=tmp_path / "st", output_path=out_sync, registry=reg
            )
    finally:
        monkey.undo()
    assert not out_sync.exists()
    assert not called
    assert (stats_err_out, _) == (None, None)


def test_is_safe_rel_path_rejects_incoming_and_env_in_any_component() -> None:
    """incoming и .env* запрещены в любом сегменте пути и refs."""
    from research_memory.coverage_models import is_safe_rel_path

    for bad in (
        "docs/incoming/note.md",
        "incoming/note.md",
        "docs/.env/file.md",
        "docs/.env.local/sub.md",
        "docs/research/.env.prod",
        ".env",
    ):
        assert not is_safe_rel_path(bad), bad
    assert is_safe_rel_path("docs/research/gf863-results.md")


def test_check_coverage_reads_each_source_file_once_per_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """При нескольких адресах в одном исходнике файл читается и хешируется ровно один раз."""
    from research_memory import coverage

    repo = tmp_path / "repo"
    docs = repo / "docs" / "research"
    docs.mkdir(parents=True)
    text = "Строка 1.\nСтрока 2.\nСтрока 3.\n"
    target = docs / "multi.md"
    target.write_text(text, encoding="utf-8")
    sha = _sha256(text)
    rows = [
        {
            "id": f"cc-m{i}",
            "path": "docs/research/multi.md",
            "topic": "algorithms",
            "source_sha256": sha,
            "locator": f"line:{i}",
            "stage": "full",
            "parts": [{"end": len(f"Строка {i}."), "verdict": "verified", "reason": "ok",
                       "refs": []}],
        }
        for i in (1, 2, 3)
    ]
    reg = repo / "docs" / "research-memory" / "coverage.jsonl"
    _write_jsonl(reg, rows)

    reads = 0
    orig_read_bytes = Path.read_bytes

    def _counting_read_bytes(self: Path) -> bytes:
        nonlocal reads
        if self.resolve() == target.resolve():
            reads += 1
        return orig_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", _counting_read_bytes)
    report = coverage.check_coverage(repo, expected_count=3)
    assert report.ok is True
    assert reads == 1
