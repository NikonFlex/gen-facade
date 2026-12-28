"""Проверки каркаса 15 пакетов lume, import-linter, wheel_smoke и post-merge (gf#870)."""

from __future__ import annotations

import argparse
import importlib
import importlib.util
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
RUN_ENV = {
    "GITHUB_REPOSITORY": "o/r",
    "RUN_URL": "https://example.test/run/1",
    "GITHUB_REF": "refs/heads/main",
    "GITHUB_REF_NAME": "main",
}


def _load_pyproject() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def _expand_layer(raw: str, containers: list[str]) -> set[str]:
    sep = "|" if "|" in raw else ":"
    parts = [item.strip().strip("()") for item in raw.split(sep)]
    return {
        item if item.startswith(f"{c}.") else f"{c}.{item}"
        for c in containers
        for item in parts
        if item
    }


def _contract_set(contract: dict, field: str) -> set[str]:
    return {str(item) for item in contract.get(field, [])}


def _write_cov_xml(path: Path, sources: list[Path], classes: list[tuple[str, str]]) -> None:
    src_xml = "".join(f"<source>{src}</source>" for src in sources)
    cls_xml = "".join(
        f'<class filename="{rel}"><lines>{body}</lines></class>' for rel, body in classes
    )
    xml = f"<coverage><sources>{src_xml}</sources><packages>{cls_xml}</packages></coverage>"
    path.write_text(xml, encoding="utf-8")


def _configure_diff_cover(tmp_path: Path, monkeypatch, changed: list[str], covered: list[str]):
    report = tmp_path / "coverage-pr.xml"
    stamp = tmp_path / "coverage-pr.stamp"
    stamp.write_text("", encoding="utf-8")
    _write_cov_xml(report, [tmp_path], [(rel, "") for rel in covered])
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


def _git_exec(cwd: Path, *args: str) -> str:
    proc = subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=cwd, capture_output=True, text=True, check=True,
    )
    return proc.stdout.strip()


def _init_cov_repo(repo: Path) -> str:
    repo.mkdir()
    _git_exec(repo, "init")
    _git_exec(repo, "config", "user.name", "t")
    _git_exec(repo, "config", "user.email", "t@example.test")
    (repo / "pyproject.toml").write_text("[tool.diff_cover]\nfail_under = 80\n", encoding="utf-8")
    (repo / "genfacade").mkdir()
    (repo / "lume" / "contracts").mkdir(parents=True)
    (repo / "genfacade" / "sample.py").write_text("v0 = 0\n", encoding="utf-8")
    (repo / "lume" / "contracts" / "__init__.py").write_text("a0 = 0\n", encoding="utf-8")
    _git_exec(repo, "add", ".")
    _git_exec(repo, "commit", "-m", "base")
    return _git_exec(repo, "rev-parse", "HEAD")


def _write_junit(path: Path, cases: dict[str, str]) -> None:
    tags = {"pass": "", "fail": '<failure message="boom"/>', "err": '<error message="err"/>'}
    items = []
    for full_name, kind in cases.items():
        cls_name, test_name = full_name.split("::", 1)
        items.append(f'<testcase classname="{cls_name}" name="{test_name}">{tags[kind]}</testcase>')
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


def _run_verdict_with(env: dict[str, str], fake: _BlockFakeApi, tasks: dict, ns) -> int:
    with mock.patch.dict(os.environ, env), mock.patch.object(post_merge, "api", fake):
        with mock.patch.object(post_merge, "merged_tasks", lambda _b, _h: tasks):
            return post_merge.verdict(ns)


def _prepare_keep_case(tmp_path: Path, prev_name: str):
    first = tmp_path / "first.xml"
    _write_junit(first, {"t::bad": "fail"})
    ns, out = _verdict_ns(tmp_path, first, tmp_path / "no-retry.xml", prev_name)
    out.write_text("KEEP\n", encoding="utf-8")
    return ns, out


