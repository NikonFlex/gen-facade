import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from tools.hybrid.gf861.v2 import teacher


def test_read_isolation():
    file = Path("tools/hybrid/gf861/v2/teacher.py").resolve()
    with tempfile.TemporaryDirectory() as folder:
        result = subprocess.run(  # noqa: S603 - fixed executable, no shell
            [sys.executable, "-c", f"open({str(file)!r}).read()"],
            cwd=folder,
            capture_output=True,
            preexec_fn=teacher.confine,
        )
    assert result.returncode and b"Permission denied" in result.stderr


def test_no_credentials_or_context(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    env = teacher.environment()
    assert "OPENAI_API_KEY" not in env and "PWD" not in env
    assert env["HOME"] == os.environ["HOME"]


def test_only_clean_teacher_answers():
    msg = '{"type":"item.completed","item":{"type":"agent_message","text":"[]"}}'
    end = '{"type":"turn.completed","usage":{}}'
    assert teacher.extract(msg + "\n" + end)["text"] == "[]"
    with pytest.raises(ValueError):
        teacher.extract('{"type":"item.started","item":{"type":"command_execution"}}' + "\n" + msg)
