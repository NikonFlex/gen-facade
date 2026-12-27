"""Сквозные маршруты живой студии."""

import runpy
import sys
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from lume import studio


def _live(tmp_path, profiles=(1, 8)):
    return TestClient(studio.create_live_app(tmp_path / "live.db", profiles))


def test_studio_empty_navigation(tmp_path):
    client = TestClient(studio.create_app(tmp_path / "empty.db"))
    assert client.request("GET", "/", follow_redirects=False).headers["location"] == "/studio"
    assert "Создать" in client.request("GET", "/gallery").text
    assert client.request("GET", "/artifacts/1/mesh.glb").status_code == 404


@pytest.mark.slow
def test_studio_full_gallery_24(tmp_path):
    full = _live(tmp_path, tuple(range(1, 25)))
    assert full.request("GET", "/studio").text.count("data-profile=") == 24


def test_studio_gallery(tmp_path):
    live = _live(tmp_path)
    gallery = live.request("GET", "/studio").text
    assert gallery.count("data-profile=") == 2
    assert "mesh.glb" not in gallery
    for light in ("day", "evening", "night"):
        body = live.request("GET", f"/studio?house=8&lighting={light}").text
        for token in (
            "Паспорт элемента",
            "Float32Array",
            "COLOR_0",
            "Сброс вида",
            "Участок и деревья",
            "site_plan.svg",
            "facade.svg",
            "mesh.glb",
            "Z+_mask",
            "Z+_max",
            "<canvas",
            "data-element-id",
            "/studio/pin",
            "/studio/restyle",
            "улица",
        ):
            assert token in body
    _artifacts(live)


def _artifacts(live):
    for name in (
        "facade.svg",
        "site_plan.svg",
        "mesh.glb",
        "ar_sheet.pdf",
        "model.ifc",
        "drawing.dxf",
        "schedule.csv",
    ):
        response = live.request("GET", f"/artifacts/8/{name}")
        assert response.status_code == 200 and len(response.content) > 30
    assert live.request("GET", "/artifacts/8/private.db").status_code == 404
    assert live.request("GET", "/studio?house=999").status_code == 404


def test_studio_work_pages(tmp_path):
    live = _live(tmp_path)
    pages = {
        "lab": ("MaskGIT", "AR", "AnalyticPrior", "Rule-based", "Random valid", "Raster+Vectorize"),
        "review": ("Вариант A", "Вариант B", "Ничья"),
        "study": ("Дэвидсон", "95%", "tie = 0"),
        "markup": ("Карниз", "Конёк", "Трубы", "Наличники", "<canvas"),
        "rules": ("ГОСТ", "СП", "<details"),
        "catalog": ("OKLCH", "60-30-10", "183", "<svg"),
        "data": ("BuildingNet", "строим.дом.рф", "Split.TEST"),
    }
    for path, tokens in pages.items():
        html = live.request("GET", "/" + path).text
        assert all(t in html for t in tokens), path
        if path in ("lab", "review", "study"):
            assert html.count("<svg") >= (6 if path == "lab" else 2)
    for choice in ("tie", "left", "right"):
        assert live.post("/study", json={"choice": choice}).status_code == 200
    assert "left = 1" in live.request("GET", "/study").text


def test_studio_create_restyle_pin(tmp_path):
    live = _live(tmp_path)
    payload = dict(style=1, contour="rectangle", roof="gable", terrain="flat", brief="стиль 1")
    created = live.post("/studio/create", json=payload)
    assert created.status_code == 200, created.text
    key = created.json()["house_id"]
    assert "gable" in live.request("GET", f"/studio?house={key}").text
    changed = live.post("/studio/restyle", json=dict(house_id=key, style=8))
    assert changed.status_code == 200 and changed.json()["style"] == 8
    pinned = live.post("/studio/pin", json=dict(house_id=changed.json()["house_id"]))
    assert pinned.status_code == 200, pinned.text
    assert (
        live.request("GET", "/artifacts/" + pinned.json()["house_id"] + "/mesh.glb").content[:4]
        == b"glTF"
    )
    bad = dict(house_id=key, pinned_catalog_ids=[999])
    assert live.post("/studio/pin", json=bad).status_code == 422
    assert live.post("/studio/create", json={"style": 1, "brief": "1 и 3 этажа"}).status_code == 422
    assert live.post("/studio/create", json={"style": 25}).status_code == 422
    assert live.post("/studio/pin", json={"house_id": "absent"}).status_code == 404


def test_studio_module_entry(tmp_path, monkeypatch):
    argv = ["studio", "--port", "18765", "--host", "127.0.0.1", "--db", str(tmp_path / "db")]
    monkeypatch.setattr(sys, "argv", argv)
    with patch("uvicorn.run") as serve, patch.object(studio, "create_live_app", create=True):
        runpy.run_module("lume.studio", run_name="__main__")
    assert serve.call_args.kwargs["port"] == 18765


def test_studio_markup_brief(tmp_path):
    client = _live(tmp_path)
    sheet = client.request("GET", "/markup/sheet").json()
    assert sheet["openings"] and sheet["eave_height_m"] > 0
    response = client.post("/markup/brief", json=sheet)
    assert response.status_code == 200 and response.json()["brief"]
    sheet["ridge_height_m"] = 0
    assert client.post("/markup/brief", json=sheet).status_code == 422
