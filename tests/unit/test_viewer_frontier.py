"""Метрики шага 4 доступны из отдельного снимка без журналов вызовов."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.viewer import lab_metrics


def test_frontier_snapshot(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "data/metrics/frontier"
    root.mkdir(parents=True)
    (root.parent / "calls.sqlite").write_bytes(b"private")
    app = FastAPI()
    lab_metrics.register(app, config.load())
    client = TestClient(app)
    prefix = "/static/lab/frontier/"
    for name in ("frontier.json", "requests.bin", "frontier.bin"):
        (root / name).write_bytes(name.encode())
        assert client.get(prefix + name).content == name.encode()
    assert client.get(prefix + "calls.sqlite").status_code == 404
    assert client.get(prefix + "%2e%2e/calls.sqlite").status_code == 404


def test_frontier_preserves_request():
    from tools import export_frontier_lab

    row = {"id": "ffh-american"}
    condition = "<house> mode:blind type:cottage 2 61 61 15 137 roof:gable\n<side> 197"
    prompts = {"blind-ffh-american-p1-r1": f"Пример\nУсловие:\n{condition}\nОтвет:"}
    export_frontier_lab.attach_house(row, "blind", prompts, 0.05)
    assert row["parts"][0]["condition"] == condition
    assert "Окна скрыты" in row["parts"][0]["text"]
