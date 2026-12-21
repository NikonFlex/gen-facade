"""gf#853. Проверка автономного отбора в исследовательской студии."""

import shutil
import subprocess
from pathlib import Path


def test_rank_projects_on_common_pool():
    root = Path(__file__).resolve().parents[2]
    node = shutil.which("node")
    assert node, "Для проверки студии требуется Node.js"
    subprocess.run([node, "--test", "tests/rank31.test.mjs"], cwd=root, check=True)  # noqa: S603
