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


LOCAL = "<local>"
TRACKED_PREFIXES = frozenset({RNG_MODULE, "numpy", "os", "time", "datetime"})


def _lookup(name: str, scopes: list[dict[str, str]]) -> tuple[bool, str | None]:
    for scope in reversed(scopes):
        if name in scope:
            val = scope[name]
            return True, None if val == LOCAL else val
    return False, None


def _resolve_expr(node: ast.AST, scopes: list[dict[str, str]]) -> str | None:
    raw = _expr_path(node)
    if not raw:
        return None
    head, *rest = raw.split(".")
    found, resolved = _lookup(head, scopes)
    if not found:
        return raw
    if resolved is None:
        return None
    return ".".join([resolved, *rest])


def _param_names(args: ast.arguments) -> list[str]:
    items = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    items.extend(extra for extra in (args.vararg, args.kwarg) if extra is not None)
    return [arg.arg for arg in items]


def _target_names(target: ast.AST) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, ast.Tuple | ast.List):
        return [name for elt in target.elts for name in _target_names(elt)]
    return []


def _matches_target(target: str | None, prefixes: frozenset[str]) -> bool:
    return target is not None and any(target == p or target.startswith(p + ".") for p in prefixes)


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


def _hits_targets(node: ast.AST, scopes: list[dict[str, str]], targets: frozenset[str]) -> bool:
    if any(_matches_target(name, targets) for name in _imported_targets(node)):
        return True
    return isinstance(node, ast.Attribute) and _matches_target(_resolve_expr(node, scopes), targets)


def _is_global_random(node: ast.AST, rel: str, scopes: list[dict[str, str]]) -> bool:
    return rel not in RNG_ALLOWED_FILES and _hits_targets(node, scopes, RNG_TARGETS)


def _is_wall_clock(node: ast.AST, rel: str, scopes: list[dict[str, str]]) -> bool:
    top = rel.split("/", 1)[0]
    if rel in CLOCK_ALLOWED_FILES or top in CLOCK_ALLOWED_DIRS:
        return False
    return isinstance(node, ast.Call) and _resolve_expr(node.func, scopes) in WALL_CLOCK_CALLS


def _is_raw_env(node: ast.AST, rel: str, scopes: list[dict[str, str]]) -> bool:
    return rel not in ENV_ALLOWED_FILES and _hits_targets(node, scopes, ENV_TARGETS)


def _binding_value(rhs: str | None) -> str:
    return rhs if _matches_target(rhs, TRACKED_PREFIXES) and rhs is not None else LOCAL


class _ScopeGuard(ast.NodeVisitor):
    """Последовательный AST-обход со стеком лексических областей видимости."""

    def __init__(self, path: Path, rel: str) -> None:
        self.path = path
        self.rel = rel
        self.top = rel.split("/", 1)[0]
        self.scopes: list[dict[str, str]] = [{}]
        self.found: list[GuardViolation] = []
        self.checks: tuple[tuple[str, Callable[[ast.AST], bool], str], ...] = (
            ("LUME_RAW_GET", lambda n: _is_raw_get(n, rel, self.top), "вызов .get() вне декодера"),
            (
                "LUME_GLOBAL_RANDOM",
                lambda n: _is_global_random(n, rel, self.scopes),
                "глобальный random",
            ),
            ("LUME_WALL_CLOCK", lambda n: _is_wall_clock(n, rel, self.scopes), "системные часы"),
            ("LUME_RAW_ENV", lambda n: _is_raw_env(n, rel, self.scopes), "os.environ/os.getenv"),
        )

    def _check(self, node: ast.AST) -> None:
        line = int(getattr(node, "lineno", 1))
        for code, predicate, msg in self.checks:
            if predicate(node):
                self.found.append(GuardViolation(code, self.path, line, msg))

    def _bind_local(self, target: ast.AST, value: str = LOCAL) -> None:
        for name in _target_names(target):
            self.scopes[-1][name] = value

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        for item in (*node.decorator_list, *node.args.defaults):
            self.visit(item)
        for default in node.args.kw_defaults:
            if default is not None:
                self.visit(default)
        self.scopes.append({name: LOCAL for name in _param_names(node.args)})
        for stmt in node.body:
            self.visit(stmt)
        self.scopes.pop()

    def generic_visit(self, node: ast.AST) -> None:
        self._check(node)
        super().generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        self._check(node)
        for alias in node.names:
            local = alias.asname or alias.name.split(".", 1)[0]
            self.scopes[-1][local] = alias.name if alias.asname else local

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        self._check(node)
        if node.module:
            for alias in node.names:
                self.scopes[-1][alias.asname or alias.name] = f"{node.module}.{alias.name}"

    def visit_Assign(self, node: ast.Assign) -> None:
        self.visit(node.value)
        val = _binding_value(_resolve_expr(node.value, self.scopes))
        for tgt in node.targets:
            self._bind_local(tgt, val)

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        val = LOCAL
        if node.value is not None:
            self.visit(node.value)
            val = _binding_value(_resolve_expr(node.value, self.scopes))
        self._bind_local(node.target, val)

    def visit_For(self, node: ast.For | ast.AsyncFor) -> None:
        self.visit(node.iter)
        self._bind_local(node.target)
        for stmt in (*node.body, *node.orelse):
            self.visit(stmt)

    visit_AsyncFor = visit_For

    def visit_With(self, node: ast.With | ast.AsyncWith) -> None:
        for item in node.items:
            self.visit(item.context_expr)
            if item.optional_vars is not None:
                self._bind_local(item.optional_vars)
        for stmt in node.body:
            self.visit(stmt)

    visit_AsyncWith = visit_With

    def visit_NamedExpr(self, node: ast.NamedExpr) -> None:
        self.visit(node.value)
        self._bind_local(node.target, _binding_value(_resolve_expr(node.value, self.scopes)))

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_func(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_func(node)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        for item in node.args.defaults:
            self.visit(item)
        self.scopes.append({name: LOCAL for name in _param_names(node.args)})
        self.visit(node.body)
        self.scopes.pop()

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        for item in (*node.decorator_list, *node.bases):
            self.visit(item)
        for kw in node.keywords:
            self.visit(kw.value)
        self.scopes.append({})
        for stmt in node.body:
            self.visit(stmt)
        self.scopes.pop()


def _scan_ast(path: Path, rel: str, source: str) -> list[GuardViolation]:
    guard = _ScopeGuard(path, rel)
    guard.visit(ast.parse(source, filename=str(path)))
    return guard.found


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


SCOPE_SELFTEST_SOURCE = (
    "import time\n"
    "async def a(x=1, *args, k=2, **kw):\n"
    "    y: int = 1\n"
    "    (u, v) = (1, 2)\n"
    "    x.attr = 1\n"
    "    for i in [1]:\n        pass\n"
    "    with ctx() as c:\n        pass\n"
    "    if (w := 1):\n        pass\n"
    "    fn = lambda z=1: z\n"
    "    class C(object, x=1):\n        pass\n"
    "    return time.time(), (x, args, k, kw, y, u, v, i, c, w, fn, C)\n"
)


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
        _write(root, "domain/scopes.py", SCOPE_SELFTEST_SOURCE)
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
