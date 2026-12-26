"""Проверки каркаса 15 пакетов lume, import-linter, wheel_smoke и post-merge (gf#870)."""

from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
import tomllib
import urllib.error
from pathlib import Path
from unittest import mock

import pytest

from tools import diff_cover_gate, post_merge

ROOT = Path(__file__).resolve().parents[2]
TIER_1 = ("lume.contracts",)
TIER_2 = ("lume.ingest", "lume.geometry", "lume.rays", "lume.metrics_core", "lume.inference")
TIER_3 = ("lume.intent", "lume.compiler", "lume.model", "lume.cad", "lume.data")
TIER_4 = ("lume.pipeline",)
TIER_5 = ("lume.studio", "lume.cli", "lume.bench")
ALL_LUME = TIER_1 + TIER_2 + TIER_3 + TIER_4 + TIER_5
BENCH_FORBIDDEN = {
    "lume.pipeline",
    "lume.intent",
    "lume.compiler",
    "lume.model",
    "lume.cad",
    "lume.data",
    "lume.ingest",
    "lume.geometry",
    "lume.rays",
    "lume.inference",
    "lume.studio",
    "lume.cli",
}
EXPECTED_LAYERS = [set(TIER_5), set(TIER_4), set(TIER_3), set(TIER_2), set(TIER_1)]
BLOCK_LABEL = "post-merge-red"
RUN_ENV = {"GITHUB_REPOSITORY": "o/r", "RUN_URL": "https://example.test/run/1"}


def _drop_shadowed_lume(tests_dir: Path) -> None:
    old = sys.modules.get("lume")
    old_file = getattr(old, "__file__", None) if old is not None else None
    if old_file and Path(old_file).resolve().is_relative_to(tests_dir):
        for key in [k for k in sys.modules if k == "lume" or k.startswith("lume.")]:
            del sys.modules[key]


def _require_module(name: str):
    tests_dir = (ROOT / "tests").resolve()
    is_lume = name == "lume" or name.startswith("lume.")
    clean = [p for p in sys.path if not is_lume or Path(p or ".").resolve() != tests_dir]
    if is_lume:
        _drop_shadowed_lume(tests_dir)
    try:
        with mock.patch.object(sys, "path", clean):
            return importlib.import_module(name)
    except ImportError as exc:
        pytest.fail(f"модуль {name} недоступен: {exc}")


def _require_attr(obj: object, name: str):
    if not hasattr(obj, name):
        pytest.fail(f"отсутствует атрибут {name} у {obj}")
    return getattr(obj, name)


def _load_pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _expand_layer(raw: str, containers: list[str]) -> set[str]:
    sep = "|" if "|" in raw else ":"
    parts = [item.strip().strip("()") for item in raw.split(sep)]
    if not containers:
        return {item for item in parts if item}
    return {
        item if item.startswith(f"{c}.") else f"{c}.{item}"
        for c in containers
        for item in parts
        if item
    }


def _contract_set(contract: dict, field: str) -> set[str]:
    return {str(item) for item in contract.get(field, [])}


def _write_cov_xml(path: Path, source_root: Path, rel_paths: list[str]) -> None:
    classes = "".join(f'<class filename="{rel}"><lines/></class>' for rel in rel_paths)
    xml = (
        f"<coverage><sources><source>{source_root}</source></sources>"
        f"<packages>{classes}</packages></coverage>"
    )
    path.write_text(xml, encoding="utf-8")


def _configure_diff_cover(tmp_path: Path, monkeypatch, changed: list[str], covered: list[str]):
    report = tmp_path / "coverage-pr.xml"
    stamp = tmp_path / "coverage-pr.stamp"
    stamp.write_text("", encoding="utf-8")
    _write_cov_xml(report, tmp_path, covered)
    stamp_time = report.stat().st_mtime - 5.0
    os.utime(stamp, (stamp_time, stamp_time))
    monkeypatch.setattr(diff_cover_gate, "ROOT", tmp_path)
    monkeypatch.setattr(diff_cover_gate, "REPORT", report)
    monkeypatch.setattr(diff_cover_gate, "STAMP", stamp)
    monkeypatch.setattr(diff_cover_gate, "check_base", lambda _name: None)
    monkeypatch.setattr(diff_cover_gate, "changed_files", lambda _name: list(changed))


