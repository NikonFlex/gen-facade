"""Проверка строгой генерации типов CLI-контракта и чистого ty check (gf#944)."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_cli_spec_generates_strict_typed_dicts_and_clean_ty() -> None:
    """generated/cli_spec.py использует TypedDict без Any/type: ignore, ty check зелёный."""
    from research_memory import codegen

    assert codegen.check_generated() == []
    cli_spec_path = ROOT / "research_memory" / "generated" / "cli_spec.py"
    source = cli_spec_path.read_text(encoding="utf-8")
    assert "Any" not in source
    assert "type: ignore" not in source

    tree = ast.parse(source)
    class_names = {n.name for n in tree.body if isinstance(n, ast.ClassDef)}
    assert {"CliArgDict", "CliCommandDict"} <= class_names

    ann_names = {
        n.target.id
        for n in tree.body
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
    }
    assert "CLI_COMMANDS" in ann_names

    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "ty", "check", "--python", sys.prefix, "research_memory/"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
