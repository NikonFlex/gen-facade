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
import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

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
CODE_PREFIXES = ("genfacade/", "lume/", "tools/")
FORBIDDEN_DECORATORS = frozenset({"pytest.mark.skip", "pytest.mark.skipif", "pytest.mark.xfail"})
FORBIDDEN_CALLS = frozenset({"pytest.skip", "pytest.xfail"})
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
    """Изменённые, новые, удалённые и переименованные файлы; для запуска — живые тесты."""
    all_out = git(root, "diff", "--name-only", "--diff-filter=ACDMR", base, head)
    files = tuple(line for line in all_out.splitlines() if line)
    live_out = git(root, "diff", "--name-only", "--diff-filter=ACMR", base, head)
    tests = tuple(path for path in live_out.splitlines() if TEST_FILE.match(path))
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


def _git_bytes(root: Path, spec: str) -> bytes | None:
    done = subprocess.run(["git", "show", spec], cwd=root,  # noqa: S603, S607
                          capture_output=True, check=False, env=git_env())
    return done.stdout if done.returncode == 0 else None


def _is_ancestor(root: Path, ancestor: str, descendant: str) -> bool:
    done = subprocess.run(  # noqa: S603
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],  # noqa: S607
        cwd=root, capture_output=True, check=False, env=git_env(),
    )
    return done.returncode == 0


def _manifest_fields_ok(data: dict[str, Any]) -> bool:
    return (
        all(isinstance(data.get(k), str) and data[k] for k in ("base_sha", "red_commit_sha"))
        and isinstance(data.get("nodeids"), list)
        and bool(data["nodeids"])
        and isinstance(data.get("test_sha256"), dict)
        and bool(data["test_sha256"])
    )


def _load_manifest(manifest_path: Path) -> tuple[dict[str, Any] | None, str]:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"RedManifest не читается: {exc}"
    if not isinstance(data, dict) or not _manifest_fields_ok(data):
        return None, "RedManifest: неверная схема или пустые обязательные поля"
    return data, ""


def _dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Call):
        return _dotted_name(node.func)
    if isinstance(node, ast.Attribute):
        return f"{_dotted_name(node.value)}.{node.attr}"
    return node.id if isinstance(node, ast.Name) else ""


def _ast_violation(node: ast.AST, rel: str) -> list[str]:
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        return [
            f"{rel}:{node.name} помечен @{m}"
            for dec in node.decorator_list if (m := _dotted_name(dec)) in FORBIDDEN_DECORATORS
        ]
    is_bad_call = isinstance(node, ast.Call) and (m := _dotted_name(node.func)) in FORBIDDEN_CALLS
    return [f"{rel}: запрещён вызов {m}()"] if is_bad_call else []


def _check_test_ast(rel: str, raw: bytes, expected_names: set[str]) -> list[str]:
    tree = ast.parse(raw.decode("utf-8"), filename=rel)
    problems: list[str] = []
    defined: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            defined.add(node.name)
        problems += _ast_violation(node, rel)
    missing = sorted(expected_names - defined)
    return problems + [f"{rel}: отсутствует тест {name}" for name in missing]


def _pytest_ini(root: Path, ref: str) -> Any:
    raw = _git_bytes(root, f"{ref}:pyproject.toml")
    return (
        tomllib.loads(raw.decode("utf-8")).get("tool", {}).get("pytest", {}).get("ini_options")
        if raw else None
    )