def _capture_diff_cover(monkeypatch, lume_rc: int = 0) -> list[list[str]]:
    seen_cmds: list[list[str]] = []

    def fake_run(cmd, **_kwargs):
        seen_cmds.append(list(cmd))
        rc = lume_rc if "--fail-under=100" in cmd else 0
        return subprocess.CompletedProcess(cmd, rc)

    monkeypatch.setattr(diff_cover_gate.subprocess, "run", fake_run)
    return seen_cmds


def _write_junit(path: Path, cases: dict[str, bool]) -> None:
    items = []
    for full_name, passed in cases.items():
        cls_name, test_name = full_name.split("::", 1)
        body = "" if passed else '<failure message="boom"/>'
        items.append(f'<testcase classname="{cls_name}" name="{test_name}">{body}</testcase>')
    path.write_text(f"<testsuite>{''.join(items)}</testsuite>", encoding="utf-8")


def _verdict_ns(tmp_path: Path, first: Path, retry: Path, prev_name: str):
    out = tmp_path / "out.txt"
    ns = argparse.Namespace(
        junit=str(first),
        retry_junit=str(retry),
        prev_failed=str(tmp_path / prev_name),
        out_failed=str(out),
        base="a",
        head="b",
    )
    return ns, out


class _BlockFakeApi:
    """Подмена GitHub API для задач и метки блокировки post-merge-red."""

    def __init__(self, issues: dict[str, dict], broken: frozenset[str] = frozenset()) -> None:
        self.issues = issues
        self.broken = broken
        self.calls: list[tuple[str, str, dict | None]] = []
        self.label_active = False

    def __call__(self, method: str, path: str, body: dict | None = None):
        self.calls.append((method, path, body))
        if BLOCK_LABEL in path or (body and BLOCK_LABEL in json.dumps(body)):
            return self._handle_label(method, path)
        return self._handle_issue(method, path)

    def _handle_label(self, method: str, path: str):
        if method == "GET" and not self.label_active:
            raise urllib.error.HTTPError(
                path, 404, "not found", None, None,  # type: ignore[arg-type]
            )
        if method == "GET":
            return {"name": BLOCK_LABEL}
        if method in {"POST", "PUT", "PATCH"}:
            self.label_active = True
            return {"name": BLOCK_LABEL}
        if method == "DELETE":
            self.label_active = False
        return None

    def _handle_issue(self, method: str, path: str):
        parts = path.split("/")
        num = parts[5] if len(parts) > 5 else ""
        if num in self.broken:
            raise urllib.error.URLError("network down")
        if method == "GET":
            return self.issues[num] if num in self.issues else []
        return None

    def patched(self, num: str) -> bool:
        target = f"/repos/o/r/issues/{num}"
        return any(m == "PATCH" and p == target for m, p, _b in self.calls)


def test_lume_all_15_packages_importable():
    """Пакет lume и все 15 компонентов 5-ярусного DAG импортируются."""
    _require_module("lume")
    for mod_name in ALL_LUME:
        _require_module(mod_name)


def test_lume_cli_version_and_help(capsys):
    """CLI lume.cli:main поддерживает --version и --help с кодом 0."""
    cli_mod = _require_module("lume.cli")
    main_fn = _require_attr(cli_mod, "main")
    assert main_fn(["--version"]) == 0
    version_out = capsys.readouterr().out
    assert "lume" in version_out.lower()
    assert main_fn(["--help"]) == 0
    help_out = capsys.readouterr().out
    assert "lume" in help_out.lower()


