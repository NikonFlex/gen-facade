"""Сквозные проверки CLI, MCP stdio, смотрелки, backlog resume, rundo и CI."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def seeded_state_dir(tmp_path_factory) -> Path:
    from research_memory.service import MemoryService

    state_dir = tmp_path_factory.mktemp("rm-int-state")
    MemoryService(repo_root=ROOT, state_dir=state_dir).build_index()
    return state_dir


def _copy_state(seeded: Path, dst: Path) -> Path:
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("research_memory.sqlite3", "research_runs.sqlite3"):
        src = seeded / name
        if src.is_file():
            shutil.copy2(src, dst / name)
    return dst


def _cli(state_dir: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "research_memory", "--state-dir", str(state_dir), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def test_cli_end_to_end_build_search_context_gaps_and_codegen_check(tmp_path, seeded_state_dir):
    state_dir = _copy_state(seeded_state_dir, tmp_path / "rm")
    assert _cli(state_dir, "codegen", "--check").returncode == 0
    found = _cli(
        state_dir,
        "search",
        "Как получить три разных полноценных фасада отталкиванием вариантов?",
        "--json",
    )
    assert found.returncode == 0, found.stderr
    data = json.loads(found.stdout)
    assert any("gf863" in item["path"].lower() for item in data["hits"])

    ctx = _cli(
        state_dir,
        "context",
        "Как получить три разных полноценных фасада отталкиванием вариантов?",
    )
    assert ctx.returncode == 0
    assert "gf863" in ctx.stdout.lower()

    gaps = _cli(state_dir, "gaps", "--json")
    assert gaps.returncode == 0
    assert "topics" in json.loads(gaps.stdout)


def test_mcp_stdio_initialize_list_and_call_search(tmp_path, seeded_state_dir):
    state_dir = _copy_state(seeded_state_dir, tmp_path / "rm")
    requests = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05"},
        },
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "research_memory_search",
                "arguments": {
                    "query": "Как получить три разных полноценных фасада отталкиванием вариантов?",
                    "limit": 5,
                },
            },
        },
    ]
    payload = "\n".join(json.dumps(r, ensure_ascii=False) for r in requests) + "\n"
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "research_memory", "--state-dir", str(state_dir), "mcp"],
        cwd=ROOT,
        input=payload,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    assert len(lines) == 3
    tool_names = {tool["name"] for tool in lines[1]["result"]["tools"]}
    assert "research_memory_search" in tool_names
    assert "research_memory_register_run" in tool_names
    content_text = lines[2]["result"]["content"][0]["text"]
    assert "gf863" in content_text.lower()


def test_mcp_handles_notification_bad_json_and_strict_result_types(tmp_path):
    from research_memory.generated.enums import RefusalCode
    from research_memory.mcp import handle_request
    from research_memory.service import MemoryService
    from research_memory.state import MemoryRefusal

    svc = MemoryService(repo_root=ROOT, state_dir=tmp_path / "rm")
    svc.index_store.initialize()
    svc.ledger_store.initialize()

    # notifications/initialized не получает ответа
    assert handle_request(svc, {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    # Битая JSON-строка в stdio не роняет цикл
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "research_memory", "--state-dir", str(tmp_path / "rm"), "mcp"],
        cwd=ROOT,
        input='{bad json\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n',
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    out_lines = [json.loads(line) for line in proc.stdout.strip().splitlines() if line.strip()]
    assert out_lines[0]["error"]["code"] == -32700
    assert out_lines[1]["id"] == 2

    # Строка вместо dict в measurements отклоняется явно
    run = svc.register_run(
        protocol={
            "question": "q",
            "method": "m",
            "code_revision": "r",
            "dataset_split": "s",
            "weights": "w",
            "settings": {},
            "metrics": ["x"],
            "budget": {"n": 1},
            "seed": 0,
        },
        executor="e1",
        worktree="w1",
    )
    with pytest.raises(MemoryRefusal) as bad_type:
        svc.finish_run(
            run_id=run.run_id,
            result={
                "executor": "e1",
                "measurements": "not-a-dict",
                "conclusion": "c",
                "limitations": [],
                "dead_ends": [],
                "next_question": "nq",
            },
        )
    assert bad_type.value.code is RefusalCode.MISSING_RESULT_FIELDS


def test_viewer_exposes_research_memory_page_and_gap_api(tmp_path, seeded_state_dir):
    from fastapi.testclient import TestClient

    from genfacade.config import load
    from genfacade.viewer.app import create_app

    state_dir = _copy_state(seeded_state_dir, tmp_path / "rm")

    cfg = load()
    viewer_paths = cfg.viewer.paths.model_copy(update={"runs_dir": tmp_path / "runs"})
    viewer_cfg = cfg.viewer.model_copy(update={"paths": viewer_paths})
    app = create_app(
        cfg.model_copy(update={"viewer": viewer_cfg}),
        research_memory_state_dir=state_dir,
    )
    client = TestClient(app)

    page = client.get("/research-memory")
    assert page.status_code == 200
    assert "research-memory" in page.text.lower() or "память исследований" in page.text.lower()

    gaps = client.get("/api/research-memory/gaps")
    assert gaps.status_code == 200
    assert "topics" in gaps.json()

    searched = client.get(
        "/api/research-memory/search",
        params={"q": "Как получить три разных полноценных фасада отталкиванием вариантов?"},
    )
    assert searched.status_code == 200
    assert any("gf863" in hit["path"].lower() for hit in searched.json()["hits"])


def test_rundo_prompt_and_backlog_resume_share_research_context(
    tmp_path, monkeypatch, seeded_state_dir
):
    from tools.bb.rundo.config import Role
    from tools.bb.rundo.prompts import PromptContext, build

    state_dir = _copy_state(seeded_state_dir, tmp_path / "rm")
    monkeypatch.setenv("RESEARCH_MEMORY_STATE_DIR", str(state_dir))

    query = "Как получить три разных полноценных фасада отталкиванием вариантов?"
    prompt = build(
        Role.PLAN,
        PromptContext(number="942", worktree=str(ROOT), exchange=str(tmp_path), request=query),
    )
    assert "gf863" in prompt.lower()

    # Проверка прямого запуска `python3 tools/backlog.py resume 942` как скрипта без PYTHONPATH
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(ROOT / "tools" / "backlog.py"), "resume", "942"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "research memory" in proc.stdout.lower()


def test_ci_check_diff_catches_broken_research_link(tmp_path):
    from research_memory.ci_check import check_research_diff

    bad_file = tmp_path / "docs" / "research" / "exp-new.md"
    bad_file.parent.mkdir(parents=True)
    bad_file.write_text(
        "# Новый опыт\n\nСмотри [пропавший](missing-report.md).\n",
        encoding="utf-8",
    )
    findings = check_research_diff(repo_root=tmp_path, changed_paths=["docs/research/exp-new.md"])
    assert any(f.kind == "broken_link" and "missing-report.md" in f.message for f in findings)


def test_ci_check_diff_catches_unrecorded_research_result(tmp_path):
    from research_memory.ci_check import check_research_diff

    result_file = tmp_path / "docs" / "research" / "exp-999-summary.json"
    result_file.parent.mkdir(parents=True)
    result_file.write_text('{"strict_triples": 12}\n', encoding="utf-8")
    findings = check_research_diff(
        repo_root=tmp_path,
        changed_paths=["docs/research/exp-999-summary.json"],
        state_dir=tmp_path / "rm",
    )
    assert any(f.kind == "unrecorded_result" for f in findings)


def test_managed_run_command_auto_registers_and_records_outcome(tmp_path, seeded_state_dir):
    from research_memory.generated.enums import RunState
    from research_memory.service import MemoryService

    state_dir = _copy_state(seeded_state_dir, tmp_path / "rm")
    ok_proc = _cli(
        state_dir,
        "run",
        "--question",
        "Проверить авторегистрацию успешной команды",
        "--method",
        "smoke-auto",
        "--",
        sys.executable,
        "-c",
        "import json; print(json.dumps({'score': 0.91}))",
    )
    assert ok_proc.returncode == 0, ok_proc.stderr
    svc = MemoryService(repo_root=ROOT, state_dir=state_dir)
    runs = svc.list_runs()
    assert len(runs) == 1
    assert runs[0].state is RunState.COMPLETED
    assert runs[0].result is not None
    assert runs[0].result["measurements"].get("score") == 0.91

    fail_proc = _cli(
        state_dir,
        "run",
        "--question",
        "Проверить авторегистрацию упавшей команды",
        "--method",
        "smoke-fail",
        "--",
        sys.executable,
        "-c",
        "raise SystemExit(3)",
    )
    assert fail_proc.returncode == 3
    runs_after = svc.list_runs()
    failed = [r for r in runs_after if r.method == "smoke-fail"]
    assert len(failed) == 1
    assert failed[0].state is RunState.FAILED
    assert failed[0].failure_reason

    # Отсутствующий исполняемый файл -> FAILED (не вечный running)
    missing_code, missing_run = svc.run_managed(
        question="Несуществующая команда",
        method="smoke-missing-bin",
        command=["definitely_no_such_binary_942"],
    )
    assert missing_code == 127
    assert missing_run.state is RunState.FAILED
    assert "os_error" in missing_run.failure_reason

    # Таймаут -> FAILED (не вечный running)
    timeout_code, timeout_run = svc.run_managed(
        question="Таймаут команды",
        method="smoke-timeout",
        command=[sys.executable, "-c", "import time; time.sleep(5)"],
        timeout_s=0.1,
    )
    assert timeout_code == 124
    assert timeout_run.state is RunState.FAILED
    assert "timeout" in timeout_run.failure_reason

    # Перефразировка вопроса с тем же протоколом -> дубль!
    import pytest

    from research_memory.generated.enums import RefusalCode
    from research_memory.state import MemoryRefusal

    with pytest.raises(MemoryRefusal) as dup_exc:
        svc.run_managed(
            question="Совсем другая формулировка вопроса",
            method="smoke-auto",
            command=[sys.executable, "-c", "import json; print(json.dumps({'score': 0.91}))"],
        )
    assert dup_exc.value.code is RefusalCode.DUPLICATE_COMPLETED_RUN
    assert dup_exc.value.details.get("result") is not None
