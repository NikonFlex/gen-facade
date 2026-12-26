#!/usr/bin/env python3
"""Покрытие изменённых строк PR (diff-cover, we#184, этап A).

Правило: строка, которую правит PR, должна быть исполнена тестами — не меньше 80% таких строк
(`[tool.diff_cover] fail_under` в `pyproject.toml`). Перед запуском проверяются три вещи, на
которых замок молча зеленеет:

* база сравнения существует и у неё есть общий предок с `HEAD` (иначе дифф пуст или не тот);
* отчёт покрытия — этого прогона: `tmp/coverage-pr.xml` создан не раньше метки
  `tmp/coverage-pr.stamp`, которую `tools/check.sh` кладёт перед pytest;
* каждый изменённый файл `genfacade/` есть в отчёте покрытия (иначе diff-cover пропустит его
  строки и покажет ложные 100%).

База — `GENFACADE_DIFF_BASE` (запасное имя — `WELTA_DIFF_BASE`), иначе `origin/main`.
Пустой дифф — не ошибка и виден в логе: после слияния на main сравнивать не с чем
(`GENFACADE_DIFF_BASE=HEAD`).
"""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "tmp" / "coverage-pr.xml"
STAMP = ROOT / "tmp" / "coverage-pr.stamp"
DEFAULT_BASE = "origin/main"
CHECKED_PREFIXES = ("genfacade/", "lume/")
LUME_PREFIX = "lume/"
DIFF_COVER_TIMEOUT_S = 180
# Модули группы [train], чьи тесты пропускаются без torch (`pytest.importorskip("torch")`, gf#508).
TORCH_ONLY = (
    "genfacade/train/gpt.py",
    "genfacade/train/sampling.py",
    "genfacade/train/fit.py",
    "genfacade/models/layout.py",
)


def git(*args: str) -> subprocess.CompletedProcess[str]:
    # git из PATH, аргументы — наши
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=ROOT, capture_output=True, text=True, check=False)


def base() -> str:
    name = (os.environ.get("GENFACADE_DIFF_BASE") or DEFAULT_BASE)
    # `origin/main..HEAD` тоже принимают: diff-cover ждёт одну ссылку
    return name.split("..", 1)[0]


def check_base(name: str) -> str | None:
    """Причина красного, если базы нет или истории не связаны; иначе None."""
    if git("rev-parse", "--verify", f"{name}^{{commit}}").returncode != 0:
        return (f"базы «{name}» нет в клоне: сделайте `git fetch origin` или задайте"
                " GENFACADE_DIFF_BASE")
    if git("merge-base", name, "HEAD").returncode != 0:
        return f"у «{name}» и HEAD нет общего предка — diff-cover сравнил бы не то"
    return None


def check_report() -> str | None:
    if not REPORT.is_file():
        return f"отчёта покрытия нет: {REPORT.relative_to(ROOT)} (pytest не запускался?)"
    if not STAMP.is_file():
        return f"метки прогона нет: {STAMP.relative_to(ROOT)} — отчёт может быть прошлого прогона"
    if REPORT.stat().st_mtime < STAMP.stat().st_mtime:
        return "отчёт покрытия старше метки прогона — это отчёт прошлого запуска"
    return None


def changed_files(name: str) -> list[str]:
    proc = git("diff", "--name-only", "--diff-filter=ACMR", f"{name}...HEAD")
    return [line for line in proc.stdout.splitlines() if line.endswith(".py")]


def _resolve_unique_matches(sources: list[Path], filename: str) -> list[str]:
    matches: list[str] = []
    for source in sources:
        path = (source / filename).resolve()
        if path.is_relative_to(ROOT):
            rel = path.relative_to(ROOT).as_posix()
            if rel not in matches:
                matches.append(rel)
    return matches


def covered_files() -> set[str]:
    """Файлы отчёта в путях от корня репо: неоднозначные мультикорневые записи отбрасываются."""
    tree = ElementTree.parse(REPORT)  # noqa: S314 — отчёт pytest-cov этого прогона
    root = tree.getroot()
    sources = [Path(each.text or "") for each in root.iter("source")] or [ROOT]
    covered: set[str] = set()
    for each in root.iter("class"):
        filename = each.get("filename")
        if filename is None:
            continue
        matches = _resolve_unique_matches(sources, filename)
        if len(matches) == 1:
            covered.add(matches[0])
    return covered


def check_covered(files: list[str]) -> list[str]:
    """Изменённые файлы `genfacade/` и `lume/`, которых нет в отчёте: строки прошли бы мимо."""
    covered = covered_files()
    return [path for path in files if path.startswith(CHECKED_PREFIXES)
            and Path(path).as_posix() not in covered]


def _diff_cover_bin() -> str:
    sibling = Path(sys.executable).parent / "diff-cover"
    return str(sibling) if sibling.is_file() else "diff-cover"


def _run_diff_cover(name: str, extra: list[str]) -> int:
    proc = subprocess.run(  # noqa: S603
        [_diff_cover_bin(), str(REPORT.relative_to(ROOT)), f"--compare-branch={name}",
         "--config-file", "pyproject.toml", "--show-uncovered", *extra],
        cwd=ROOT, check=False, timeout=DIFF_COVER_TIMEOUT_S,
    )
    return proc.returncode


def main(argv: list[str]) -> int:
    name = base()
    for reason in (check_base(name), check_report()):
        if reason is not None:
            print(f"diff-cover: {reason}", file=sys.stderr)
            return 1
    files = changed_files(name)
    if not files:
        print(f"diff-cover: изменённых файлов Python между «{name}» и HEAD нет —"
              " пустой дифф, проверять нечего")
    elif missed := check_covered(files):
        print("diff-cover: изменённые файлы отсутствуют в отчёте покрытия — строки"
              " прошли бы мимо замка:", file=sys.stderr)
        for path in missed:
            print(f"  ? {path}", file=sys.stderr)
        return 1
    exclude = ["--exclude", *TORCH_ONLY] if importlib.util.find_spec("torch") is None else []
    rc = _run_diff_cover(name, exclude)
    if rc == 0 and any(path.startswith(LUME_PREFIX) for path in files):
        return _run_diff_cover(name, ["--include", "lume/*", "lume/**/*", "--fail-under=100"])
    return rc


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