def _prepare_green_blocked(tmp_path: Path):
    first = tmp_path / "first.xml"
    _write_junit(first, {"t::ok": "pass"})
    fake = _BlockFakeApi({})
    fake.label_active = True
    ns, out = _verdict_ns(tmp_path, first, tmp_path / "no-retry.xml", "no-prev.txt")
    return fake, ns, out


class _BlockFakeApi:
    """Подмена GitHub API для задач, вершины main и метки post-merge-red."""

    def __init__(self, issues: dict[str, dict], broken: frozenset[str] = frozenset()) -> None:
        self.issues = issues
        self.broken = broken
        self.calls: list[tuple[str, str, dict | None]] = []
        self.bodies: dict[str, str] = {}
        self.label_active = False
        self.post_status = 200
        self.delete_fail = False
        self.main_sha = "b"
        self.commits_payload: dict | None = None

    def __call__(self, method: str, path: str, body: dict | None = None):
        self.calls.append((method, path, body))
        if method == "GET" and "/commits/" in path:
            if self.commits_payload is not None:
                return self.commits_payload
            return {"sha": self.main_sha}
        if BLOCK_LABEL in path or (body and BLOCK_LABEL in json.dumps(body)):
            return self._handle_label(method, path)
        return self._handle_issue(method, path, body)

    def _handle_label(self, method: str, path: str):
        if method == "GET" and not self.label_active:
            raise urllib.error.HTTPError(
                path, 404, "not found", None, None,  # type: ignore[arg-type]
            )
        if method == "GET":
            return {"name": BLOCK_LABEL}
        if method == "POST" and self.post_status == 422:
            raise urllib.error.HTTPError(
                path, 422, "unprocessable", None, None,  # type: ignore[arg-type]
            )
        if method == "DELETE" and self.delete_fail:
            raise urllib.error.HTTPError(
                path, 500, "server error", None, None,  # type: ignore[arg-type]
            )
        if method in {"POST", "PUT", "PATCH"}:
            self.label_active = True
            return {"name": BLOCK_LABEL}
        self.label_active = False
        return None

    def _handle_issue(self, method: str, path: str, body: dict | None = None):
        num = path.split("/")[5]
        if num in self.broken:
            raise urllib.error.URLError("network down")
        if method == "POST" and path.endswith("/comments") and body is not None:
            self.bodies[num] = body["body"]
        return self.issues[num] if method == "GET" else None

    def patched(self, num: str) -> bool:
        target = f"/repos/o/r/issues/{num}"
        return any(m == "PATCH" and p == target for m, p, _b in self.calls)


def test_lume_all_15_packages_importable():
    """Пакет lume и все 15 компонентов 5-ярусного DAG импортируются."""
    importlib.import_module("lume")
    for mod_name in ALL_LUME:
        importlib.import_module(mod_name)


def _run_root_py(args: list[str], env: dict[str, str] | None = None):
    return subprocess.run(  # noqa: S603
        [sys.executable, *args],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=120,
    )


