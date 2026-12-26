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

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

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
FORBIDDEN_MARKERS = frozenset({"skip", "skipif", "xfail"})
OUTCOME_PASSED, OUTCOME_FAILED, OUTCOME_SKIPPED = "passed", "failed", "skipped"
GUARDED_CONFIGS = frozenset({"conftest.py", "pytest.ini", ".pytest.ini", "tox.ini", "setup.cfg"})
SHA256_RE = r"^[0-9a-f]{64}$"
SHA256_PAT = re.compile(SHA256_RE)
GIT_TIMEOUT = 60
PYTEST_TIMEOUT = 600
TEST_FILE = re.compile(r"^tests/(?:.+/)?test_[^/]+\.py$")
TITLE_TYPE = re.compile(r"^([a-z]+)(?:\([^)]*\))?!?\s*:", re.I)
INI_HEADER = re.compile(r"(?m)^[ \t]*\[[ \t]*tool\.pytest\.ini_options[ \t]*\][ \t]*(?:#.*)?\r?$")
PROBE_PREFIX = "RED_PROBE:"
PROBE_SCRIPT = (
    "import json, sys, pytest\n"
    "class P:\n"
    "    def __init__(self):\n"
    "        self.items, self.deselected = {}, []\n"
    "    def pytest_deselected(self, items):\n"
    "        self.deselected.extend(i.nodeid for i in items)\n"
    "    def pytest_collection_finish(self, session):\n"
    f"        bad = {sorted(FORBIDDEN_MARKERS)!r}\n"
    "        for i in session.items:\n"
    "            ms = sorted({m.name for m in i.iter_markers()} & set(bad))\n"
    "            self.items[i.nodeid] = {'markers': ms, 'outcomes': {}, 'wasxfail': False}\n"
    "    def pytest_runtest_logreport(self, report):\n"
    "        row = self.items.setdefault(report.nodeid, "
    "{'markers': [], 'outcomes': {}, 'wasxfail': False})\n"
    "        row['outcomes'][report.when] = report.outcome\n"
    "        if hasattr(report, 'wasxfail'):\n"
    "            row['wasxfail'] = True\n"
    "p = P()\n"
    "flags = ['-q', '-p', 'no:cacheprovider', '--maxfail=0']\n"
    "rc = pytest.main([*flags, *sys.argv[1:]], plugins=[p])\n"
    "out = {'rc': int(rc), 'items': p.items, 'deselected': p.deselected}\n"
    f"print({PROBE_PREFIX!r} + json.dumps(out, ensure_ascii=False))\n"
)


class _ItemProbe(BaseModel):
    markers: list[str]
    outcomes: dict[str, str]
    wasxfail: bool


class _ProbeResult(BaseModel):
    rc: int
    items: dict[str, _ItemProbe]
    deselected: list[str]


class RedManifestModel(BaseModel):
    """Типизированная схема квитанции RedManifest."""

    model_config = ConfigDict(extra="ignore")
    base_sha: str = Field(min_length=1)
    red_commit_sha: str = Field(min_length=1)
    nodeids: list[str] = Field(min_length=1)
    test_sha256: dict[str, str] = Field(min_length=1)
    conftest_hashes: dict[str, str] = Field(default_factory=dict)
    fixture_hashes: dict[str, str] = Field(default_factory=dict)
    expected_failure_markers: dict[str, str] = Field(default_factory=dict)
    red_tree: str | None = Field(default=None, pattern=r"^[0-9a-f]{40}$")
    pytest_config_hash: str | None = Field(default=None, pattern=SHA256_RE)

    @field_validator("test_sha256", "conftest_hashes", "fixture_hashes")
    @classmethod
    def _validate_sha_map(cls, mapping: dict[str, str]) -> dict[str, str]:
        if any(not SHA256_PAT.match(digest) for digest in mapping.values()):
            raise ValueError("все хеши в RedManifest обязаны быть 64-символьным hex SHA-256")
        return mapping


@dataclass(frozen=True)
class Changes:
    """Что изменено между базой и головой PR."""

    files: tuple[str, ...]
    tests: tuple[str, ...]
    code: bool


def git(root: Path, *args: str) -> str:
    """Вывод git или исключение с его stderr."""
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True,  # noqa: S603, S607
                          check=False, env=git_env(), timeout=GIT_TIMEOUT)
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
    all_out = git(root, "diff", "--name-only", "--no-renames", "--diff-filter=ACDMR", base, head)
    files = tuple(line for line in all_out.splitlines() if line)
    live_out = git(root, "diff", "--name-only", "--no-renames", "--diff-filter=ACMR", base, head)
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
                           cwd=root, capture_output=True, env=git_env(), check=False,
                           timeout=GIT_TIMEOUT)
            subprocess.run(["git", "worktree", "prune"], cwd=root,  # noqa: S603, S607
                           capture_output=True, env=git_env(), check=False, timeout=GIT_TIMEOUT)


