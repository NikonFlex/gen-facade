"""Расширения Import Linter для границ we#184: префиксы и отсутствие циклов импортов.

`ForbiddenPrefixes` разворачивает префиксы до проверки прямых и транзитивных импортов.
`AcyclicSiblings` ищет сильно связные компоненты графа импортов (алгоритм Тарьяна): цикл —
это любая компонента больше одного модуля, включая пару встречных рёбер, импорт `TYPE_CHECKING`,
относительный импорт и взаимные ссылки пакета и подпакета. Контракт `layers` проверяет
направление между слоями, этот — циклы внутри слоя и между ними.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

from grimp import ImportGraph
from importlinter.contracts.forbidden import ForbiddenContract
from importlinter.domain import fields
from importlinter.domain.contract import Contract, ContractCheck
from importlinter.domain.imports import ModuleExpression


class ForbiddenPrefixes(ForbiddenContract):
    """Разворачивает префиксы до проверки прямых и транзитивных импортов."""

    type_name = "forbidden_prefixes"
    forbidden_modules = fields.SetField(
        subfield=fields.ModuleExpressionField(), default=frozenset()
    )
    forbidden_prefixes = fields.SetField(subfield=fields.TextField())

    entry_points = fields.SetField(subfield=fields.TextField())

    def check(self, graph: ImportGraph, verbose: bool) -> ContractCheck:
        modules, sources = self.forbidden_modules, self.source_modules
        roots = tuple(f"{source}." for source in sources)
        outside = self.entry_points | self.forbidden_prefixes
        self.source_modules = sources | {
            ModuleExpression(name) for name in graph.modules
            if name.startswith(roots) and name not in outside
            and not name.startswith(tuple(f"{prefix}." for prefix in outside))
        }
        prefixes = tuple(self.forbidden_prefixes)
        self.forbidden_modules = modules | {
            ModuleExpression(name) for name in graph.modules
            if name in prefixes or name.startswith(tuple(f"{p}." for p in prefixes))
        }
        try:
            return super().check(graph, verbose)
        finally:
            self.forbidden_modules = modules
            self.source_modules = sources


def modules_under(graph: ImportGraph, ancestors: tuple[str, ...], depth: int) -> list[str]:
    """Модули под предками, не глубже `depth` сегментов после имени предка."""
    found = []
    for name in graph.modules:
        for ancestor in ancestors:
            if name == ancestor or name.startswith(ancestor + "."):
                rest = name[len(ancestor):].strip(".").split(".")
                if name != ancestor and len(rest) <= depth:
                    found.append(name)
                break
    return found


class _StrongComponents:
    """Обход Тарьяна по прямым импортам: компоненты больше одного модуля — циклы."""

    def __init__(self, graph: ImportGraph, inside: set[str]) -> None:
        self.graph, self.inside = graph, inside
        self.index: dict[str, int] = {}
        self.low: dict[str, int] = {}
        self.stack: list[str] = []
        self.on_stack: set[str] = set()
        self.found: list[list[str]] = []
        self.counter = 0

    def visit(self, node: str) -> None:
        self.index[node] = self.low[node] = self.counter
        self.counter += 1
        self.stack.append(node)
        self.on_stack.add(node)
        for child in sorted(self.graph.find_modules_directly_imported_by(node)):
            if child in self.inside:
                self.step(node, child)
        if self.low[node] == self.index[node]:
            self.found.append(self.pop_component(node))

    def step(self, node: str, child: str) -> None:
        if child not in self.index:
            self.visit(child)
            self.low[node] = min(self.low[node], self.low[child])
        elif child in self.on_stack:
            self.low[node] = min(self.low[node], self.index[child])

    def pop_component(self, node: str) -> list[str]:
        component = []
        while True:
            member = self.stack.pop()
            self.on_stack.discard(member)
            component.append(member)
            if member == node:
                return sorted(component)


def cycles(graph: ImportGraph, modules: list[str]) -> list[list[str]]:
    """Сильно связные компоненты больше одного модуля — циклы; по каждой — путь по алфавиту."""
    search = _StrongComponents(graph, set(modules))
    for name in sorted(search.inside):
        if name not in search.index:
            search.visit(name)
    return sorted(component for component in search.found if len(component) > 1)


class AcyclicSiblings(Contract):
    """Внутри пакета нет циклов импортов: ни в слое, ни между слоями."""

    type_name = "acyclic_siblings"
    ancestors = fields.SetField(subfield=fields.StringField(), default=frozenset({"genfacade"}))
    depth = fields.IntegerField(default=10)

    def check(self, graph: ImportGraph, verbose: bool) -> ContractCheck:
        chosen = modules_under(graph, tuple(sorted(self.ancestors)), self.depth)
        found = cycles(graph, chosen)
        return ContractCheck(kept=not found, metadata={"cycles": found})

    def render_broken_contract(self, check: ContractCheck) -> None:
        from importlinter.application import output

        for component in check.metadata.get("cycles", []):
            output.print_error("Цикл импортов: " + ", ".join(component))


def _run_lint(root: Path, *extra: str) -> tuple[int, str]:
    import os
    import subprocess

    sibling = Path(sys.executable).parent / "lint-imports"
    cmd = [
        str(sibling) if sibling.is_file() else "lint-imports",
        "--cache-dir", str(root / ".ic"), "--no-logo", *extra,
    ]
    env = {**os.environ, "PYTHONPATH": str(root)}
    done = subprocess.run(  # noqa: S603
        cmd, cwd=root, capture_output=True, text=True, check=False, env=env,
    )
    return done.returncode, done.stdout + done.stderr


def _copy_lint_tree(src_root: Path, dest: Path) -> None:
    ignored = shutil.ignore_patterns("__pycache__")
    for name in ("genfacade", "lume", "tools"):
        shutil.copytree(src_root / name, dest / name, ignore=ignored)
    shutil.copy2(src_root / "pyproject.toml", dest)


def _check_plants(root: Path) -> list[str]:
    core = "core-no-viewer-train"
    plants = [
        ("tooling", "genfacade/schema.py", "from tools import script_common"),
        (core, "genfacade/__init__.py", "from genfacade.viewer import app"),
        (core, "genfacade/obj.py", "from genfacade.viewer import app"),
        (core, "genfacade/pipeline.py", "from genfacade.train import tokens"),
        (core, "genfacade/pipeline.py", "from genfacade.metrics import calibrate"),
        (core, "genfacade/config/__init__.py", "from genfacade.datasets.buildingnet import mesh"),
        (core, "genfacade/edit.py", "from genfacade.metrics import measures"),
        ("lume-five-tier-layers", "lume/contracts/__init__.py", "import lume.pipeline"),
        ("genfacade-no-lume", "genfacade/obj.py", "import lume"),
    ]
    bad: list[str] = []
    for contract, name, line in plants:
        target = root / name
        original = target.read_text(encoding="utf-8")
        target.write_text(original + f"\n{line}\n", encoding="utf-8")
        red_code, red_tail = _run_lint(root, "--contract", contract)
        target.write_text(original, encoding="utf-8")
        bad += (
            [] if red_code == 1 and "BROKEN" in red_tail
            else [f"{contract}: ожидался BROKEN по ID, код {red_code}: {red_tail}"]
        )
    return bad


def _check_cycle(root: Path) -> list[str]:
    first, second = root / "genfacade/render/hatch.py", root / "genfacade/render/shapes.py"
    first_before = first.read_text(encoding="utf-8")
    second_before = second.read_text(encoding="utf-8")
    first.write_text(first_before + "\nimport genfacade.render.shapes\n", encoding="utf-8")
    second.write_text(second_before + "\nimport genfacade.render.hatch\n", encoding="utf-8")
    cyc_code, cyc_tail = _run_lint(root, "--contract", "acyclic")
    first.write_text(first_before, encoding="utf-8")
    second.write_text(second_before, encoding="utf-8")
    return (
        [] if cyc_code == 1 and "BROKEN" in cyc_tail
        else [f"acyclic: цикл не поймал (код {cyc_code}): {cyc_tail}"]
    )


def selftest() -> int:
    repo = Path(__file__).resolve().parents[1]
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    from tools.script_common import ROOT, report

    with tempfile.TemporaryDirectory(prefix="genfacade-imports-") as path:
        root = Path(path)
        _copy_lint_tree(ROOT, root)
        code, tail = _run_lint(root)
        bad = [] if code == 0 else [f"чистое дерево красное (код {code}): {tail}"]
        bad += _check_plants(root) + _check_cycle(root)
        again_code, again_tail = _run_lint(root)
        bad += (
            [] if again_code == 0
            else [f"после отката не зелёный (код {again_code}): {again_tail}"]
        )
    return report(bad, "контракты зелёные; каждое подложенное ребро и цикл — красные со своим ID")


if __name__ == "__main__":
    import sys

    sys.exit(selftest() if sys.argv[1:] == ["--selftest"] else 2)