def _check_manifest_hashes(root: Path, head: str, data: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    tracked: dict[str, str] = {}
    for key in ("test_sha256", "conftest_hashes", "fixture_hashes"):
        tracked.update(data.get(key) or {})
    for rel, expected in tracked.items():
        blob = _git_bytes(root, f"{head}:{rel}")
        if blob is None or hashlib.sha256(blob).hexdigest() != expected:
            problems.append(f"файл {rel} изменён после red-коммита")
    return problems


def _manifest_nodeids(nodeids: list[str]) -> dict[str, set[str]]:
    by_file: dict[str, set[str]] = {}
    for nodeid in nodeids:
        rel, _, rest = nodeid.partition("::")
        by_file.setdefault(rel, set()).add(rest.split("[", 1)[0].split("::")[-1])
    return by_file


def _check_manifest_tree(
    root: Path, refs: tuple[str, str], data: dict[str, Any]
) -> list[str]:
    base_sha, head = refs
    red_sha = data["red_commit_sha"]
    problems: list[str] = []
    if (
        data["base_sha"] != base_sha
        or not _is_ancestor(root, base_sha, red_sha)
        or not _is_ancestor(root, red_sha, head)
    ):
        problems.append("цепочка base_sha -> red_commit_sha -> head нарушена")
    changed = git(root, "diff", "--name-only", red_sha, head, "--", "tests").splitlines()
    if changed:
        problems.append(f"каталог tests/ изменён после red: {', '.join(changed)}")
    problems += _check_manifest_hashes(root, head, data)
    if _pytest_ini(root, red_sha) != _pytest_ini(root, head):
        problems.append("секция [tool.pytest.ini_options] изменена после red")
    return problems


def verify_red_manifest(
    root: Path,
    base: str,
    head: str,
    manifest_path: Path,
    emit: Callable[[str], None] = print,
) -> int:
    """Проверяет замок RedManifest между base, red_commit_sha и head."""
    data, err = _load_manifest(manifest_path)
    if data is None:
        emit(f"ОШИБКА: {err}")
        return 1
    base_sha = git(root, "rev-parse", base).strip()
    problems = _check_manifest_tree(root, (base_sha, head), data)
    by_file = _manifest_nodeids(data["nodeids"])
    for rel in data["test_sha256"]:
        raw = _git_bytes(root, f"{head}:{rel}")
        if raw is not None:
            problems += _check_test_ast(rel, raw, by_file.get(rel, set()))
    for item in problems:
        emit(f"ОШИБКА RedManifest: {item}")
    return 1 if problems else 0


def _run_pytest_raw(tree: Path, tests: tuple[str, ...]) -> tuple[int, str]:
    env = git_env()
    env["PYTHONPATH"] = str(tree)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    done = subprocess.run(command, cwd=tree, check=False, env=env,  # noqa: S603
                          capture_output=True, text=True)
    return done.returncode, f"{done.stdout}\n{done.stderr}"


def run_pytest(tree: Path, tests: tuple[str, ...]) -> int:
    """Код pytest на новых тестах поверх кода базы."""
    return _run_pytest_raw(tree, tests)[0]


def _manifest_allows_import_red(tree: Path, tests: tuple[str, ...], manifest_path: Path) -> bool:
    data, _ = _load_manifest(manifest_path)
    markers = list((data or {}).get("expected_failure_markers", {}).values())
    import_markers = [m for m in markers if "ModuleNotFoundError" in m or "ImportError" in m]
    code, output = _run_pytest_raw(tree, tests) if import_markers else (0, "")
    return code == 2 and any(m in output for m in import_markers)


def _report_red_result(
    code: int,
    import_red: bool,
    tests: tuple[str, ...],
    out: Callable[[str], None],
) -> int:
    if code == 0:
        out("ОШИБКА: новые тесты зелёные на старом коде — red-проверка не пройдена.")
        out("Подозрительные тесты (не проверяют новое поведение):")
        for path in tests:
            out(f"  - {path}")
        return 1
    if code == 5:
        out("ОШИБКА: pytest не нашёл ни одного теста в изменённых файлах.")
        return 1
    if code != 1 and not import_red:
        out(f"ОШИБКА: pytest на базе завершился с кодом {code} (ожидался код 1)")
        return 1
    return 0


def gate(
    root: Path, base: str, head: str, title: str,
    out: Callable[[str], None] = print, *, red_manifest: Path | None = None,
) -> int:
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
    if red_manifest is not None and verify_red_manifest(root, base, head, red_manifest, out):
        return 1
    with base_tree(root, base) as tree:
        copy_head_tests(root, head, found.tests, tree)
        code = run_pytest(tree, found.tests)
        import_red = code == 2 and red_manifest is not None and _manifest_allows_import_red(
            tree, found.tests, red_manifest
        )
    if _report_red_result(code, import_red, found.tests, out):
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
    parser.add_argument("--red-manifest", type=Path, default=None)
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    try:
        return gate(Path.cwd(), args.base, args.head, args.title, red_manifest=args.red_manifest)
    except (RuntimeError, subprocess.SubprocessError) as exc:
        print(f"red-проверка не выполнена: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
