"""Правила кода из AGENTS.md. Исходники инструментов не импортируем."""

import ast
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FOLDERS = ("genfacade", "tests", "tools")
FILES = [path for folder in FOLDERS for path in sorted((ROOT / folder).rglob("*.py"))]
# В тестах строки допустимы при проверке JSON. Ищем там только переименования импортов.
CHECKED = (ast.Import, ast.ImportFrom, ast.Subscript, ast.Compare)


def _strings(node: ast.AST) -> list[str]:
    items = node.elts if isinstance(node, ast.Tuple | ast.List | ast.Set) else [node]
    return [i.value for i in items if isinstance(i, ast.Constant) and isinstance(i.value, str)]


def _name(node: ast.AST) -> str:
    return getattr(node, "id", getattr(node, "attr", ""))


def _enum_values(tree: ast.Module) -> set[str]:
    values = set()
    for cls in tree.body:
        if not isinstance(cls, ast.ClassDef) or not any(_name(b) == "StrEnum" for b in cls.bases):
            continue
        for field in cls.body:
            if isinstance(field, ast.Assign | ast.AnnAssign) and field.value:
                values.update(_strings(field.value))
                if isinstance(field.value, ast.Call) and _name(field.value.func) == "auto":
                    names = field.targets if isinstance(field, ast.Assign) else [field.target]
                    values.update(_name(n).lower() for n in names)
    return values


@pytest.fixture(scope="session")
def enum_values():
    values = set()
    for path in FILES:
        source = path.read_text()
        if "StrEnum" in source:
            values.update(_enum_values(ast.parse(source)))
    return values


def _violations(node, values):
    if isinstance(node, ast.Import | ast.ImportFrom):
        for name in node.names:
            if name.asname:
                yield f"{name.name} as {name.asname}"
    elif isinstance(node, ast.Subscript) and _name(node.value) == "Literal":
        if strings := _strings(node.slice):
            yield f"Literal{strings}"
    elif isinstance(node, ast.Compare):
        for side in [node.left, *node.comparators]:
            for text in _strings(side):
                if text in values:
                    yield f"сравнение со строкой {text!r}"


def _check(path, values):
    relative = path.relative_to(ROOT)
    source = path.read_text()
    tests = relative.parts[0] == "tests"
    if tests and not re.search(r"\bas\b", source):
        return
    core = relative.parts[0] == "genfacade" and relative.parts[1] not in {
        "viewer", "datasets", "train", "metrics", "cli.py"}
    kinds = (ast.Import, ast.ImportFrom) if tests else CHECKED
    for node in ast.walk(ast.parse(source)):
        if core and isinstance(node, ast.Attribute) and node.attr == "viewer":
            yield f"{relative}:{node.lineno} — зависимость ядра от настроек смотрелки"
        if not isinstance(node, kinds):
            continue
        for reason in _violations(node, values):
            yield f"{relative}:{node.lineno} — {reason}"


@pytest.mark.parametrize("path", FILES, ids=lambda path: str(path.relative_to(ROOT)))
def test_code_rules(path, enum_values):
    found = list(_check(path, enum_values))
    assert not found, "\n".join(found)


def test_rules_reject_alias_literal_and_external_enum():
    tree = ast.parse("""
import math as m
class Example(StrEnum):
    VALUE = 'example'
x: Literal['a', 'b']
if x == 'example':
    pass
""")
    values = _enum_values(tree)
    assert {node.lineno for node in ast.walk(tree) if list(_violations(node, values))} == {2, 5, 6}
