"""gf#854 · Оси и симметрия всего фасада."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_facade_control():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node.js is needed to exercise the research studio")
    subprocess.run(  # noqa: S603 — fixed test file
        [node, "--test", "tests/facade32.test.mjs"],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
