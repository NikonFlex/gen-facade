#!/usr/bin/env python3
"""Дымовая проверка сборки и установки чистого wheel пакета вне репозитория (gf#870).

    python3 tools/wheel_smoke.py            реальная сборка wheel и проверка в чистом venv
    python3 tools/wheel_smoke.py --selftest проверка логики с подменой subprocess.run
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CMD_TIMEOUT_S = 180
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


def _run_step(cmd: list[str], cwd: Path) -> str | None:
    try:
        proc = subprocess.run(  # noqa: S603 — фиксированные локальные команды сборки
            cmd, cwd=cwd, capture_output=True, text=True, check=False, timeout=CMD_TIMEOUT_S,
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


def _check_venv_smoke(venv_dir: Path, cwd: Path) -> str | None:
    venv_python = venv_dir / "bin" / "python"
    lume_bin = venv_dir / "bin" / "lume"
    if not venv_python.exists() or not lume_bin.exists():
        return f"в чистом venv отсутствуют python или lume: {venv_dir / 'bin'}"
    err = _run_step([str(lume_bin), "--version"], cwd)
    if err is not None:
        return err
    imports = ", ".join(LUME_IMPORTS)
    return _run_step([str(venv_python), "-c", f"import {imports}"], cwd)


def _build_and_install(repo_root: Path, tmp_dir: Path) -> tuple[Path | None, str | None]:
    wheel_dir = tmp_dir / "wheels"
    venv_dir = tmp_dir / "env"
    wheel_cmd = [
        sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
        "--wheel-dir", str(wheel_dir), str(repo_root),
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
    return venv_dir, None


def run_wheel_smoke(repo_root: Path = ROOT) -> int:
    """Собрать wheel и проверить установку и запуск `lume` вне исходного репозитория."""
    if not (repo_root / "pyproject.toml").is_file():
        print(f"wheel_smoke: не найден pyproject.toml в {repo_root}", file=sys.stderr)
        return 1
    with tempfile.TemporaryDirectory(prefix="lume-wheel-smoke-") as raw_tmp:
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
        scripts = Path(cmd[-1]) / "bin"
        scripts.mkdir(parents=True, exist_ok=True)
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
        repo.mkdir()
        (repo / "pyproject.toml").write_text('[project]\nname = "genfacade"\n', encoding="utf-8")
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
