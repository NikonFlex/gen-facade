#!/usr/bin/env python3
"""Быстрые AST- и токен-сторожа архитектурных инвариантов LUME-2.

    python3 tools/lume_ast_guards.py [--root DIR]
    python3 tools/lume_ast_guards.py --selftest
"""

from __future__ import annotations

import argparse
import ast
import io
import sys
import tempfile
import tokenize
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

if not __package__:
    sys.path.append(str(Path(__file__).resolve().parents[1]))  # pragma: no cover
from tools.script_common import ROOT, print_problems, report  # noqa: E402

DOMAIN_TERMS: tuple[str, ...] = tuple(
    "facade window door roof plinth cornice attic gable shutter chimney".split()
)
LEGACY_NAME = "genfacade"
RNG_MODULE = "random"
RNG_TARGETS = frozenset({RNG_MODULE, "numpy.random"})
ENV_TARGETS = frozenset({"os.environ", "os.getenv"})
GET_ALLOWED_DIRS = frozenset({"ingest"})
GET_ALLOWED_FILES = frozenset({"config_loader.py"})
ENV_ALLOWED_FILES = frozenset({"config_loader.py"})
RNG_ALLOWED_FILES = frozenset({"contracts/rng.py", "adapters/rng.py"})
CLOCK_ALLOWED_FILES = frozenset({"cli.py"})
CLOCK_ALLOWED_DIRS = frozenset({"studio"})
WALL_CLOCK_CALLS = frozenset({
    "datetime.datetime.now",
    "datetime.datetime.utcnow",
    "datetime.date.today",
    "time.time",
})
TEXT_TOKENS = frozenset({
    tokenize.NAME,
    tokenize.STRING,
    tokenize.COMMENT,
    getattr(tokenize, "FSTRING_MIDDLE", tokenize.STRING),
})


@dataclass(frozen=True)
class GuardViolation:
    code: str
    path: Path
    line: int
    message: str


def _rel_str(root: Path, path: Path) -> str:
    return path.relative_to(root).as_posix()


def _expr_path(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute) and (base := _expr_path(node.value)):
        return f"{base}.{node.attr}"
    return None


def _resolve_expr(node: ast.AST, binds: dict[str, str]) -> str | None:
    raw = _expr_path(node)
    if not raw:
        return None
    head, *rest = raw.split(".")
    return ".".join([binds[head], *rest]) if head in binds else raw


def _matches_target(target: str | None, prefixes: frozenset[str]) -> bool:
    return target is not None and any(target == p or target.startswith(p + ".") for p in prefixes)


def _collect_bindings(tree: ast.AST) -> dict[str, str]:
    binds: dict[str, str] = {}
    nodes = list(ast.walk(tree))
    for node in nodes:
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".", 1)[0]
                binds[local] = alias.name if alias.asname else local
        elif isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                binds[alias.asname or alias.name] = f"{node.module}.{alias.name}"
    for node in nodes:
        if isinstance(node, ast.Assign):
            rhs = _resolve_expr(node.value, binds)
            for tgt in node.targets:
                if rhs and isinstance(tgt, ast.Name):
                    binds[tgt.id] = rhs
    return binds


def _imported_targets(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom) and node.module:
        return [f"{node.module}.{alias.name}" for alias in node.names]
    return []


def _is_raw_get(node: ast.AST, rel: str, top: str) -> bool:
    if top in GET_ALLOWED_DIRS or rel in GET_ALLOWED_FILES:
        return False
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and (
        node.func.attr == "get"
    )


def _hits_targets(node: ast.AST, binds: dict[str, str], targets: frozenset[str]) -> bool:
    if any(_matches_target(name, targets) for name in _imported_targets(node)):
        return True
    return isinstance(node, ast.Attribute) and _matches_target(_resolve_expr(node, binds), targets)


def _is_global_random(node: ast.AST, rel: str, binds: dict[str, str]) -> bool:
    return rel not in RNG_ALLOWED_FILES and _hits_targets(node, binds, RNG_TARGETS)


def _is_wall_clock(node: ast.AST, rel: str, binds: dict[str, str]) -> bool:
    top = rel.split("/", 1)[0]
    if rel in CLOCK_ALLOWED_FILES or top in CLOCK_ALLOWED_DIRS:
        return False
    return isinstance(node, ast.Call) and _resolve_expr(node.func, binds) in WALL_CLOCK_CALLS


def _is_raw_env(node: ast.AST, rel: str, binds: dict[str, str]) -> bool:
    return rel not in ENV_ALLOWED_FILES and _hits_targets(node, binds, ENV_TARGETS)


