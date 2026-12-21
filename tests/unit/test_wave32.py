"""gf#854 · Свойства синтетики и отбор по силуэту."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_synthetic_wave():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed to exercise the research studio")
    subprocess.run(  # noqa: S603 — fixed test file
        [node, "--test", "tests/wave32.test.mjs"],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