def copy_head_tests(root: Path, head: str, tests: tuple[str, ...], tree: Path) -> None:
    """Кладёт в worktree версии тестов из головы PR — код остаётся базовым."""
    for relative in tests:
        content = subprocess.run(["git", "show", f"{head}:{relative}"], cwd=root,  # noqa: S603, S607
                                 capture_output=True, check=False, env=git_env(),
                                 timeout=GIT_TIMEOUT)
        if content.returncode:
            raise RuntimeError(f"git show {head}:{relative}: файла нет в голове PR")
        target = tree / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.stdout)


def _git_bytes(root: Path, spec: str) -> bytes | None:
    exists = subprocess.run(["git", "cat-file", "-e", spec], cwd=root,  # noqa: S603, S607
                            capture_output=True, check=False, env=git_env(), timeout=GIT_TIMEOUT)
    if exists.returncode != 0:
        return None
    done = subprocess.run(["git", "show", spec], cwd=root,  # noqa: S603, S607
                          capture_output=True, check=False, env=git_env(), timeout=GIT_TIMEOUT)
    return done.stdout if done.returncode == 0 else None


def _sha256_git(root: Path, spec: str) -> str | None:
    blob = _git_bytes(root, spec)
    return hashlib.sha256(blob).hexdigest() if blob is not None else None


def _is_ancestor(root: Path, ancestor: str, descendant: str) -> bool:
    done = subprocess.run(  # noqa: S603
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],  # noqa: S607
        cwd=root, capture_output=True, check=False, env=git_env(), timeout=GIT_TIMEOUT,
    )
    return done.returncode == 0


def _load_manifest(manifest_path: Path) -> tuple[RedManifestModel | None, str]:
    try:
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None, "RedManifest: ожидался JSON-объект"
        model = RedManifestModel.model_validate(raw)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        return None, f"RedManifest не читается или неверная схема: {exc}"
    bad = any(k in raw and not raw[k] for k in ("red_tree", "pytest_config_hash"))
    return (None, "RedManifest: пустой red_tree/pytest_config_hash") if bad else (model, "")


def _advance_toml_str(text: str, idx: int, quote: str) -> tuple[int, str]:
    is_multi = len(quote) == 3
    if text.startswith(quote, idx):
        return idx + len(quote), ""
    escaped = quote in ('"', '"""') and text[idx] == "\\"
    return idx + (2 if escaped else 1), quote if (is_multi or text[idx] != quote) else ""


def _step_toml_code(text: str, idx: int, depth: int, bol: bool) -> tuple[int, str, int, bool]:
    ch = text[idx]
    if ch == "\n" or (bol and ch in " \t"):
        return idx + 1, "", depth, True
    if text.startswith(('"""', "'''"), idx):
        return idx + 3, text[idx:idx + 3], depth, False
    if ch in ('"', "'"):
        return idx + 1, ch, depth, False
    skip = (text.find("\n", idx) + 1 or len(text)) if ch == "#" else idx + 1
    return skip, "", depth + (ch in "[{") - (ch in "]}"), ch == "#"


def _scan_toml_section_end(text: str, start: int) -> int:
    idx, length, quote, depth, bol = start, len(text), "", 0, True
    while idx < length:
        if quote:
            idx, quote = _advance_toml_str(text, idx, quote)
            bol = False
        elif bol and depth == 0 and text[idx] == "[":
            return idx
        else:
            idx, quote, depth, bol = _step_toml_code(text, idx, depth, bol)
    return length


def _pytest_ini_state(root: Path, ref: str) -> tuple[bool, bytes | None]:
    raw = _git_bytes(root, f"{ref}:pyproject.toml")
    text = raw.decode("utf-8") if raw is not None else ""
    pytest_tbl = (tomllib.loads(text) if text else {}).get("tool", {}).get("pytest")
    has_ini = isinstance(pytest_tbl, dict) and "ini_options" in pytest_tbl
    start = INI_HEADER.search(text) if has_ini else None
    sliced = text[start.start():_scan_toml_section_end(text, start.end())] if start else ""
    parsed = tomllib.loads(sliced) if sliced else {}
    ok = has_ini and parsed.get("tool", {}).get("pytest", {}).get("ini_options") == (
        pytest_tbl["ini_options"]
    )
    return has_ini, (sliced.rstrip("\r\n").encode("utf-8") if ok else None)


