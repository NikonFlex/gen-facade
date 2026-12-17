"""gf#724 — веб-опрос этапа 4 только на синтетике."""

import json

import pytest
from fastapi.testclient import TestClient

from genfacade.metrics import human_study
from genfacade.viewer import panel_demo, web_panel

ANSWER = dict(left_good=False, right_good=False, choice=human_study.Choice.TIE)


@pytest.fixture
def study(tmp_path):
    panel_demo.build(tmp_path, 9)
    return web_panel.Study(tmp_path)


def participant(study, slot=0):
    return TestClient(web_panel.create_app(study), headers={"X-Panel-Key": study.keys[slot]})


@pytest.mark.parametrize("size", [12, 24])
def test_sizes(tmp_path, size):
    panel_demo.build(tmp_path, size)
    study = web_panel.Study(tmp_path)
    assert len(set(study.keys)) == size
    assert len(study.schedule[size - 1]) == 54
    assert participant(study, size - 1).get("/current").json()["index"] == 0


def test_private(study):
    client = participant(study)
    assert client.get("/").status_code == 200
    for url in ("/docs", "/openapi.json", "/manifest.json", "/votes", "/api/study/next"):
        assert client.get(url).status_code == 404
    assert client.get("/current", headers={"X-Panel-Key": "0"}).status_code == 404
    page = client.get("/current").json()
    assert set(page) == {"stage", "index", "block", "total", "task", "plan", "left", "right"}
    assert page["task"] and page["left"] != page["right"]
    for field in ("plan", "left", "right"):
        assert page[field].startswith("data:image/png;base64,")
    for body in ({}, dict(ANSWER, left_good=1), dict(ANSWER, choice="x"), dict(ANSWER, slot=1)):
        assert client.post("/answer/0", json=body).status_code == 422
    assert client.post("/answer/1", json=ANSWER).status_code == 409
    assert client.post("/resume").status_code == 409
    assert client.get("/current").json() == page


@pytest.mark.slow
def test_complete(study, tmp_path):
    client = participant(study)
    views = []
    for i, show in enumerate(study.schedule[0]):
        if i == 27:
            client = participant(web_panel.Study(tmp_path))
            assert "left" not in client.get("/current").json()
            assert client.post("/answer/27", json=ANSWER).status_code == 409
            assert client.post("/resume").is_success
        page = client.get("/current").json()
        assert page["index"] == i
        views.append(page)
        if show.original is not None:
            original = views[show.original]
            assert (page["left"], page["right"]) == (original["right"], original["left"])
        choice = show.anchor if show.kind is human_study.PairKind.ATTENTION else ANSWER["choice"]
        assert client.post(f"/answer/{i}", json=dict(ANSWER, choice=choice)).is_success
        assert client.post(f"/answer/{i}", json=ANSWER).status_code == 409
    assert client.get("/current").json()["index"] == 54
    assert participant(study, 1).get("/current").json()["index"] == 0
    report = study.analyze(iterations=2)
    assert report["accepted"] == 1
    assert report["quality"][0]["repeat_agreement"] == 1
    json.dumps(report, allow_nan=False)


def test_failed_write(study, monkeypatch):
    client = participant(study)
    with monkeypatch.context() as patch:
        def fail(*args):
            raise OSError("private")
        patch.setattr(type(study.root), "replace", fail)
        response = client.post("/answer/0", json=ANSWER)
        assert response.status_code == 503 and "private" not in response.text
    assert client.get("/current").json()["index"] == 0
    assert client.post("/answer/0", json=ANSWER).is_success


def test_changed_material(study, tmp_path):
    path = tmp_path / "manifest.json"
    material = json.loads(path.read_text())
    card = material["controls"][0]
    card["task"] += "!"
    path.write_text(json.dumps(material))
    with pytest.raises(ValueError, match="изменились"):
        web_panel.Study(tmp_path)
    card["sheets"]["broken"] = card["plan"]
    path.write_text(json.dumps(material))
    with pytest.raises(ValueError, match="Разные размеры"):
        web_panel.Study(tmp_path)


def test_corrupt_progress_is_not_reset(study, tmp_path):
    path = tmp_path / "slot-0.json"
    path.write_text('{"index":1}')
    client = participant(study)
    assert client.get("/current").status_code == 503
    assert client.post("/answer/1", json=ANSWER).status_code == 503
    assert json.loads(path.read_text()) == {"index": 1}


def test_cli(tmp_path, monkeypatch, capsys):
    root = tmp_path / "example"
    arguments = ["web_panel", str(root)]
    monkeypatch.setattr(web_panel.uvicorn, "run", lambda *args, **kwargs: None)
    monkeypatch.setattr("sys.argv", [*arguments, "--demo", "9"])
    web_panel.main()
    urls = capsys.readouterr().out.splitlines()
    assert len(urls) == 9
    assert len({line.split("/#")[1] for line in urls}) == 9
    monkeypatch.setattr("sys.argv", [*arguments, "--analyze", "--iterations", "2"])
    web_panel.main()
    assert json.loads(capsys.readouterr().out)["accepted"] == 0