def _scan_ast(path: Path, rel: str, source: str) -> list[GuardViolation]:
    tree = ast.parse(source, filename=str(path))
    top = rel.split("/", 1)[0]
    binds = _collect_bindings(tree)
    found: list[GuardViolation] = []
    checks: tuple[tuple[str, Callable[[ast.AST], bool], str], ...] = (
        ("LUME_RAW_GET", lambda n: _is_raw_get(n, rel, top), "запрещён вызов .get() вне декодера"),
        ("LUME_GLOBAL_RANDOM", lambda n: _is_global_random(n, rel, binds), "глобальный random"),
        ("LUME_WALL_CLOCK", lambda n: _is_wall_clock(n, rel, binds), "запрещены системные часы"),
        ("LUME_RAW_ENV", lambda n: _is_raw_env(n, rel, binds), "запрещён os.environ/os.getenv"),
    )
    for node in ast.walk(tree):
        line = int(getattr(node, "lineno", 1))
        for code, predicate, msg in checks:
            if predicate(node):
                found.append(GuardViolation(code, path, line, msg))
    return found


def _scan_tokens(path: Path, rel: str, source: str) -> list[GuardViolation]:
    in_inference = rel.split("/", 1)[0] == "inference"
    found: list[GuardViolation] = []
    reader = io.StringIO(source).readline
    for tok in tokenize.generate_tokens(reader):
        if tok.type not in TEXT_TOKENS:
            continue
        low = tok.string.lower()
        line = tok.start[0]
        if LEGACY_NAME in low:
            found.append(GuardViolation("LUME_LEGACY_IMPORT", path, line, "упоминание genfacade"))
        if in_inference:
            for term in DOMAIN_TERMS:
                if term in low:
                    msg = f"доменный термин {term!r} в inference/"
                    found.append(GuardViolation("LUME_INFERENCE_DOMAIN_LEAK", path, line, msg))
    return found


def _scan_file(root: Path, path: Path) -> list[GuardViolation]:
    rel = _rel_str(root, path)
    source = path.read_text(encoding="utf-8")
    try:
        return _scan_ast(path, rel, source) + _scan_tokens(path, rel, source)
    except (SyntaxError, tokenize.TokenError) as exc:
        lineno = int(getattr(exc, "lineno", None) or 1)
        return [GuardViolation("LUME_SYNTAX_ERROR", path, max(1, lineno), str(exc))]


def scan_root(root: Path) -> list[GuardViolation]:
    violations: list[GuardViolation] = []
    for path in sorted(root.rglob("*.py")):
        violations.extend(_scan_file(root, path))
    return violations


def _write(base: Path, rel: str, text: str) -> None:
    target = base / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def selftest() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "lume"
        _write(root, "config_loader.py", 'import os\nP = os.environ.get("PORT", "80")\n')
        _write(root, "ingest/decode.py", 'def dec(r):\n    return r.get("x", 0)\n')
        _write(root, "inference/dp.py", "def solve(xs):\n    return sum(xs)\n")
        bad = ["чистый мини-пакет дал нарушения"] if scan_root(root) else []
        _write(root, "domain/bad.py", 'import random\nX = raw.get("k")\n')
        _write(root, "domain/env.py", 'import os\nV = os.getenv("X")\n')
        _write(root, "domain/env2.py", 'from os import getenv\nW = getenv("Y")\n')
        _write(root, "domain/clk.py", "import time\nT = time.time()\n")
        _write(root, "domain/old.py", "import genfacade\n")
        _write(root, "inference/leak.py", "def count_window():\n    return 0\n")
        codes = {item.code for item in scan_root(root)}
        expected = {
            "LUME_RAW_GET",
            "LUME_GLOBAL_RANDOM",
            "LUME_WALL_CLOCK",
            "LUME_RAW_ENV",
            "LUME_LEGACY_IMPORT",
            "LUME_INFERENCE_DOMAIN_LEAK",
        }
        missing = sorted(expected - codes)
        bad.extend(f"пропущено правило: {code}" for code in missing)
    return report(bad, "все 6 инвариантов LUME-2 проверены")


def main(argv: Sequence[str] | None = None) -> int:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, help="каталог для проверки")
    cli.add_argument("--selftest", action="store_true", help="самопроверка")
    opts = cli.parse_args(argv)
    if opts.selftest:
        return selftest()
    target = opts.root if opts.root is not None else ROOT / "lume"
    lines = [f"{v.path}:{v.line} [{v.code}] {v.message}" for v in scan_root(target)]
    return print_problems(lines, "lume_ast_guards: нарушений нет")


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