def test_lume_direct_import_not_shadowed(tmp_path):
    """Обычный import lume и lume.contracts в pytest не затенён каталогом tests/lume."""
    lume_mod = importlib.import_module("lume")
    importlib.import_module("lume.contracts")
    expected = (ROOT / "lume" / "__init__.py").resolve()
    assert Path(lume_mod.__file__ or "").resolve() == expected
    probe = tmp_path / "test_probe.py"
    probe.write_text(
        "from pathlib import Path\n"
        "import lume\n"
        "import lume.contracts\n"
        "def test_probe_origin():\n"
        f"    assert Path(lume.__file__).resolve() == Path({str(expected)!r})\n",
        encoding="utf-8",
    )
    # Collect the complete tree to reproduce path shadowing, but execute only the
    # origin probe. The outer pytest run already executes the LUME suite.
    proc = _run_root_py(["-m", "pytest", "-q", "tests/lume", str(probe), "-k", "test_probe_origin"])
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_lume_conftest_fixtures_match_dag():
    """Фикстуры tests/lume/conftest.py согласованы с ALL_LUME и wheel_smoke."""
    wheel_smoke = importlib.import_module("tools.wheel_smoke")
    spec = importlib.util.spec_from_file_location("lume_conftest", ROOT / "tests/lume/conftest.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.lume_repo_root.__wrapped__() == ROOT
    tiers = mod.lume_tier_modules.__wrapped__()
    flattened = {name for group in tiers.values() for name in group}
    assert flattened == set(ALL_LUME) == set(wheel_smoke.LUME_IMPORTS) - {"lume"}


def test_lume_cli_version_and_help(capsys):
    """CLI lume.cli:main поддерживает --version и --help с кодом 0."""
    cli_mod = importlib.import_module("lume.cli")
    assert cli_mod.main(["--version"]) == 0
    assert "lume" in capsys.readouterr().out.lower()
    assert cli_mod.main(["--help"]) == 0
    assert "lume" in capsys.readouterr().out.lower()


def test_lume_python_m_version():
    """Запуск python -m lume --version завершается с кодом 0."""
    proc = subprocess.run(  # noqa: S603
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
    assert cfg.get("project", {}).get("scripts", {}).get("lume") == "lume.cli:main"
    includes = cfg.get("tool", {}).get("setuptools", {}).get("packages", {}).get("find", {})
    assert "lume*" in includes.get("include", [])
    cov = cfg.get("tool", {}).get("coverage", {}).get("run", {})
    cov_src = cov.get("source", [])
    cov_inc = cov.get("include", [])
    assert "lume" in cov_src or ("." in cov_src and any("lume" in p for p in cov_inc))
    assert "lume" in cfg.get("tool", {}).get("deptry", {}).get("known_first_party", [])
    roots = cfg.get("tool", {}).get("importlinter", {}).get("root_packages", [])
    assert {"genfacade", "lume"}.issubset(set(roots))


def test_importlinter_forbids_genfacade_tests_tools_from_lume():
    """Контракт запрещает импортировать genfacade, tests и tools из lume."""
    contracts = _load_pyproject().get("tool", {}).get("importlinter", {}).get("contracts", [])
    target = {"genfacade", "tests", "tools"}
    matched = [
        c for c in contracts
        if c.get("type") == "forbidden"
        and "lume" in _contract_set(c, "source_modules")
        and target.issubset(_contract_set(c, "forbidden_modules"))
    ]
    assert matched, "нет forbidden-контракта: lume -> genfacade/tests/tools"


def test_importlinter_five_tier_layers_and_independence():
    """Заданы 5-ярусный layers и independence внутри ярусов 2, 3 и 5."""
    contracts = _load_pyproject().get("tool", {}).get("importlinter", {}).get("contracts", [])
    layers_hits = [
        item for item in contracts
        if item.get("type") == "layers"
        and [_expand_layer(r, item.get("containers", [])) for r in item.get("layers", [])]
        == EXPECTED_LAYERS
    ]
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
        c for c in contracts
        if c.get("type") == "forbidden"
        and "lume.bench" in _contract_set(c, "source_modules")
        and BENCH_FORBIDDEN.issubset(_contract_set(c, "forbidden_modules"))
    ]
    assert matched, "нет forbidden-контракта изоляции lume.bench"


def test_import_contracts_selftest_without_pythonpath():
    """Прямой старт tools/import_contracts.py без PYTHONPATH сам настраивает sys.path."""
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    script = (
        "import importlib.util, sys\n"
        "from pathlib import Path\n"
        "root = Path.cwd().resolve()\n"
        "sys.path[:] = [p for p in sys.path if Path(p or '.').resolve() != root]\n"
        "spec = importlib.util.spec_from_file_location('ic', root / 'tools/import_contracts.py')\n"
        "mod = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(mod)\n"
        "mod._run_lint = lambda _r, *e: (1, 'BROKEN') if '--contract' in e else (0, 'KEPT')\n"
        "mod._copy_lint_tree = lambda _s, _d: None\n"
        "mod._check_plants = lambda _r: []\n"
        "mod._check_cycle = lambda _r: []\n"
        "raise SystemExit(mod.selftest())\n"
    )
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-c", script],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=15,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_check_sh_wires_lume_cov_vulture_jscpd():
    """tools/check.sh включает lume в pytest --cov, deptry, vulture и jscpd."""
    lines = (ROOT / "tools" / "check.sh").read_text(encoding="utf-8").splitlines()
    for tool_token in ("--cov=lume", "deptry", "vulture", "jscpd"):
        assert any(tool_token in line and "lume" in line for line in lines), tool_token


def test_diff_cover_gate_catches_missed_lume_file(tmp_path, monkeypatch, capsys):
    """Изменённый файл lume/, отсутствующий в XML покрытия, даёт код 1."""
    target = "lume/contracts/__init__.py"
    _configure_diff_cover(tmp_path, monkeypatch, [target], [])
    assert diff_cover_gate.check_covered([target]) == [target]
    assert diff_cover_gate.main([]) == 1
    assert target in capsys.readouterr().err


def test_diff_cover_gate_enforces_100_percent_for_lume(tmp_path, monkeypatch):
    """Даже при зелёном пороге 80% провал покрытия lume/**/* (100%) даёт код 1."""
    target = "lume/contracts/__init__.py"
    _configure_diff_cover(tmp_path, monkeypatch, [target], [target])
    seen_cmds = _capture_diff_cover(monkeypatch, lume_rc=1)
    assert diff_cover_gate.main([]) == 1
    lume_cmds = [cmd for cmd in seen_cmds if "--fail-under=100" in cmd]
    assert lume_cmds, "нет второго вызова diff-cover с --fail-under=100 для lume/"
    assert "--include" in lume_cmds[0]
    assert "lume/*" in lume_cmds[0] and "lume/**/*" in lume_cmds[0]


def test_diff_cover_gate_real_nested_lume_uncovered_fails(tmp_path, monkeypatch):
    """Реальный diff-cover отвергает непокрытую строку во вложенном подпакете lume/."""
    repo = tmp_path / "repo"
    base_sha = _init_cov_repo(repo)
    gen_lines = "\n".join(f"v{i} = {i}" for i in range(1, 11))
    (repo / "genfacade" / "sample.py").write_text(f"v0 = 0\n{gen_lines}\n", encoding="utf-8")
    (repo / "lume" / "contracts" / "__init__.py").write_text("a0 = 0\na1 = 1\n", encoding="utf-8")
    _git_exec(repo, "add", ".")
    _git_exec(repo, "commit", "-m", "change")
    gen_hits = "".join(f'<line number="{i}" hits="1"/>' for i in range(1, 12))
    lume_hits = '<line number="1" hits="1"/><line number="2" hits="0"/>'
    report, stamp = repo / "coverage-pr.xml", repo / "coverage-pr.stamp"
    stamp.write_text("", encoding="utf-8")
    classes = [("genfacade/sample.py", gen_hits), ("lume/contracts/__init__.py", lume_hits)]
    _write_cov_xml(report, [repo], classes)
    os.utime(stamp, (report.stat().st_mtime - 5.0, report.stat().st_mtime - 5.0))
    monkeypatch.setattr(diff_cover_gate, "ROOT", repo)
    monkeypatch.setattr(diff_cover_gate, "REPORT", report)
    monkeypatch.setattr(diff_cover_gate, "STAMP", stamp)
    monkeypatch.setenv("GENFACADE_DIFF_BASE", base_sha)
    assert diff_cover_gate.main([]) == 1


def test_diff_cover_gate_rejects_ambiguous_multi_source_xml(tmp_path, monkeypatch):
    """Неоднозначный XML с двумя <source> и общим filename='cli.py' отвергается."""
    changed = ["lume/cli.py", "genfacade/cli.py"]
    _configure_diff_cover(tmp_path, monkeypatch, changed, [])
    sources = [tmp_path / "genfacade", tmp_path / "lume"]
    _write_cov_xml(diff_cover_gate.REPORT, sources, [("cli.py", '<line number="1" hits="1"/>')])
    _capture_diff_cover(monkeypatch, lume_rc=0)
    assert diff_cover_gate.check_covered(changed)
    assert diff_cover_gate.main([]) == 1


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


def _stub_venv(venv_dir: Path, repo: Path, editable: bool) -> None:
    (venv_dir / "bin").mkdir(parents=True, exist_ok=True)
    (venv_dir / "bin" / "python").touch()
    (venv_dir / "bin" / "lume").touch()
    site = venv_dir / "lib" / "python3.12" / "site-packages" / "genfacade.dist-info"
    site.mkdir(parents=True, exist_ok=True)
    if editable:
        payload = {"dir_info": {"editable": True}, "url": f"file://{repo}"}
        (site / "direct_url.json").write_text(json.dumps(payload), encoding="utf-8")


def _fake_wheel_runner(repo: Path, fail_mode: str = "", log: list | None = None):
    def runner(cmd, **kwargs):
        if log is not None:
            log.append((list(cmd), kwargs.get("env")))
        joined = " ".join(str(part) for part in cmd)
        if fail_mode == "timeout" and "wheel" in joined:
            raise subprocess.TimeoutExpired(cmd, 60)
        errors = {"wheel_fail": "wheel", "install_fail": "install", "version_fail": "--version"}
        if fail_mode in errors and errors[fail_mode] in joined:
            return subprocess.CompletedProcess(cmd, 1, "", fail_mode)
        if "wheel" in joined and "--wheel-dir" in cmd:
            wheel_dir = Path(cmd[cmd.index("--wheel-dir") + 1])
            wheel_dir.mkdir(parents=True, exist_ok=True)
            assert repo not in wheel_dir.parents and wheel_dir != repo
            (wheel_dir / "genfacade-0.0.1-py3-none-any.whl").write_bytes(b"whl")
        if "venv" in joined:
            _stub_venv(Path(cmd[-1]), repo, fail_mode == "editable_url")
        return subprocess.CompletedProcess(cmd, 0, "lume 0.0.1\n", "")

    return runner


def _init_wheel_repo(tmp_path: Path):
    wheel_smoke = importlib.import_module("tools.wheel_smoke")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "pyproject.toml").write_text('[project]\nname = "genfacade"\n', encoding="utf-8")
    return wheel_smoke, repo


