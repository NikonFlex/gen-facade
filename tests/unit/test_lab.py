"""Юнит-тесты внутреннего инженерного пульта «GenFacade Lab» (/lab, gf#536)."""

import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genfacade import config, pipeline
from genfacade.datasets.synthetic import build
from genfacade.viewer.studio import create_studio_app

ROOT = Path(__file__).resolve().parents[2]


def _make_lab_client(tmp_path: Path) -> tuple[TestClient, str]:
    cfg = config.load()
    runs_dir = tmp_path / "runs"
    run_id = "20261213-200000-lab01"
    run_dir = runs_dir / run_id
    run_dir.mkdir(parents=True)
    sheet = build.sample(0, cfg).sheet
    meta = {
        "date": "2026-12-13",
        "plan": "simple_house",
        "mode": "blind",
        "text": "Двухэтажное шале с террасой",
        "sheet_json": pipeline.SHEET_JSON,
        "errors": 0,
        "warnings": 0,
        "steps": [{"n": 1, "title": "Параметры дома", "json": pipeline.SPEC}],
        "layout": {"model": "gpt-10.8m", "attempts": [1]},
    }
    (run_dir / pipeline.META).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (run_dir / pipeline.SHEET_JSON).write_text(sheet.model_dump_json(), encoding="utf-8")
    (run_dir / pipeline.SPEC).write_text(sheet.spec.model_dump_json(), encoding="utf-8")

    paths_cfg = cfg.viewer.paths.model_copy(update={"runs_dir": runs_dir})
    viewer_cfg = cfg.viewer.model_copy(update={"paths": paths_cfg})
    data_paths = cfg.data.paths.model_copy(update={"samples_dir": tmp_path / "samples"})
    data_cfg = cfg.data.model_copy(update={"paths": data_paths})
    local_cfg = cfg.model_copy(update={"viewer": viewer_cfg, "data": data_cfg})
    return TestClient(create_studio_app(local_cfg)), run_id


def test_lab_page_and_static_packaging(tmp_path: Path) -> None:
    client, _ = _make_lab_client(tmp_path)
    page = client.get("/lab")
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-cache"
    assert "GenFacade" in page.text and "JetBrains+Mono" in page.text
    for tab in ("Прогоны", "Датасеты", "Каталог", "Метрики"):
        assert tab in page.text
    assert "Разметка" not in page.text

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pkg_data = pyproject["tool"]["setuptools"]["package-data"]["genfacade.viewer"]
    assert "static/lab/*" in pkg_data


