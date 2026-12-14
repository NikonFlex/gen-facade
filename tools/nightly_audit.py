#!/usr/bin/env python3
"""Фаза 1 ночного аудита Gen Facade (0 токенов). Выход — tmp/nightly-report.json.

    python3 tools/nightly_audit.py [--base REF] [--out tmp/nightly-report.json]
    python3 tools/nightly_audit.py --selftest

Собирает коммиты основной ветки за последние 24 часа (или от --base), фильтрует пути по
области приложения (genfacade/, openspec/specs/, tests/), гоняет полный pytest и
`sh tools/check.sh --project-only`, и формирует argv для Jev-префильтра чистого контура.
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.script_common import git_env, report  # noqa: E402

APP_PREFIXES = ("genfacade/", "openspec/specs/", "tests/")
DEFAULT_OUT = Path("tmp/nightly-report.json")


def is_app_path(path: str) -> bool:
    return path.startswith(APP_PREFIXES)


def clean_contour_argv(base: str | None, paths: list[str], root: Path = ROOT) -> dict[str, Any]:
    app_paths = sorted({p for p in paths if is_app_path(p) and not p.startswith("openspec/")})
    if not base or not app_paths:
        return {"base": base, "paths": app_paths, "argv": [], "reason": "нет правок кода за окно"}
    script = str((root / "tools/clean_contour_jev.py").resolve())
    return {
        "base": base,
        "paths": app_paths,
        "argv": [sys.executable, script, "--base", base, "--paths", *app_paths],
    }


def detect_base(root: Path, since_hours: int = 24) -> str | None:
    since = f"--since={since_hours} hours ago"
    done = subprocess.run(  # noqa: S603
        ["git", "-C", str(root), "log", since, "--format=%H", "--reverse"],  # noqa: S607
        capture_output=True, text=True, check=False, env=git_env(),
    )
    commits = [line.strip() for line in done.stdout.splitlines() if line.strip()]
    if not commits:
        return None
    parent = subprocess.run(  # noqa: S603
        ["git", "-C", str(root), "rev-parse", f"{commits[0]}^"],  # noqa: S607
        capture_output=True, text=True, check=False, env=git_env(),
    )
    return parent.stdout.strip() if parent.returncode == 0 else commits[0]


def changed_since(root: Path, base: str | None) -> list[str]:
    if not base:
        return []
    done = subprocess.run(  # noqa: S603
        ["git", "-C", str(root), "-c", "core.quotePath=false", "diff", "--name-only", base],  # noqa: S607
        capture_output=True, text=True, check=False, env=git_env(),
    )
    if done.returncode != 0:
        return []
    return sorted({line.strip() for line in done.stdout.splitlines() if line.strip()})


def _run_stage(name: str, cmd: list[str], root: Path) -> dict[str, Any]:
    done = subprocess.run(  # noqa: S603
        cmd, cwd=root, capture_output=True, text=True, check=False, env=git_env(),
    )
    return {
        "name": name,
        "status": "passed" if done.returncode == 0 else "failed",
        "returncode": done.returncode,
        "tail": (done.stdout + done.stderr).splitlines()[-30:],
    }


def run_audit(root: Path, base: str | None, out: Path) -> int:
    ref = base or detect_base(root)
    paths = changed_since(root, ref)
    stages = [
        _run_stage("check.sh --project-only", ["sh", "tools/check.sh", "--project-only"], root),
        _run_stage("pytest", [sys.executable, "-m", "pytest", "-q"], root),
    ]
    payload = {
        "generatedAt": datetime.datetime.now(datetime.UTC).isoformat(),
        "base": ref,
        "changedPaths": paths,
        "appPaths": [p for p in paths if is_app_path(p)],
        "clean_contour_jev": clean_contour_argv(ref, paths, root),
        "stages": stages,
    }
    out_path = out if out.is_absolute() else root / out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    failed = any(stage["status"] != "passed" for stage in stages)
    print(f"ночной отчёт: {out_path} ({'FAIL' if failed else 'OK'})")
    return 1 if failed else 0


def selftest() -> int:
    problems = []
    if not (is_app_path("genfacade/cli.py") and is_app_path("openspec/specs/a/spec.md")):
        problems.append("is_app_path не принял genfacade/ или openspec/specs/")
    if is_app_path("tools/nightly_audit.py") or is_app_path("docs/tasks/gf-0001.md"):
        problems.append("is_app_path принял инфраструктурный путь")
    empty = clean_contour_argv("abc123", ["docs/tasks/gf-0001.md"])
    if empty["argv"]:
        problems.append(f"ожидался пустой argv для docs/, получено {empty}")
    filled = clean_contour_argv("abc123", ["genfacade/cli.py", "tests/test_cli.py"], ROOT)
    if filled["base"] != "abc123" or "--paths" not in filled["argv"]:
        problems.append(f"неверный clean_contour_argv: {filled}")
    with tempfile.TemporaryDirectory(prefix="genfacade-nightly-") as tmp:
        repo = Path(tmp)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True, env=git_env())  # noqa: S603, S607
        subprocess.run(["git", "config", "user.email", "t@e"], cwd=repo, check=True, env=git_env())  # noqa: S603, S607
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True, env=git_env())  # noqa: S603, S607
        (repo / "genfacade").mkdir()
        (repo / "genfacade/a.py").write_text("x = 1\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo, check=True, env=git_env())  # noqa: S603, S607
        subprocess.run(["git", "commit", "-qm", "init"], cwd=repo, check=True, env=git_env())  # noqa: S603, S607
        base = subprocess.run(  # noqa: S603
            ["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True,  # noqa: S607
            env=git_env(),
        ).stdout.strip()
        (repo / "genfacade/a.py").write_text("x = 2\n", encoding="utf-8")
        if changed_since(repo, base) != ["genfacade/a.py"]:
            problems.append("changed_since не нашёл правку genfacade/a.py")
    return report(problems, "фильтр области, clean_contour_jev argv и сбор диффа")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Фаза 1 ночного аудита Gen Facade")
    parser.add_argument("--base", help="базовый коммит для диффа")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="куда записать JSON-отчёт")
    parser.add_argument("--selftest", action="store_true", help="офлайн-самопроверка")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    return run_audit(ROOT, args.base, Path(args.out))


if __name__ == "__main__":
    sys.exit(main())
