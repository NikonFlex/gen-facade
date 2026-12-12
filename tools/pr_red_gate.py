#!/usr/bin/env python3
"""Red-проверка новых тестов на PR: тест обязан падать на коде базы.

    python3 tools/pr_red_gate.py --base origin/main --head HEAD --title "feat: …"
    python3 tools/pr_red_gate.py --selftest

Для PR с типом `feat`/`fix`, где изменены и код (`genfacade/`, `tools/`), и тесты
(`tests/test_*.py`), изменённые и новые тестовые файлы кладутся во временный worktree на базе
`--base` (старый код без правок PR) и прогоняются через pytest. Красный прогон подтверждает, что
тест проверяет новое поведение; если все тесты зелёные на старом коде — гейт перечисляет
подозрительные файлы и возвращает 1. Остальные типы коммитов (`test:`, `refactor:`, `docs:`,
`chore:`, `build:`, `style:` и прочие) пропускаются с пояснением.

Гейт не заменяет полный набор тестов: он проверяет только связь «новый тест ↔ новое поведение».
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.script_common import git_env, report  # noqa: E402 — корень репо в пути

#: типы PR, для которых новый тест обязан краснеть на коде базы
GATED = ("feat", "fix")
#: типы PR, которые явно не несут нового поведения и пропускают red-проверку
SKIPPED = {
    "test": "меняет только тесты",
    "refactor": "не меняет наблюдаемое поведение",
    "docs": "меняет только документацию",
    "chore": "служебная правка",
    "build": "сборка и зависимости",
    "style": "оформление без изменения поведения",
}
CODE_PREFIXES = ("genfacade/", "tools/")
TEST_FILE = re.compile(r"^tests/(?:.+/)?test_[^/]+\.py$")
TITLE_TYPE = re.compile(r"^([a-z]+)(?:\([^)]*\))?!?\s*:", re.I)


@dataclass(frozen=True)
class Changes:
    """Что изменено между базой и головой PR."""

    files: tuple[str, ...]
    tests: tuple[str, ...]
    code: bool


def git(root: Path, *args: str) -> str:
    """Вывод git или исключение с его stderr."""
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,  # noqa: S603, S607
                          check=False, env=git_env())
    if done.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr.strip()}")
    return done.stdout


def commit_type(title: str) -> str:
    """Тип Conventional Commits из заголовка PR; пустая строка — типа нет."""
    match = TITLE_TYPE.match(title.strip())
    if match:
        return match.group(1).lower()
    first = title.strip().split(maxsplit=1)[0].lower() if title.strip() else ""
    return re.sub(r"[^a-z].*", "", first)


def changes(root: Path, base: str, head: str) -> Changes:
    """Изменённые и новые файлы, из них — тесты и код."""
    output = git(root, "diff", "--name-only", "--diff-filter=AM", base, head)
    files = tuple(line for line in output.splitlines() if line)
    tests = tuple(path for path in files if TEST_FILE.match(path))
    return Changes(files, tests, any(path.startswith(CODE_PREFIXES) for path in files))


@contextmanager
def base_tree(root: Path, base: str) -> Iterator[Path]:
    """Временный worktree с кодом базы; удаляется даже при падении pytest."""
    with tempfile.TemporaryDirectory(prefix="genfacade-red-gate-") as folder:
        tree = Path(folder) / "base"
        git(root, "worktree", "add", "--detach", str(tree), base)
        try:
            yield tree
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(tree)],  # noqa: S603, S607
                           cwd=root, capture_output=True, env=git_env(), check=False)
            subprocess.run(["git", "worktree", "prune"], cwd=root,  # noqa: S603, S607
                           capture_output=True, env=git_env(), check=False)


def copy_head_tests(root: Path, head: str, tests: tuple[str, ...], tree: Path) -> None:
    """Кладёт в worktree версии тестов из головы PR — код остаётся базовым."""
    for relative in tests:
        content = subprocess.run(["git", "show", f"{head}:{relative}"], cwd=root,  # noqa: S603, S607
                                 capture_output=True, check=False, env=git_env())
        if content.returncode:
            raise RuntimeError(f"git show {head}:{relative}: файла нет в голове PR")
        target = tree / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.stdout)


def run_pytest(tree: Path, tests: tuple[str, ...]) -> int:
    """Код pytest на новых тестах поверх кода базы."""
    env = git_env()
    env["PYTHONPATH"] = str(tree)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    done = subprocess.run(command, cwd=tree, check=False, env=env,  # noqa: S603
                          capture_output=True, text=True)
    return done.returncode


def gate(root: Path, base: str, head: str, title: str, out: Callable[[str], None] = print) -> int:
    """Код 0 — проверка пройдена или пропущена, 1 — новый тест не краснеет на базе."""
    kind = commit_type(title)
    if kind not in GATED:
        reason = SKIPPED.get(kind, "нет типа feat:/fix:")
        out(f"пропуск: тип «{kind or 'без типа'}» — {reason}")
        return 0
    found = changes(root, base, head)
    if not found.tests or not found.code:
        missing = "тесты" if not found.tests else "код genfacade/ или tools/"
        out(f"пропуск: в PR {kind}: нет изменённых {missing}")
        return 0
    with base_tree(root, base) as tree:
        copy_head_tests(root, head, found.tests, tree)
        code = run_pytest(tree, found.tests)
    if code == 0:
        out("ОШИБКА: новые тесты зелёные на старом коде — red-проверка не пройдена.")
        out("Подозрительные тесты (не проверяют новое поведение):")
        for path in found.tests:
            out(f"  - {path}")
        return 1
    if code == 5:
        out("ОШИБКА: pytest не нашёл ни одного теста в изменённых файлах.")
        return 1
    out(f"red подтверждён: pytest на коде {base} вернул {code}, изменённые тесты падают")
    return 0


def write_file(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def commit(root: Path, message: str) -> str:
    git(root, "add", "-A")
    git(root, "-c", "user.name=selftest", "-c", "user.email=selftest@example",
        "commit", "-m", message)
    return git(root, "rev-parse", "HEAD").strip()


def make_repo(root: Path, test_name: str, expected: int, change: str) -> tuple[str, str]:
    """Репозиторий: база с `answer() = 1` и голова с правкой кода и новым тестом."""
    root.mkdir(parents=True)
    git(root, "init")
    write_file(root, "genfacade/__init__.py", "")
    write_file(root, "genfacade/example.py", "def answer():\n    return 1\n")
    base = commit(root, "base")
    write_file(root, "genfacade/example.py", f"def answer():\n    return 1\n{change}\n")
    write_file(root, f"tests/{test_name}",
               f"from genfacade.example import answer\n\n\n"
               f"def test_answer():\n    assert answer() == {expected}\n")
    head = commit(root, "head")
    return base, head


def capture(root: Path, base: str, head: str, title: str) -> tuple[int, str]:
    lines: list[str] = []
    code = gate(root, base, head, title, lines.append)
    return code, "\n".join(lines)


def selftest() -> int:
    bad: list[str] = []
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        # «Всегда зелёный» тест во вложенной папке (как tests/unit/test_*.py): обязан ловиться.
        root = tmp / "fake"
        base, head = make_repo(root, "unit/test_fake.py", 1, "def unused():\n    return 0")
        code, output = capture(root, base, head, "feat: новая функция")
        if code != 1 or "tests/unit/test_fake.py" not in output:
            bad.append(f"фейковый тест не пойман: код {code}, вывод {output!r}")
        # Настоящий feat-тест падает на базе (answer() = 1, ждём 2).
        root = tmp / "real"
        base, head = make_repo(root, "test_real.py", 2, "")
        code, output = capture(root, base, head, "feat: новая функция")
        if code != 0 or "red подтверждён" not in output:
            bad.append(f"настоящий red-тест не пропущен: код {code}, вывод {output!r}")
        # Явный пропуск для docs: — worktree и pytest не нужны.
        code, output = capture(root, base, head, "docs: описание")
        if code != 0 or "пропуск" not in output:
            bad.append(f"docs: не пропущен: код {code}, вывод {output!r}")
    return report(bad, "гейт ловит фейковый тест, пропускает red-тест и docs:")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selftest", action="store_true", help="прогнать самопроверку гейта")
    parser.add_argument("--base", default="origin/main")
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--title", default="")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    try:
        return gate(Path.cwd(), args.base, args.head, args.title)
    except (RuntimeError, subprocess.SubprocessError) as exc:
        print(f"red-проверка не выполнена: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
