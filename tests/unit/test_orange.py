"""Доступность проектов независимо от вычислителя."""

import pytest
from fastapi.testclient import TestClient

from genfacade.models import bridge, step1_lora
from genfacade.models.step1_schema import Step1Response
from genfacade.models.stub import ModelError
from tools import studio_worker


def test_private_worker(cfg):
    with TestClient(studio_worker.create(cfg)) as worker:
        assert worker.get("/api/runs").status_code == 404
        assert worker.get("/files/demo/sheet.json").status_code == 404
        session = worker.get("/status").json()
        session["label"] = "other"
        body = dict(session=session, prompt="дом", state=None)
        assert worker.post("/text", json=body).status_code == 503


def test_bridge_rejects_mismatched_protocol(monkeypatch):
    monkeypatch.setattr(bridge, "call", lambda path: dict(protocol=2, label="a", native=True))
    with pytest.raises(ModelError):
        bridge.connect()


def test_remote_text(monkeypatch, cfg):
    session = bridge.Session(label="qlora-edit-123", native=True)
    predictor = step1_lora.Step1Predictor()
    assert not predictor.has_adapter()
    def answer(path, body):
        assert path == "/text" and body["session"] == session.model_dump()
        assert body["prompt"] == "шале"
        return {"patch": {"style": "chalet"}}
    monkeypatch.setattr(bridge, "call", answer)
    handle = bridge.current.set(session)
    try:
        assert predictor.has_adapter()
        assert predictor.infer_only("шале", None).patch.style == "chalet"
        assert isinstance(predictor.predict("шале", None, cfg), Step1Response)
    finally:
        bridge.current.reset(handle)
    assert not predictor.has_adapter()


@pytest.mark.parametrize("status,payload", [
    (200, b"[]"), (422, b'{"detail":{"code":"model_no_answer","detail":"bad"}}'),
    (503, b""), (200, b'{"native":true}'), (200, b"not-json"),
])
def test_bad_worker(monkeypatch, status, payload):
    from io import BytesIO

    response = BytesIO(payload)
    response.status = status
    connection = bridge.HTTPConnection("127.0.0.1")
    monkeypatch.setattr(bridge, "HTTPConnection", lambda *args, **kw: connection)
    monkeypatch.setattr(connection, "request", lambda *args: None)
    monkeypatch.setattr(connection, "getresponse", lambda: response)
    with pytest.raises(ModelError):
        bridge.connect()


def test_worker_answer(monkeypatch, cfg):
    from genfacade.models import stub

    class Predictor:
        def has_adapter(self):
            return True

        def predict(self, prompt, state, cfg):
            assert state is None
            return Step1Response.model_validate({"patch": {"style": "chalet"}})

        def infer_only(self, prompt, state):
            raise ModelError(stub.Refusal.MODEL_NO_ANSWER, "отказ")

    monkeypatch.setattr(step1_lora, "predictor_from_env", Predictor)
    for native in (False, True):
        monkeypatch.setenv("GENFACADE_QWEN_ONLY", str(int(native)))
        with TestClient(studio_worker.create(cfg)) as worker:
            session = worker.get("/status").json()
            body = dict(session=session, prompt="шале", state=None)
            result = worker.post("/text", json=body)
            if native:
                assert result.status_code == 422
                assert result.json()["detail"]["code"] == "model_no_answer"
            else:
                assert result.json()["patch"]["style"] == "chalet"