def test_lume_python_m_version():
    """Запуск python -m lume --version завершается с кодом 0."""
    _require_module("lume")
    proc = subprocess.run(
        [sys.executable, "-m", "lume", "--version"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert "lume" in (proc.stdout + proc.stderr).lower()


def test_pyproject_registers_lume_package_and_tools():
    """pyproject.toml регистрирует скрипт, пакеты, покрытие, deptry и root_packages."""
    cfg = _load_pyproject()
    scripts = cfg.get("project", {}).get("scripts", {})
    assert scripts.get("lume") == "lume.cli:main"
    includes = cfg.get("tool", {}).get("setuptools", {}).get("packages", {}).get("find", {})
    assert "lume*" in includes.get("include", [])
    cov_src = cfg.get("tool", {}).get("coverage", {}).get("run", {}).get("source", [])
    assert "lume" in cov_src
    known_fp = cfg.get("tool", {}).get("deptry", {}).get("known_first_party", [])
    assert "lume" in known_fp
    linter = cfg.get("tool", {}).get("importlinter", {})
    roots = linter.get("root_packages", [])
    assert {"genfacade", "lume"}.issubset(set(roots))


def test_importlinter_forbids_genfacade_tests_tools_from_lume():
    """Контракт запрещает импортировать genfacade, tests и tools из lume."""
    contracts = _load_pyproject().get("tool", {}).get("importlinter", {}).get("contracts", [])
    target = {"genfacade", "tests", "tools"}
    matched = [
        c
        for c in contracts
        if c.get("type") == "forbidden"
        and "lume" in _contract_set(c, "source_modules")
        and target.issubset(_contract_set(c, "forbidden_modules"))
    ]
    assert matched, "нет forbidden-контракта: lume -> genfacade/tests/tools"


def test_importlinter_five_tier_layers_and_independence():
    """Заданы 5-ярусный layers и independence внутри ярусов 2, 3 и 5."""
    contracts = _load_pyproject().get("tool", {}).get("importlinter", {}).get("contracts", [])
    layers_hits = []
    for item in contracts:
        if item.get("type") != "layers":
            continue
        containers = item.get("containers", [])
        expanded = [_expand_layer(row, containers) for row in item.get("layers", [])]
        if expanded == EXPECTED_LAYERS:
            layers_hits.append(item)
    assert layers_hits, "нет 5-ярусного layers-контракта для lume"
    indep_sets = [
        _contract_set(c, "modules") for c in contracts if c.get("type") == "independence"
    ]
    for tier in (TIER_2, TIER_3, TIER_5):
        assert set(tier) in indep_sets, f"нет independence-контракта для {tier}"


def test_importlinter_isolates_lume_bench():
    """Контракт изолирует lume.bench от генераторных и интерфейсных модулей."""
    contracts = _load_pyproject().get("tool", {}).get("importlinter", {}).get("contracts", [])
    matched = [
        c
        for c in contracts
        if c.get("type") == "forbidden"
        and "lume.bench" in _contract_set(c, "source_modules")
        and BENCH_FORBIDDEN.issubset(_contract_set(c, "forbidden_modules"))
    ]
    assert matched, "нет forbidden-контракта изоляции lume.bench"


def test_check_sh_wires_lume_cov_vulture_jscpd():
    """tools/check.sh включает lume в pytest --cov, vulture и jscpd."""
    lines = (ROOT / "tools" / "check.sh").read_text(encoding="utf-8").splitlines()
    assert any("--cov=lume" in line for line in lines)
    assert any("vulture" in line and "lume" in line for line in lines)
    assert any("jscpd" in line and "lume" in line for line in lines)


def test_diff_cover_gate_catches_missed_lume_file(tmp_path, monkeypatch, capsys):
    """Изменённый файл lume/, отсутствующий в XML покрытия, даёт код 1."""
    target = "lume/contracts/__init__.py"
    _configure_diff_cover(tmp_path, monkeypatch, [target], [])
    assert diff_cover_gate.check_covered([target]) == [target]
    assert diff_cover_gate.main([]) == 1
    assert target in capsys.readouterr().err


def test_diff_cover_gate_enforces_100_percent_for_lume(tmp_path, monkeypatch):
    """Даже при зелёном пороге 80% провал покрытия lume/* (100%) даёт код 1."""
    target = "lume/contracts/__init__.py"
    _configure_diff_cover(tmp_path, monkeypatch, [target], [target])
    seen_cmds = _capture_diff_cover(monkeypatch, lume_rc=1)
    assert diff_cover_gate.main([]) == 1
    lume_cmds = [cmd for cmd in seen_cmds if "--fail-under=100" in cmd]
    assert lume_cmds, "нет второго вызова diff-cover с --fail-under=100 для lume/"
    assert "--include" in lume_cmds[0] and "lume/*" in lume_cmds[0]


@pytest.mark.parametrize(
    ("target", "expected_calls"),
    [("lume/contracts/__init__.py", 2), ("genfacade/schema.py", 1)],
)
def test_diff_cover_gate_call_count(tmp_path, monkeypatch, target, expected_calls):
    """При правках в lume/ вызываются оба порога; без них — только общий."""
    _configure_diff_cover(tmp_path, monkeypatch, [target], [target])
    seen_cmds = _capture_diff_cover(monkeypatch, lume_rc=0)
    assert diff_cover_gate.main([]) == 0
    assert len(seen_cmds) == expected_calls


def _fake_wheel_runner(repo: Path, fail_mode: str = ""):
    def runner(cmd, **_kwargs):
        joined = " ".join(str(part) for part in cmd)
        if fail_mode == "timeout" and "wheel" in joined:
            raise subprocess.TimeoutExpired(cmd, 60)
        if fail_mode == "wheel_fail" and "wheel" in joined:
            return subprocess.CompletedProcess(cmd, 1, "", "wheel build failed")
        if fail_mode == "install_fail" and "install" in joined:
            return subprocess.CompletedProcess(cmd, 1, "", "install failed")
        if fail_mode == "version_fail" and "--version" in joined:
            return subprocess.CompletedProcess(cmd, 1, "", "version failed")
        if "wheel" in joined and "--wheel-dir" in cmd:
            wheel_dir = Path(cmd[cmd.index("--wheel-dir") + 1])
            wheel_dir.mkdir(parents=True, exist_ok=True)
            assert repo not in wheel_dir.parents and wheel_dir != repo
            (wheel_dir / "genfacade-0.0.1-py3-none-any.whl").write_bytes(b"whl")
        if "venv" in joined:
            venv_dir = Path(cmd[-1])
            bin_dir = venv_dir / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            (bin_dir / "python").write_text("", encoding="utf-8")
            (bin_dir / "lume").write_text("", encoding="utf-8")
            site = venv_dir / "lib" / "python3.12" / "site-packages" / "genfacade.dist-info"
            site.mkdir(parents=True, exist_ok=True)
            if fail_mode == "editable_url":
                payload = {"dir_info": {"editable": True}, "url": f"file://{repo}"}
                (site / "direct_url.json").write_text(json.dumps(payload), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, "lume 0.0.1\n", "")

    return runner


def test_wheel_smoke_succeeds_outside_repo(tmp_path, monkeypatch):
    """wheel_smoke собирает и проверяет пакет вне репозитория и проходит --selftest."""
    wheel_smoke = _require_module("tools.wheel_smoke")
    run_fn = _require_attr(wheel_smoke, "run_wheel_smoke")
    main_fn = _require_attr(wheel_smoke, "main")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text('[project]\nname = "genfacade"\n', encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", _fake_wheel_runner(repo))
    assert run_fn(repo) == 0
    assert main_fn(["--selftest"]) == 0


@pytest.mark.parametrize(
    "reason",
    ["missing_root", "wheel_fail", "install_fail", "version_fail", "editable_url", "timeout"],
)
def test_wheel_smoke_rejects_failures(tmp_path, monkeypatch, reason):
    """wheel_smoke возвращает код 1 при любой ошибке сборки, установки или editable-ссылки."""
    wheel_smoke = _require_module("tools.wheel_smoke")
    run_fn = _require_attr(wheel_smoke, "run_wheel_smoke")
    repo = tmp_path / "repo"
    if reason != "missing_root":
        repo.mkdir()
        (repo / "pyproject.toml").write_text('[project]\nname = "genfacade"\n', encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", _fake_wheel_runner(repo, reason))
    assert run_fn(repo) == 1


def test_pr_workflow_runs_wheel_smoke_and_block_check():
    """pr.yml запускает проверку чистого wheel и проверку стоп-крана post-merge-red."""
    text = (ROOT / ".github" / "workflows" / "pr.yml").read_text(encoding="utf-8")
    assert "python3 tools/wheel_smoke.py" in text
    assert "tools/post_merge.py" in text
    assert "check-block" in text


def test_post_merge_merges_two_junit_runs(tmp_path):
    """Агрегация двух JUnit отделяет стойкие падения от флапающих и ловит отсутствие обоих."""
    merge_fn = _require_attr(post_merge, "merge_junit_failures")
    first = tmp_path / "first.xml"
    retry = tmp_path / "retry.xml"
    _write_junit(first, {"t::persist": False, "t::flaky": False, "t::ok": True})
    _write_junit(retry, {"t::persist": False, "t::flaky": True})
    assert merge_fn(first, retry) == ({"t::persist"}, {"t::flaky"})
    assert merge_fn(first, tmp_path / "absent.xml") == ({"t::persist", "t::flaky"}, set())
    assert merge_fn(tmp_path / "none1.xml", tmp_path / "none2.xml") is None


def test_post_merge_verdict_both_junit_missing_returns_2(tmp_path):
    """Отсутствие обоих JUnit-отчётов в verdict возвращает код 2."""
    ns, _out = _verdict_ns(tmp_path, tmp_path / "m1.xml", tmp_path / "m2.xml", "prev.txt")
    assert post_merge.verdict(ns) == 2


def test_post_merge_reopens_without_baseline_and_blocks_automerge(tmp_path):
    """Красный main без базового списка переоткрывает задачи и включает стоп-кран."""
    first, retry = tmp_path / "first.xml", tmp_path / "retry.xml"
    _write_junit(first, {"t::bad": False})
    _write_junit(retry, {"t::bad": False})
    issues = {
        "1": {"state": "closed", "state_reason": "completed"},
        "2": {"state": "closed", "state_reason": "not_planned"},
    }
    fake = _BlockFakeApi(issues)
    tasks = {"o/r#1": {11}, "o/r#2": {12}}
    ns, out = _verdict_ns(tmp_path, first, retry, "no-prev.txt")
    with mock.patch.dict(os.environ, RUN_ENV), mock.patch.object(post_merge, "api", fake):
        with mock.patch.object(post_merge, "merged_tasks", lambda _b, _h: tasks):
            code = post_merge.verdict(ns)
    assert code == 1
    assert fake.patched("1") and not fake.patched("2")
    assert fake.label_active is True
    assert out.read_text(encoding="utf-8").splitlines() == ["t::bad"]


def test_post_merge_green_clears_block_and_check_block(tmp_path):
    """Зелёный прогон снимает стоп-кран; check_block отражает состояние метки."""
    check_fn = _require_attr(post_merge, "check_block")
    set_fn = _require_attr(post_merge, "set_automerge_block")
    first = tmp_path / "first.xml"
    _write_junit(first, {"t::ok": True})
    fake = _BlockFakeApi({})
    fake.label_active = True
    ns, _out = _verdict_ns(tmp_path, first, tmp_path / "no-retry.xml", "no-prev.txt")
    with mock.patch.dict(os.environ, RUN_ENV), mock.patch.object(post_merge, "api", fake):
        assert check_fn() == 1
        with mock.patch.object(post_merge, "merged_tasks", lambda _b, _h: {}):
            assert post_merge.verdict(ns) == 0
        assert fake.label_active is False
        assert check_fn() == 0
        set_fn(True)
        assert fake.label_active is True


def test_post_merge_api_error_keeps_baseline_unwritten(tmp_path):
    """Ошибка API на задаче возвращает код 3 и не перезаписывает список упавших."""
    first = tmp_path / "first.xml"
    _write_junit(first, {"t::bad": False})
    fake = _BlockFakeApi({"1": {"state": "closed", "state_reason": "completed"}}, frozenset({"1"}))
    ns, out = _verdict_ns(tmp_path, first, tmp_path / "no-retry.xml", "prev.txt")
    (tmp_path / "prev.txt").write_text("", encoding="utf-8")
    with mock.patch.dict(os.environ, RUN_ENV), mock.patch.object(post_merge, "api", fake):
        with mock.patch.object(post_merge, "merged_tasks", lambda _b, _h: {"o/r#1": {11}}):
            code = post_merge.verdict(ns)
    assert code == post_merge.API_FAILED
    assert not out.exists()


def test_post_merge_workflow_keeps_both_junit_reports():
    """post-merge.yml сохраняет отчёты первого и повторного прогона и передаёт --retry-junit."""
    text = (ROOT / ".github" / "workflows" / "post-merge.yml").read_text(encoding="utf-8")
    assert "--retry-junit" in text
    assert "first.xml" in text and "retry.xml" in text