def test_lab_runs_and_inspector_endpoints(tmp_path: Path) -> None:
    client, run_id = _make_lab_client(tmp_path)
    listed = client.get("/api/lab/runs")
    assert listed.status_code == 200
    payload = listed.json()
    assert payload["total"] == 1 and payload["ok"] == 1
    assert payload["runs"][0]["id"] == run_id
    assert payload["runs"][0]["harmony"] is not None

    detail = client.get(f"/api/lab/runs/{run_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert body["summary"]["id"] == run_id
    assert body["spec"]["style"]
    assert len(body["facades"]) >= 4
    assert body["house3d_url"] == f"/api/runs/{run_id}/house3d"
    assert client.get("/api/lab/runs/bad-id").status_code == 404


@pytest.mark.slow
def test_lab_datasets_catalog_and_metrics(tmp_path: Path) -> None:
    client, _ = _make_lab_client(tmp_path)

    ds_step1 = client.get("/api/lab/datasets?source=step1&offset=5&limit=10")
    assert ds_step1.status_code == 200
    ds_body = ds_step1.json()
    assert ds_body["counts"]["step1"] >= 40
    assert ds_body["total"] >= 40 and ds_body["offset"] == 5
    assert len(ds_body["items"]) == 10

    cat = client.get("/api/lab/catalog")
    assert cat.status_code == 200
    sections = {s["id"]: s for s in cat.json()["sections"]}
    assert len(sections["styles"]["items"]) == 12
    assert len(sections["environments"]["items"]) == 12
    assert len(sections["doors"]["items"]) >= 9
    assert len(sections["roofs"]["items"]) == 6
    assert "shutters" in sections and "canopies" in sections and "casings" in sections

    cat3d = client.get("/api/lab/catalog-3d?section=doors&name=panel6")
    assert cat3d.status_code == 200 and "walls" in cat3d.json()

    metrics = client.get("/api/lab/metrics")
    assert metrics.status_code == 200
    m_body = metrics.json()
    assert {"step1_tables", "loss_curves", "reference_tables"} <= set(m_body)


def test_lab_run_inputs_photo_plan_and_obj(tmp_path: Path) -> None:
    client, run_id = _make_lab_client(tmp_path)
    run_dir = tmp_path / "runs" / run_id
    (run_dir / "reference.jpg").write_bytes(b"\xff\xd8\xff\xe0test-jpeg")
    (run_dir / "input_plan.svg").write_text(
        "<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8"
    )
    (run_dir / "input_model.obj").write_text(
        "v 0 0 0\nv 4 0 0\nv 4 3 0\nv 0 3 2\nf 1 2 3 4\n",
        encoding="utf-8",
    )

    detail = client.get(f"/api/lab/runs/{run_id}").json()
    inputs = detail["inputs"]
    assert inputs["reference_image"]["name"] == "reference.jpg"
    assert inputs["plan"]["name"] == "input_plan.svg"
    assert inputs["plan"]["is_raster"] is False
    assert inputs["model_obj"]["vertices"] == 4
    assert inputs["model_obj"]["faces"] == 1
    assert len(inputs["model_obj"]["triangles"]) == 2
    assert inputs["model_obj"]["bbox_m"] == [4.0, 3.0, 2.0]

    assert client.get(inputs["reference_image"]["url"]).status_code == 200
    assert client.get(inputs["plan"]["url"]).status_code == 200
    assert client.get(inputs["model_obj"]["url"]).status_code == 200
    assert client.get(f"/api/lab/runs/{run_id}/file/../secret").status_code in (400, 404)


@pytest.mark.slow
def test_lab_catalog_3d_all_sections_and_datasets(tmp_path: Path) -> None:
    from genfacade.datasets import store
    from genfacade.schema import Source

    client, _ = _make_lab_client(tmp_path)
    cfg = config.load()
    samples_dir = tmp_path / "samples"
    sample = build.sample(1, cfg)
    store.write(sample, samples_dir)
    bnet_sample = sample.model_copy(update={"source": Source.BUILDINGNET, "id": "bn-1"})
    store.write(bnet_sample, samples_dir)

    for src in ("synthetic", "buildingnet", "stroim"):
        res = client.get(f"/api/lab/datasets?source={src}&offset=0&limit=5")
        assert res.status_code == 200
        assert "items" in res.json()

    s3d = client.get(f"/api/lab/samples/synthetic/{sample.id}/house3d")
    assert s3d.status_code == 200 and "walls" in s3d.json()
    assert client.get("/api/lab/samples/unknown/x/house3d").status_code == 404
    assert client.get("/api/lab/samples/synthetic/missing/house3d").status_code == 404
    assert client.get("/api/lab/stroim/missing-house/house3d").status_code == 404
    assert client.get("/api/lab/stroim/bad/missing.jpg").status_code == 404

    cat_sections = client.get("/api/lab/catalog").json()["sections"]
    for sec in cat_sections:
        if not sec["items"]:
            continue
        item_name = sec["items"][0]["name"]
        r = client.get(f"/api/lab/catalog-3d?section={sec['id']}&name={item_name}")
        assert r.status_code == 200, f"{sec['id']}/{item_name}"
        assert "walls" in r.json()




def test_unmarked_photo_has_no_invented_geometry(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    folder = tmp_path / "data/stroim/123"
    folder.mkdir(parents=True)
    (folder / "facade0.jpg").write_bytes(b"photo")
    client, _ = _make_lab_client(tmp_path)
    result = client.get("/api/lab/datasets?source=stroim").json()["items"][0]
    assert not result["marked"]
    assert client.get(result["thumb_url"]).content == b"photo"
    assert client.get("/api/lab/stroim/123/house3d").status_code == 404


def test_lab_native_select_menu():
    css = (ROOT / "genfacade/viewer/static/lab/lab.css").read_text()
    assert "::picker(select)" in css and "select:focus-visible" in css