def test_wheel_smoke_succeeds_outside_repo(tmp_path, monkeypatch):
    """wheel_smoke собирает и проверяет пакет вне репозитория и проходит --selftest."""
    wheel_smoke, repo = _init_wheel_repo(tmp_path)
    monkeypatch.setattr(subprocess, "run", _fake_wheel_runner(repo))
    assert wheel_smoke.run_wheel_smoke(repo) == 0
    assert wheel_smoke.main(["--selftest"]) == 0


def test_wheel_smoke_isolates_tmp_env_and_repo(tmp_path, monkeypatch):
    """wheel_smoke игнорирует TMPDIR/PYTHONPATH внутри repo, использует -I и не мусорит."""
    wheel_smoke, repo = _init_wheel_repo(tmp_path)
    monkeypatch.setenv("TMPDIR", str(repo))
    monkeypatch.setenv("PYTHONPATH", str(repo))
    calls: list[tuple[list[str], dict[str, str] | None]] = []
    monkeypatch.setattr(subprocess, "run", _fake_wheel_runner(repo, log=calls))
    assert wheel_smoke.run_wheel_smoke(repo) == 0
    for _cmd, env in calls:
        assert env is not None and str(repo) not in env.get("PYTHONPATH", "")
    probes = [cmd for cmd, _env in calls if "-c" in cmd]
    assert probes and "-I" in probes[0]
    assert "__file__" in " ".join(probes[0])
    assert not (repo / "build").exists() and not list(repo.glob("*.egg-info"))


