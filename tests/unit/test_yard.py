"""evaluation — Сравнение участков на одном доме, gf#841."""

import shutil
import subprocess
from pathlib import Path


def test_yard_matrix():
    node = shutil.which("node")
    assert node
    tests = sorted(Path(__file__).parents[1].glob("yard-*.test.mjs"))
    subprocess.run(  # noqa: S603 — локальные тесты из репозитория без shell
        [node, "--test", "tests/synthetic-yard.test.mjs", *tests],
        cwd=Path(__file__).resolve().parents[2],
        check=True,
    )