def _check_pytest_ini(root: Path, red_sha: str, head: str) -> list[str]:
    has_red, slice_red = _pytest_ini_state(root, red_sha)
    has_head, slice_head = _pytest_ini_state(root, head)
    bad_bounds = (has_red and slice_red is None) or (has_head and slice_head is None)
    diff_msg = "секция [tool.pytest.ini_options] изменена" if slice_red != slice_head else ""
    msg = "не удалось выделить сырые границы [tool.pytest.ini_options]" if bad_bounds else diff_msg
    return [msg] if msg else []


def _guarded_file_map(root: Path, ref: str) -> dict[str, str | None]:
    listing = git(root, "ls-tree", "-r", "--name-only", ref)
    paths = [p for p in listing.splitlines() if Path(p).name in GUARDED_CONFIGS]
    return {p: _sha256_git(root, f"{ref}:{p}") for p in paths}


def _check_hash_map(
    root: Path, refs: tuple[str, str], mapping: dict[str, str], seen: dict[str, str]
) -> list[str]:
    red_sha, head = refs
    problems: list[str] = []
    for rel, expected in mapping.items():
        if rel in seen and seen[rel] != expected:
            problems.append(f"конфликт хешей RedManifest для {rel}")
            continue
        seen[rel] = expected
        if _sha256_git(root, f"{red_sha}:{rel}") != expected or (
            _sha256_git(root, f"{head}:{rel}") != expected
        ):
            problems.append(f"файл {rel} отсутствует или не совпадает с хешем RedManifest")
    return problems


def _check_manifest_hashes(
    root: Path, refs: tuple[str, str], model: RedManifestModel
) -> list[str]:
    red_sha, _head = refs
    problems: list[str] = []
    actual_tree = git(root, "rev-parse", f"{red_sha}^{{tree}}").strip()
    if model.red_tree is not None and actual_tree != model.red_tree:
        problems.append("red_tree не совпадает с деревом red_commit_sha")
    cfg_sha = _sha256_git(root, f"{red_sha}:pyproject.toml")
    if model.pytest_config_hash is not None and cfg_sha != model.pytest_config_hash:
        problems.append("pytest_config_hash не совпадает с pyproject.toml на red")
    seen: dict[str, str] = {}
    for mapping in (model.test_sha256, model.conftest_hashes, model.fixture_hashes):
        problems += _check_hash_map(root, refs, mapping, seen)
    return problems


def _check_manifest_tree(
    root: Path, refs: tuple[str, str], model: RedManifestModel
) -> list[str]:
    base_sha, head = refs
    red_sha = model.red_commit_sha
    if not _is_ancestor(root, base_sha, red_sha) or not _is_ancestor(root, red_sha, head):
        return ["цепочка base_sha -> red_commit_sha -> head нарушена"]
    problems = ["base_sha не совпадает с базой"] if model.base_sha != base_sha else []
    changed = git(root, "diff", "--name-only", red_sha, head, "--", "tests").splitlines()
    if changed:
        problems.append(f"каталог tests/ изменён после red: {', '.join(changed)}")
    if _guarded_file_map(root, red_sha) != _guarded_file_map(root, head):
        problems.append("набор или содержимое conftest/конфигов pytest изменены после red")
    problems += _check_manifest_hashes(root, (red_sha, head), model)
    return problems + _check_pytest_ini(root, red_sha, head)


def _run_probe(tree: Path, targets: tuple[str, ...]) -> _ProbeResult:
    env = git_env()
    env["PYTHONPATH"] = str(tree)
    cmd = [sys.executable, "-c", PROBE_SCRIPT, *targets]
    done = subprocess.run(cmd, cwd=tree, check=False, env=env,  # noqa: S603
                          capture_output=True, text=True, timeout=PYTEST_TIMEOUT)
    line = next((ln for ln in done.stdout.splitlines() if ln.startswith(PROBE_PREFIX)), "")
    fallback = f'{{"rc": {done.returncode or 1}, "items": {{}}, "deselected": []}}'
    return _ProbeResult.model_validate_json(line[len(PROBE_PREFIX):] if line else fallback)


def _check_phase_outcomes(probe: _ProbeResult, nodeids: list[str], expect_pass: bool) -> list[str]:
    bad_phases = [
        n for n in nodeids
        if probe.items[n].wasxfail
        or OUTCOME_SKIPPED in probe.items[n].outcomes.values()
        or probe.items[n].outcomes.get("setup") != OUTCOME_PASSED
        or probe.items[n].outcomes.get("teardown") != OUTCOME_PASSED
        or "call" not in probe.items[n].outcomes
    ]
    if bad_phases:
        return [f"пропуск, сбой setup/teardown или нет call: {', '.join(bad_phases)}"]
    if expect_pass:
        not_passed = [n for n in nodeids if probe.items[n].outcomes["call"] != OUTCOME_PASSED]
        return [f"на head не прошли: {', '.join(not_passed)}"] if not_passed else []
    failed = [n for n in nodeids if probe.items[n].outcomes["call"] == OUTCOME_FAILED]
    return [] if failed else [f"невалидный red-прогон: нет call == failed (rc={probe.rc})"]