@pytest.mark.parametrize(
    "reason",
    ["missing_root", "wheel_fail", "install_fail", "version_fail", "editable_url", "timeout"],
)
def test_wheel_smoke_rejects_failures(tmp_path, monkeypatch, reason):
    """wheel_smoke возвращает код 1 при любой ошибке сборки, установки или editable-ссылки."""
    wheel_smoke = importlib.import_module("tools.wheel_smoke")
    repo = tmp_path / "repo"
    if reason != "missing_root":
        repo.mkdir()
        (repo / "pyproject.toml").write_text('[project]\nname = "genfacade"\n', encoding="utf-8")
    monkeypatch.setattr(subprocess, "run", _fake_wheel_runner(repo, reason))
    assert wheel_smoke.run_wheel_smoke(repo) == 1


def test_pr_workflow_runs_wheel_smoke_and_block_check():
    """pr.yml запускает проверку чистого wheel и проверку стоп-крана post-merge-red."""
    text = (ROOT / ".github" / "workflows" / "pr.yml").read_text(encoding="utf-8")
    assert "python3 tools/wheel_smoke.py" in text
    assert "tools/post_merge.py" in text
    assert "check-block" in text


def test_post_merge_merges_two_junit_runs(tmp_path):
    """Агрегация двух JUnit отделяет стойкие падения от флапающих и ловит отсутствие обоих."""
    first, retry = tmp_path / "first.xml", tmp_path / "retry.xml"
    _write_junit(first, {"t::persist": "fail", "t::flaky": "fail", "t::ok": "pass"})
    _write_junit(retry, {"t::persist": "fail", "t::flaky": "pass"})
    assert post_merge.merge_junit_failures(first, retry) == ({"t::persist"}, {"t::flaky"})
    assert post_merge.merge_junit_failures(first, tmp_path / "absent.xml") == (
        {"t::persist", "t::flaky"}, set(),
    )
    assert post_merge.merge_junit_failures(tmp_path / "n1.xml", tmp_path / "n2.xml") is None


