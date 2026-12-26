#!/usr/bin/env python3
"""SDD-гейт на PR: `feat:` с правкой продуктового кода обязан обновлять живые спеки (gf#546).

    python3 tools/pr_spec_gate.py --base origin/main --head HEAD --title "feat: …"
    python3 tools/pr_spec_gate.py --selftest

Для PR с типом `feat`, в котором изменены файлы `genfacade/`, в том же диффе должна быть
правка `openspec/specs/**`. Исключение — только явная строка в теле PR
`Спека не затронута: <причина не короче 15 знаков>` (для внутренних правок без изменения
наблюдаемого поведения). Пустая отписка «Описание продукта не затронуто» для `feat` не проходит.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
from tools import pr_red_gate, script_common  # noqa: E402

PRODUCT_PREFIXES = ("genfacade/", "lume/")
SPEC_PREFIX = "openspec/specs/"
MIN_REASON = 15
RE_SKIP_REASON = re.compile(r"^\s*Спека не затронута:\s*(.+?)\s*$", re.M | re.I)


def changed_files(root: Path, base: str, head: str) -> tuple[str, ...]:
    """Файлы, изменённые, добавленные, удалённые или переименованные между базой и головой PR."""
    output = pr_red_gate.git(
        root, "diff", "--name-only", "--no-renames", "--diff-filter=ACDMR", base, head
    )
    return tuple(line for line in output.splitlines() if line)


def has_skip_reason(body: str) -> bool:
    """В теле PR есть конкретная причина пропуска спеки (не короче MIN_REASON знаков)."""
    match = RE_SKIP_REASON.search(body or "")
    return bool(match and len(match.group(1).strip()) >= MIN_REASON)


def check_files(
    files: tuple[str, ...], title: str, body: str, out: Callable[[str], None] = print
) -> int:
    """0 — SDD-гейт пройден (или пропуск); 1 — feat меняет продукт без обновления спеки."""
    kind = pr_red_gate.commit_type(title)
    if kind != "feat":
        out(f"sdd-пропуск: тип PR `{kind or 'не задан'}` не `feat`")
        return 0
    if not any(path.startswith(PRODUCT_PREFIXES) for path in files):
        out("sdd-пропуск: продуктовый код `genfacade/` не затронут")
        return 0
    if any(path.startswith(SPEC_PREFIX) for path in files):
        out("sdd подтверждён: живая спека `openspec/specs/**` обновлена в PR")
        return 0
    if has_skip_reason(body):
        out("sdd-пропуск: указана явная причина `Спека не затронута: …`")
        return 0
    out("ОШИБКА SDD: `feat`-PR меняет код `genfacade/`/`lume/`, но не `openspec/specs/**`.")
    out("Сначала обновите живую спеку (после `spec-grill`) или укажите в теле PR конкретную")
    out(f"причину строкой `Спека не затронута: <причина от {MIN_REASON} знаков>`.")
    return 1


def selftest() -> int:
    bad: list[str] = []
    cases: list[tuple[str, tuple[str, ...], str, str, int]] = [
        ("feat с кодом и спекой", ("genfacade/a.py", "openspec/specs/facade/spec.md"),
         "feat(render): новая крыша", "Closes #1", 0),
        ("feat с кодом без спеки (старая отписка)", ("genfacade/a.py",),
         "feat(render): новая крыша", "Описание продукта не затронуто.", 1),
        ("feat с кодом и короткой отпиской", ("genfacade/a.py",),
         "feat(render): новая крыша", "Спека не затронута: мелочь", 1),
        ("feat с кодом и явной причиной", ("genfacade/a.py",), "feat(train): кэш KV",
         "Спека не затронута: внутреннее ускорение инференса без смены выхода", 0),
        ("fix с кодом без спеки", ("genfacade/a.py",),
         "fix(render): отступ", "Closes #2", 0),
        ("feat только в tools/", ("tools/x.py",),
         "feat(tools): новый скрипт", "Closes #3", 0),
    ]
    for label, files, title, body, want in cases:
        lines: list[str] = []
        got = check_files(files, title, body, lines.append)
        if got != want:
            bad.append(f"{label}: получили {got}, ждали {want}; вывод: {lines}")
    return script_common.report(bad, f"SDD-гейт проверен на {len(cases)} случаях")


def _parse(argv: list[str] | None = None) -> argparse.Namespace:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--selftest", action="store_true")
    cli.add_argument("--base", default="origin/main")
    cli.add_argument("--head", default="HEAD")
    cli.add_argument("--title", default="")
    cli.add_argument("--body", default=None)
    return cli.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    opts = _parse(argv)
    if opts.selftest:
        return selftest()
    body = os.environ.get("PR_BODY", "") if opts.body is None else opts.body
    try:
        return check_files(changed_files(Path.cwd(), opts.base, opts.head), opts.title, body)
    except (RuntimeError, subprocess.SubprocessError) as exc:
        print(f"sdd-проверка не выполнена: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