def _evaluate_probe(probe: _ProbeResult, nodeids: list[str], expect_pass: bool) -> list[str]:
    if not expect_pass and probe.rc != 1:
        return [f"pytest на базе завершился с кодом {probe.rc} (ожидался код 1)"]
    missing = [n for n in nodeids if n not in probe.items or n in probe.deselected]
    bad_marks = [f"{n} ({','.join(probe.items[n].markers)})"
                 for n in nodeids if n in probe.items and probe.items[n].markers]
    early = (
        [f"отсутствуют или сняты с запуска nodeid: {', '.join(missing)}"] if missing
        else ([f"запрещённые метки на тестах: {', '.join(bad_marks)}"] if bad_marks else [])
    )
    return early or _check_phase_outcomes(probe, nodeids, expect_pass)


def _check_collected_nodeids(root: Path, head: str, model: RedManifestModel) -> list[str]:
    orphan = [n for n in model.nodeids if n.split("::", 1)[0] not in model.test_sha256]
    if orphan:
        return [f"nodeid вне test_sha256: {', '.join(orphan)}"]
    with base_tree(root, head) as tree:
        probe = _run_probe(tree, tuple(model.nodeids))
    if probe.rc != 0:
        return [f"ошибка прогона pytest на head (rc={probe.rc})"]
    return _evaluate_probe(probe, model.nodeids, expect_pass=True)


def verify_red_manifest(
    root: Path,
    refs: tuple[str, str],
    manifest_path: Path,
    emit: Callable[[str], None] = print,
) -> int:
    """Проверяет замок RedManifest между парой (base, head) и red_commit_sha."""
    base, head = refs
    model, err = _load_manifest(manifest_path)
    if model is None:
        emit(f"ОШИБКА RedManifest: {err}")
        return 1
    base_sha = git(root, "rev-parse", base).strip()
    problems = _check_manifest_tree(root, (base_sha, head), model)
    if not problems:
        problems = _check_collected_nodeids(root, head, model)
    for item in problems:
        emit(f"ОШИБКА RedManifest: {item}")
    return 1 if problems else 0


def run_pytest(tree: Path, tests: tuple[str, ...]) -> int:
    """Код pytest на новых тестах поверх кода базы."""
    env = git_env()
    env["PYTHONPATH"] = str(tree)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *tests]
    done = subprocess.run(command, cwd=tree, check=False, env=env,  # noqa: S603
                          capture_output=True, text=True, timeout=PYTEST_TIMEOUT)
    return done.returncode


def _report_red_result(code: int, tests: tuple[str, ...], out: Callable[[str], None]) -> int:
    if code == 0:
        out("ОШИБКА: новые тесты зелёные на старом коде — red-проверка не пройдена.")
        out("Подозрительные тесты (не проверяют новое поведение):")
        for path in tests:
            out(f"  - {path}")
    elif code == 5:
        out("ОШИБКА: pytest не нашёл ни одного теста в изменённых файлах.")
    elif code != 1:
        out(f"ОШИБКА: pytest на базе завершился с кодом {code} (ожидался код 1)")
    return int(code != 1)


def _red_targets(
    found: Changes, manifest_path: Path | None
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    if manifest_path is None:
        return found.tests, found.tests
    model, _ = _load_manifest(manifest_path)
    raw = (*model.test_sha256, *model.conftest_hashes, *model.fixture_hashes) if model else ()
    return tuple(dict.fromkeys(raw)), tuple(model.nodeids) if model else ()


def _verify_base_red(
    tree: Path, targets: tuple[str, ...], manifest_path: Path | None, out: Callable[[str], None]
) -> int:
    if manifest_path is None:
        return _report_red_result(run_pytest(tree, targets), targets, out)
    probe = _run_probe(tree, targets)
    problems = _evaluate_probe(probe, list(targets), expect_pass=False)
    for item in problems:
        out(f"ОШИБКА RedManifest: {item}")
    return 1 if problems else 0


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
    if red_manifest is not None and verify_red_manifest(root, (base, head), red_manifest, out):
        return 1
    found = changes(root, base, head)
    copy_files, run_targets = _red_targets(found, red_manifest)
    if not run_targets or not found.code:
        missing = "тесты" if not found.tests else "код genfacade/ или tools/"
        out(f"пропуск: в PR {kind}: нет изменённых {missing}")
        return 0
    with base_tree(root, base) as tree:
        copy_head_tests(root, head, copy_files, tree)
        if _verify_base_red(tree, run_targets, red_manifest, out):
            return 1
    out(f"red подтверждён: pytest на коде {base} вернул 1, изменённые тесты падают")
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
