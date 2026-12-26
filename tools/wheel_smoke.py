#!/usr/bin/env python3
"""Дымовая проверка сборки и установки чистого wheel пакета вне репозитория (gf#870).

    python3 tools/wheel_smoke.py            реальная сборка wheel и проверка в чистом venv
    python3 tools/wheel_smoke.py --selftest проверка логики с подменой subprocess.run
"""

from __future__ import annotations

import fnmatch
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CMD_TIMEOUT_S = 180
BLOCKED_ENV = frozenset({"PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "VIRTUAL_ENV"})
EXCLUDED_DEPS = (
    "genfacade*",
    "lume*",
    "braille*",
    "facadebench*",
    "*.pth",
    "*editable*",
    "__editable__*",
)
LUME_IMPORTS = (
    "lume",
    "lume.contracts",
    "lume.ingest",
    "lume.geometry",
    "lume.rays",
    "lume.metrics_core",
    "lume.inference",
    "lume.intent",
    "lume.compiler",
    "lume.model",
    "lume.cad",
    "lume.data",
    "lume.pipeline",
    "lume.studio",
    "lume.cli",
    "lume.bench",
)


def _clean_env() -> dict[str, str]:
    return {key: val for key, val in os.environ.items() if key not in BLOCKED_ENV}


def _external_temp_parent(repo_root: Path) -> Path:
    resolved_root = repo_root.resolve()
    raw_tmp = os.environ.get("TMPDIR") or tempfile.gettempdir()
    candidate = Path(raw_tmp).resolve()
    if candidate != resolved_root and resolved_root not in candidate.parents:
        return candidate
    return Path("/tmp").resolve()  # noqa: S108 — системный временный каталог вне repo


def _copy_sources(repo_root: Path, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for name in ("pyproject.toml", "setup.py", "setup.cfg"):
        src_file = repo_root / name
        if src_file.is_file():
            shutil.copy2(src_file, dest / name)
    for pattern in ("README*", "LICENSE*"):
        for match in repo_root.glob(pattern):
            if match.is_file():
                shutil.copy2(match, dest / match.name)
    ignored = shutil.ignore_patterns("__pycache__")
    for pkg in ("genfacade", "lume", "braille"):
        src_dir = repo_root / pkg
        if src_dir.is_dir():
            shutil.copytree(src_dir, dest / pkg, ignore=ignored)
    return dest


def _run_step(cmd: list[str], cwd: Path) -> str | None:
    try:
        proc = subprocess.run(  # noqa: S603 — фиксированные локальные команды сборки
            cmd, cwd=cwd, env=_clean_env(),
            capture_output=True, text=True, check=False, timeout=CMD_TIMEOUT_S,
        )
    except (subprocess.TimeoutExpired, OSError) as exc:
        return f"ошибка запуска {' '.join(cmd)}: {exc}"
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        return f"команда завершилась с кодом {proc.returncode}: {' '.join(cmd)}: {detail}"
    return None


def _check_no_editable(venv_dir: Path, repo_root: Path) -> str | None:
    resolved_root = str(repo_root.resolve())
    for meta in sorted(venv_dir.rglob("direct_url.json")):
        try:
            payload = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            return f"битый direct_url.json ({meta}): {exc}"
        dir_info = payload.get("dir_info") if isinstance(payload, dict) else None
        url = str(payload.get("url", "")) if isinstance(payload, dict) else ""
        if isinstance(dir_info, dict) and dir_info.get("editable"):
            return f"обнаружена editable-установка: {meta}"
        if resolved_root in url:
            return f"wheel указывает на исходный репозиторий: {meta} ({url})"
    return None


def _import_probe_script(venv_dir: Path) -> str:
    imports = ", ".join(LUME_IMPORTS)
    venv_root = str(venv_dir.resolve())
    return (
        f"from pathlib import Path; import {imports}; "
        f"root = Path({venv_root!r}).resolve(); "
        f"mods = [{imports}]; "
        "assert all(Path(m.__file__).resolve().is_relative_to(root) for m in mods)"
    )


def _check_venv_smoke(venv_dir: Path, cwd: Path) -> str | None:
    venv_python = venv_dir / "bin" / "python"
    lume_bin = venv_dir / "bin" / "lume"
    if not venv_python.exists() or not lume_bin.exists():
        return f"в чистом venv отсутствуют python или lume: {venv_dir / 'bin'}"
    err = _run_step([str(lume_bin), "--version"], cwd)
    if err is not None:
        return err
    return _run_step([str(venv_python), "-I", "-c", _import_probe_script(venv_dir)], cwd)


def _is_excluded_dep(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in EXCLUDED_DEPS)


def _iter_third_party_entries() -> list[Path]:
    paths = sysconfig.get_paths()
    entries: dict[str, Path] = {}
    for raw_dir in dict.fromkeys((paths["purelib"], paths["platlib"])):
        for entry in sorted(Path(raw_dir).iterdir()):
            if not _is_excluded_dep(entry.name):
                entries.setdefault(entry.name, entry)
    return list(entries.values())


def _link_third_party(venv_dir: Path, tmp_dir: Path) -> None:
    site_dirs = sorted(venv_dir.glob("lib/python*/site-packages"))
    if not site_dirs:
        return
    third_party = tmp_dir / "third_party"
    third_party.mkdir(parents=True, exist_ok=True)
    for entry in _iter_third_party_entries():
        (third_party / entry.name).symlink_to(entry)
    (site_dirs[0] / "third_party.pth").write_text(
        f"{third_party.resolve()}\n", encoding="utf-8",
    )


def _build_and_install(repo_root: Path, tmp_dir: Path) -> tuple[Path | None, str | None]:
    src_copy = _copy_sources(repo_root, tmp_dir / "src")
    wheel_dir = tmp_dir / "wheels"
    venv_dir = tmp_dir / "env"
    wheel_cmd = [
        sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
        "--wheel-dir", str(wheel_dir), str(src_copy),
    ]
    if (err := _run_step(wheel_cmd, tmp_dir)) is not None:
        return None, err
    wheels = sorted(wheel_dir.glob("*.whl"))
    if not wheels:
        return None, f"wheel не создан в {wheel_dir}"
    if (err := _run_step([sys.executable, "-m", "venv", str(venv_dir)], tmp_dir)) is not None:
        return None, err
    install_cmd = [
        str(venv_dir / "bin" / "python"), "-m", "pip", "install",
        "--no-deps", "--no-index", "--force-reinstall", str(wheels[0]),
    ]
    if (err := _run_step(install_cmd, tmp_dir)) is not None:
        return None, err
    _link_third_party(venv_dir, tmp_dir)
    return venv_dir, None


def run_wheel_smoke(repo_root: Path = ROOT) -> int:
    """Собрать wheel и проверить установку и запуск `lume` вне исходного репозитория."""
    if not (repo_root / "pyproject.toml").is_file():
        print(f"wheel_smoke: не найден pyproject.toml в {repo_root}", file=sys.stderr)
        return 1
    parent = _external_temp_parent(repo_root)
    with tempfile.TemporaryDirectory(prefix="lume-wheel-smoke-", dir=parent) as raw_tmp:
        tmp_dir = Path(raw_tmp)
        venv_dir, err = _build_and_install(repo_root, tmp_dir)
        if err is None and venv_dir is not None:
            err = _check_no_editable(venv_dir, repo_root) or _check_venv_smoke(venv_dir, tmp_dir)
        if err is not None:
            print(f"wheel_smoke: {err}", file=sys.stderr)
            return 1
    print("wheel_smoke: чистый wheel собран, установлен и импортирован вне репозитория")
    return 0


def _write_stub_wheel(cmd: list[str]) -> None:
    out_dir = Path(cmd[cmd.index("--wheel-dir") + 1])
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "pkg-0.0.1-py3-none-any.whl").write_bytes(b"zip")


def _fake_selftest_run(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
    if "--wheel-dir" in cmd:
        _write_stub_wheel(cmd)
    if cmd[1:3] == ["-m", "venv"]:
        venv_root = Path(cmd[-1])
        scripts = venv_root / "bin"
        scripts.mkdir(parents=True, exist_ok=True)
        (venv_root / "lib" / "python3.12" / "site-packages").mkdir(parents=True, exist_ok=True)
        for name in ("python", "lume"):
            (scripts / name).touch()
    return subprocess.CompletedProcess(cmd, 0, "lume 0.1.0\n", "")


def _selftest_guards(tmp_root: Path, repo: Path) -> bool:
    bad_venv = tmp_root / "bad_venv"
    bad_json = bad_venv / "pkg.dist-info" / "direct_url.json"
    bad_json.parent.mkdir(parents=True)
    bad_json.write_text("{broken", encoding="utf-8")
    broken_err = _check_no_editable(bad_venv, repo)
    bad_json.write_text(json.dumps({"url": f"file://{repo.resolve()}"}), encoding="utf-8")
    repo_url_err = _check_no_editable(bad_venv, repo)
    missing_bin_err = _check_venv_smoke(bad_venv, tmp_root)
    _link_third_party(bad_venv, tmp_root)

    def no_whl(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 0, "", "")

    def fail_venv(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        if "--wheel-dir" in cmd:
            _write_stub_wheel(cmd)
        rc = 1 if cmd[1:3] == ["-m", "venv"] else 0
        return subprocess.CompletedProcess(cmd, rc, "", "venv err")

    with mock.patch.object(subprocess, "run", no_whl):
        empty_whl_err = _build_and_install(repo, tmp_root / "empty_whl")[1]
    with mock.patch.object(subprocess, "run", fail_venv):
        venv_fail_err = _build_and_install(repo, tmp_root / "fail_venv")[1]
    return all(err is not None for err in (
        broken_err, repo_url_err, missing_bin_err, empty_whl_err, venv_fail_err,
    ))


def selftest() -> int:
    """Проверить сценарий успеха и защитные ветки без реальной сборки колеса."""
    with tempfile.TemporaryDirectory(prefix="lume-wheel-selftest-") as raw_tmp:
        tmp_root = Path(raw_tmp)
        repo = tmp_root / "repo"
        (repo / "lume").mkdir(parents=True)
        (repo / "pyproject.toml").write_text('[project]\nname = "genfacade"\n', encoding="utf-8")
        (repo / "README.md").write_text("demo\n", encoding="utf-8")
        (repo / "lume" / "__init__.py").write_text("", encoding="utf-8")
        ok = _selftest_guards(tmp_root, repo)
        with mock.patch.object(subprocess, "run", _fake_selftest_run):
            rc = run_wheel_smoke(repo)
    return 0 if ok and rc == 0 else 1


def main(argv: Sequence[str] | None = None) -> int:
    """Точка входа CLI `wheel_smoke`."""
    args = list(sys.argv[1:] if argv is None else argv)
    return selftest() if "--selftest" in args else run_wheel_smoke(ROOT)


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