def test_post_merge_retry_new_error_and_empty_retry_stay_red(tmp_path):
    """Новые ошибки на повторе и пустой повтор не переводят прогон в зелёный."""
    first, retry_err, retry_empty = (
        tmp_path / "f.xml", tmp_path / "r_err.xml", tmp_path / "r_empty.xml",
    )
    _write_junit(first, {"t::A": "fail"})
    _write_junit(retry_err, {"collect::B": "err"})
    retry_empty.write_text("<testsuite/>", encoding="utf-8")
    assert post_merge.merge_junit_failures(first, retry_err) == ({"t::A", "collect::B"}, set())
    assert post_merge.merge_junit_failures(first, retry_empty) == ({"t::A"}, set())
    fake = _BlockFakeApi({})
    fake.label_active = True
    ns, out = _verdict_ns(tmp_path, first, retry_empty, "no-prev.txt")
    assert _run_verdict_with(RUN_ENV, fake, {}, ns) == 1
    assert fake.label_active is True
    assert out.read_text(encoding="utf-8").splitlines() == ["t::A"]


def test_post_merge_verdict_both_junit_missing_returns_2(tmp_path):
    """Отсутствие обоих JUnit-отчётов в verdict возвращает код 2."""
    ns, _out = _verdict_ns(tmp_path, tmp_path / "m1.xml", tmp_path / "m2.xml", "prev.txt")
    assert post_merge.verdict(ns) == 2


def test_post_merge_reopens_without_baseline_and_blocks_automerge(tmp_path):
    """Красный main без базового списка переоткрывает задачи и включает стоп-кран."""
    first, retry = tmp_path / "first.xml", tmp_path / "retry.xml"
    _write_junit(first, {"t::bad": "fail"})
    _write_junit(retry, {"t::bad": "fail"})
    issues = {
        "1": {"state": "closed", "state_reason": "completed"},
        "2": {"state": "closed", "state_reason": "not_planned"},
    }
    fake = _BlockFakeApi(issues)
    tasks = {"o/r#1": {11}, "o/r#2": {12}}
    ns, out = _verdict_ns(tmp_path, first, retry, "no-prev.txt")
    assert _run_verdict_with(RUN_ENV, fake, tasks, ns) == 1
    assert fake.patched("1") and not fake.patched("2")
    assert fake.label_active is True
    assert out.read_text(encoding="utf-8").splitlines() == ["t::bad"]


