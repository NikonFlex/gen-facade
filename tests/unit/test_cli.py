"""Точки входа CLI и импорт braille без ручного PYTHONPATH (gf#609)."""

import builtins
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import uvicorn

from genfacade import cli
from genfacade.viewer import app

ROOT = Path(__file__).resolve().parents[2]
CLEAN_ENV = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
BRAILLE_SCRIPT = """
import importlib.abc, sys
root = sys.argv[1]
# У общего venv editable-установка ведёт в соседний checkout.
sys.path.insert(0, root)
import genfacade
sys.path = [p for p in sys.path if p not in ("", root)]
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname == "braille" and root not in sys.path:
            raise ModuleNotFoundError("No module named 'braille'")
        return None
sys.meta_path.insert(0, Block())
from genfacade.viewer.app import braille
print(braille.__file__)
"""


def _run(*args: str, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 — свой интерпретатор и фиксированные аргументы
        [sys.executable, *args], cwd=cwd, capture_output=True, text=True,
        check=False, env=CLEAN_ENV,
    )


@pytest.mark.parametrize("module", ["genfacade.cli", "genfacade"])
def test_module_entrypoint_runs_main(module: str) -> None:
    done = _run("-m", module, "serve", "--help")
    assert done.returncode == 0
    assert "usage: genfacade serve" in done.stdout
    assert "--host HOST" in done.stdout


def test_text_help_is_bilingual() -> None:
    done = _run("-m", "genfacade.cli", "run", "--help")
    assert done.returncode == 0
    assert "RU/EN" in done.stdout and "на русском или английском" in done.stdout


@pytest.mark.parametrize(
    ("argv", "host", "port"),
    [
        (["serve", "--host", "localhost", "--port", "8019"], "localhost", 8019),
        (["serve"], "127.0.0.1", 8000),
    ],
)
def test_serve_passes_host_and_port_to_uvicorn(
    monkeypatch: pytest.MonkeyPatch, argv: list[str], host: str, port: int,
) -> None:
    cfg = SimpleNamespace(viewer=SimpleNamespace(server=SimpleNamespace(host="127.0.0.1",
                                                                      port=8000)))
    created = object()
    seen: dict[str, object] = {}
    monkeypatch.setattr(cli.config, "load", lambda *args: cfg)
    monkeypatch.setattr(app, "create_app", lambda *args, **kwargs: created)
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: seen.update(app=app, **kwargs))
    cli.serve(cli._parser().parse_args(argv))
    assert seen == {"app": created, "host": host, "port": port}


@pytest.mark.slow
def test_braille_imports_without_pythonpath(tmp_path: Path) -> None:
    done = _run("-c", BRAILLE_SCRIPT, str(ROOT), cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    assert str(ROOT / "braille") in done.stdout


def test_load_braille_falls_back_after_module_not_found(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__
    failed: list[str] = []

    def fake_import(name: str, *args, **kwargs):
        if name == "braille" and not failed:
            failed.append(name)
            raise ModuleNotFoundError("No module named 'braille'")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    monkeypatch.setattr(sys, "path", list(sys.path))
    assert app._load_braille().__name__ == "braille"
    assert failed == ["braille"]
    assert sys.path[0] == str(ROOT)
