"""gf#854 · Единицы группы и парное сравнение ритмов."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_window_grammar():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed to exercise the research studio")
    subprocess.run(  # noqa: S603 — fixed test file
        [node, "--test", "tests/grammar32.test.mjs"],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