def test_post_merge_green_clears_block_and_check_block(tmp_path):
    """Зелёный прогон на main снимает стоп-кран; check_block отражает состояние метки."""
    fake, ns, _out = _prepare_green_blocked(tmp_path)
    with mock.patch.dict(os.environ, RUN_ENV), mock.patch.object(post_merge, "api", fake):
        assert post_merge.check_block() == 1
        assert _run_verdict_with(RUN_ENV, fake, {}, ns) == 0
        assert fake.label_active is False
        assert post_merge.check_block() == 0
        post_merge.set_automerge_block(True)
        assert fake.label_active is True


def test_post_merge_api_error_blocks_and_keeps_existing_baseline(tmp_path):
    """Сбой API ставит стоп-кран до обхода задач, даёт код 3 и сохраняет прежний файл."""
    fake = _BlockFakeApi({"1": {"state": "closed", "state_reason": "completed"}}, frozenset({"1"}))
    ns, out = _prepare_keep_case(tmp_path, "prev.txt")
    (tmp_path / "prev.txt").write_text("", encoding="utf-8")
    assert _run_verdict_with(RUN_ENV, fake, {"o/r#1": {11}}, ns) == post_merge.API_FAILED
    assert fake.label_active is True
    assert out.read_text(encoding="utf-8") == "KEEP\n"


def test_post_merge_label_422_verifies_existence(tmp_path):
    """HTTP 422 при POST метки проверяет GET: без метки verdict даёт код 3."""
    fake = _BlockFakeApi({})
    fake.post_status = 422
    ns, out = _prepare_keep_case(tmp_path, "no-prev.txt")
    assert _run_verdict_with(RUN_ENV, fake, {}, ns) == post_merge.API_FAILED
    assert out.read_text(encoding="utf-8") == "KEEP\n"
    fake.label_active = True
    with mock.patch.dict(os.environ, RUN_ENV), mock.patch.object(post_merge, "api", fake):
        post_merge.set_automerge_block(True)


def _assert_block_kept(env: dict[str, str], fake: _BlockFakeApi, ns) -> None:
    assert _run_verdict_with(env, fake, {}, ns) == 0
    assert fake.label_active is True
    assert not any(m == "DELETE" for m, _p, _b in fake.calls)


def test_post_merge_non_main_does_not_clear_block(tmp_path):
    """Зелёный запуск не на ветке main не снимает глобальную метку post-merge-red."""
    fake, ns, _out = _prepare_green_blocked(tmp_path)
    env = {
        **RUN_ENV,
        "GITHUB_REF": "refs/heads/feature-branch",
        "GITHUB_REF_NAME": "feature-branch",
    }
    _assert_block_kept(env, fake, ns)


def _assert_red_ignored(env: dict[str, str], fake: _BlockFakeApi, ns) -> None:
    assert _run_verdict_with(env, fake, {"o/r#1": {11}}, ns) == 1
    assert fake.label_active is False
    assert not fake.patched("1")
    assert not any(m == "POST" and "/labels" in p for m, p, _b in fake.calls)


def test_post_merge_non_main_red_does_not_block_or_reopen(tmp_path):
    """Красный запуск не на ветке main не ставит метку post-merge-red и не открывает задачи."""
    fake = _BlockFakeApi({"1": {"state": "closed", "state_reason": "completed"}})
    ns, _out = _prepare_keep_case(tmp_path, "no-prev.txt")
    env = {**RUN_ENV, "GITHUB_REF": "refs/heads/dev", "GITHUB_REF_NAME": "dev"}
    _assert_red_ignored(env, fake, ns)


def test_post_merge_stale_main_sha_does_not_clear_block(tmp_path):
    """Повтор старого зелёного запуска на main не снимает метку после нового коммита."""
    fake, ns, _out = _prepare_green_blocked(tmp_path)
    fake.main_sha = "newer_sha"
    ns.head = "old_sha"
    _assert_block_kept(RUN_ENV, fake, ns)


