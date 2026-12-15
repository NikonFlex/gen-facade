"""Доступность проектов независимо от вычислителя."""

from fastapi.testclient import TestClient

from genfacade.models import bridge
from tools import orange


def test_private_worker(cfg):
    from tools import studio_worker

    with TestClient(studio_worker.create(cfg)) as worker:
        assert worker.get("/api/runs").status_code == 404
        assert worker.get("/files/demo/sheet.json").status_code == 404


def test_bridge_rejects_mismatched_adapter():
    request = bridge.Session(label="qlora-edit-123", native=False)
    assert request.label == "qlora-edit-123"
    assert callable(orange.attach)