def test_post_merge_delete_500_returns_api_failed_and_keeps_baseline(tmp_path):
    """HTTP 500 при DELETE метки возвращает код 3 и не перезаписывает базовый список."""
    fake, ns, out = _prepare_green_blocked(tmp_path)
    fake.delete_fail = True
    out.write_text("KEEP\n", encoding="utf-8")
    assert _run_verdict_with(RUN_ENV, fake, {}, ns) == post_merge.API_FAILED
    assert out.read_text(encoding="utf-8") == "KEEP\n"


def test_post_merge_selftest_passes_in_pr_env():
    """Встроенный post_merge.selftest() проходит и в окружении открытого PR."""
    env = {
        "GITHUB_ACTIONS": "true",
        "GITHUB_REF": "refs/pull/870/merge",
        "GITHUB_REF_NAME": "870/merge",
    }
    with mock.patch.dict(os.environ, env):
        assert post_merge.selftest() == 0


def test_post_merge_green_main_comments_closed_tasks_and_handles_api_error(tmp_path):
    """Зелёный main комментирует закрытые задачи без PATCH и бережёт базу при сбое API."""
    fake, ns, out = _prepare_green_blocked(tmp_path)
    fake.issues = {"1": {"state": "closed", "state_reason": "completed"}}
    assert _run_verdict_with(RUN_ENV, fake, {"o/r#1": {11}}, ns) == 0
    assert not fake.patched("1")
    assert "#11" in fake.bodies["1"] and "зелёный" in fake.bodies["1"]
    assert fake.label_active is False and out.read_text(encoding="utf-8") == ""
    fake.broken = frozenset({"1"})
    out.write_text("KEEP\n", encoding="utf-8")
    assert _run_verdict_with(RUN_ENV, fake, {"o/r#1": {11}}, ns) == post_merge.API_FAILED
    assert out.read_text(encoding="utf-8") == "KEEP\n"


def test_post_merge_stale_red_main_does_not_block_or_overwrite(tmp_path):
    """Повтор старого красного запуска на main не блокирует ветку и не пишет базу."""
    fake = _BlockFakeApi({"1": {"state": "closed", "state_reason": "completed"}})
    fake.main_sha = "newer_sha"
    ns, out = _prepare_keep_case(tmp_path, "no-prev.txt")
    ns.head = "old_sha"
    _assert_red_ignored(RUN_ENV, fake, ns)
    assert out.read_text(encoding="utf-8") == "KEEP\n"


def test_post_merge_invalid_commits_main_payload_returns_api_failed(tmp_path):
    """Пустой ответ {} от GET /commits/main даёт код 3 и не трогает метку или базу."""
    fake, ns, out = _prepare_green_blocked(tmp_path)
    fake.commits_payload = {}
    out.write_text("KEEP\n", encoding="utf-8")
    assert _run_verdict_with(RUN_ENV, fake, {}, ns) == post_merge.API_FAILED
    assert fake.label_active is True and out.read_text(encoding="utf-8") == "KEEP\n"
    red_fake = _BlockFakeApi({})
    red_fake.commits_payload = {}
    red_dir = tmp_path / "red"
    red_dir.mkdir()
    red_ns, red_out = _prepare_keep_case(red_dir, "no-prev.txt")
    assert _run_verdict_with(RUN_ENV, red_fake, {}, red_ns) == post_merge.API_FAILED
    assert red_fake.label_active is False and red_out.read_text(encoding="utf-8") == "KEEP\n"


def test_post_merge_workflow_keeps_both_junit_reports():
    """post-merge.yml сохраняет отчёты первого и повторного прогона и передаёт --retry-junit."""
    text = (ROOT / ".github" / "workflows" / "post-merge.yml").read_text(encoding="utf-8")
    assert "--retry-junit" in text
    assert "first.xml" in text and "retry.xml" in text
