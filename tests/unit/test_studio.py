"""Продуктовый сайт «GenFacade Studio» (gf#536): витрина на `/`, API смотрелки, пайплайн."""

import json
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from simple_house import SIMPLE

from genfacade import config, pipeline
from genfacade.cli import _parser
from genfacade.schema import (
    ElementClass,
    Mode,
    Refusal,
    RoofKind,
    RunOutcome,
    VariantKind,
    ZoneRole,
)
from genfacade.viewer.app import STATIC, create_app
from genfacade.viewer.studio import create_studio_app

ROOT = Path(__file__).resolve().parents[2]
PLAN_RUN = {"plan": SIMPLE.stem, "text": "A simple one-storey house.", "mode": Mode.BLIND}


@pytest.fixture
def studio(tmp_path):
    (tmp_path / "viewer.toml").write_text(
        f'[paths]\nruns_dir = "{tmp_path / "runs"}"\nplans_dirs = ["{SIMPLE.parent}"]\n')
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    return tmp_path


@pytest.fixture
def client(studio):
    return TestClient(create_studio_app(config.load(studio)))


@pytest.fixture
def old_client(studio):
    return TestClient(create_app(config.load(studio)))


def test_studio_page_served(client):
    page = client.get("/")
    assert page.status_code == 200
    assert "GenFacade Studio" in page.text and "st-form" in page.text


def test_page_and_studio_static_revalidated(client):
    """Страница и её JS/CSS — всегда с перепроверкой: иначе после обновления браузер берёт
    старый studio.js к новому index.html."""
    for path in ("/", "/static/studio/studio.js", "/static/studio/studio.css"):
        assert client.get(path).headers["cache-control"] == "no-cache", path


def test_old_viewer_stays_untouched(client, old_client):
    """Старая смотрелка не сломана: её корень и страницы живы, в Studio — по /debug."""
    assert "смотрелка" in old_client.get("/").text
    assert "смотрелка" in client.get("/debug").text
    for path in ("/review", "/markup", "/rules", "/catalog"):
        assert old_client.get(path).status_code == 200, path
        assert client.get(path).status_code == 200, path


def test_studio_reuses_viewer_api(client):
    """Сайт не держит своего API: планы, режимы, прогоны и рестайлинг — те же маршруты."""
    assert client.get("/api/options").json()["modes"]
    assert client.get("/api/plans").json() == [{"name": SIMPLE.stem}]
    assert client.get("/api/restyle/options").json()["styles"]
    assert client.get("/api/runs").json() == []


def test_studio_reports_ar_availability(client):
    """Чертёж АР — отдельная задача (gf#535): витрина спрашивает, есть ли маршрут, а не ловит
    404 запросом; без него сразу показывает лист прогона."""
    got = client.get("/api/studio").json()
    assert isinstance(got["ar_svg"], bool)


def test_studio_static_files_are_in_the_package():
    """`static/studio/*` попадает в пакет: иначе установленная смотрелка отдаст 404."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text())
    data = pyproject["tool"]["setuptools"]["package-data"]
    assert "static/*" in data["genfacade.viewer"]
    assert "static/studio/*" in data["genfacade.viewer"]
    for name in ("index.html", "studio.js", "studio.css"):
        assert STATIC.joinpath("studio", name).is_file(), name


def test_studio_imports_existing_stages():
    """3D (с BIM-кликом), чертёж и ведомости — те же модули смотрелки, а не копии (gf#589)."""
    script = STATIC.joinpath("studio", "studio.js").read_text()
    for module in ("house3d.js", "schedule.js", "stage.js"):
        assert f'from "/static/{module}"' in script, module
    assert "class HouseStage" not in script and "class IfcStage" not in script
    assert "new HouseStage(" in script and "new SvgStage(" in script
    assert "setSelectHandler(" in script
    assert "/api/studio" in script and "ar.svg" in script


def test_studio_spatial_glass_layout_and_controls(client):
    """gf#589: Spatial Glass — 2 вкладки (3D и АР), единое меню скачивания, карточка BIM-свойств."""
    page = client.get("/").text
    assert 'data-tab="3d"' in page and 'data-tab="ar"' in page
    assert 'data-tab="pipeline"' not in page
    assert 'id="st-dl-menu"' in page and 'id="st-bim-card"' in page
    assert 'id="st-passport"' in page and 'id="st-env-menu"' in page
    house3d_js = STATIC.joinpath("house3d.js").read_text()
    assert "setSelectHandler(" in house3d_js and "Raycaster" in house3d_js


def test_studio_does_not_repeat_enum_values():
    """Одно значение — в одном месте: в JS и HTML витрины значений enum из schema.py нет."""
    page = " ".join(STATIC.joinpath("studio", name).read_text()
                    for name in ("studio.js", "index.html"))
    for value in {*Mode, *ElementClass, *VariantKind, *ZoneRole, *RoofKind, *RunOutcome}:
        for quote in "\"'`":
            assert f"{quote}{value}{quote}" not in page, value
        assert f"{value}:" not in page, value


def test_cli_serves_studio_on_its_port():
    args = _parser().parse_args(["serve", "--studio", "--port", "8019"])
    assert args.command == "serve" and args.studio is True and args.port == 8019
    assert _parser().parse_args(["serve"]).studio is False


@pytest.mark.slow
def test_pipeline_shows_four_run_steps(client):
    """Вкладка «Пайплайн»: вход, параметры дома, выход модели и проверка после кода."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    got = client.get(f"/api/runs/{run_id}/pipeline").json()
    assert got["run"] == {"id": run_id, "date": got["run"]["date"], "text": PLAN_RUN["text"],
                          "plan": SIMPLE.stem, "mode": Mode.BLIND}
    assert got["plan_svg"] == "input_plan.svg"
    assert got["spec"]["spec"]["floors"] == 1 and got["spec"]["colors"]["main"].startswith("#")
    assert (got["model"]["name"], got["model"]["attempts"]) == ("stub", 0)
    assert got["model"]["facades"] == 4 and got["model"]["elements"] > 0
    assert got["model"]["zones"] > 0 and got["model"]["file"] == "04_layout.json"
    assert (got["check"]["errors"], got["check"]["warnings"]) == (0, 0)
    assert got["check"]["openings"] > 0 and got["check"]["violations"] == []


def test_pipeline_refuses_unknown_run(client):
    got = client.get("/api/runs/nope/pipeline")
    assert got.status_code == 404 and got.json()["detail"]["code"] == Refusal.NO_RUN


def test_pipeline_endpoint_reads_ready_and_incomplete_runs(studio, client, house):
    """Быстрая проверка `/api/runs/{id}/pipeline` без полного прогона (покрывает все ветки)."""
    ready = studio / "runs" / "r1"
    ready.mkdir(parents=True)
    sheet_json = house.model_dump_json()
    (ready / pipeline.SPEC).write_text(json.dumps({"spec": {"floors": 1}, "colors": {}}))
    (ready / "04_layout.json").write_text(sheet_json)
    (ready / "05_validated.json").write_text(sheet_json)
    (ready / "violations.json").write_text(json.dumps([{"code": "TEST", "side": 0}]))
    meta = {
        "date": "2026-12-12", "plan_input": "input_plan.svg", "errors": 0, "warnings": 1,
        "request": {"text": "test", "plan": SIMPLE.stem, "mode": Mode.BLIND},
        "layout": {"model": "stub", "attempts": []}, "violations": "violations.json",
        "steps": [{"n": 4, "json": "04_layout.json"}, {"n": 5, "json": "05_validated.json"}],
    }
    (ready / pipeline.META).write_text(json.dumps(meta))
    got = client.get("/api/runs/r1/pipeline").json()
    assert got["spec"]["spec"]["floors"] == 1
    assert got["model"]["facades"] == 4 and got["model"]["elements"] > 0
    assert got["check"]["openings"] > 0 and len(got["check"]["violations"]) == 1

    partial = studio / "runs" / "r2"
    partial.mkdir(parents=True)
    (partial / pipeline.META).write_text(json.dumps({"steps": []}))
    empty = client.get("/api/runs/r2/pipeline").json()
    assert empty["spec"] is None and empty["model"] is None and empty["check"] is None


@pytest.mark.slow
def test_pipeline_before_the_sheet_has_no_model(client):
    """Прогон, остановленный отказом, не выдумывает выход модели и проверку."""
    broken = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>'
    refused = client.post("/api/runs", json={"plan_run": PLAN_RUN, "svg": broken})
    assert refused.status_code == 400
    run = client.get("/api/runs").json()[0]
    got = client.get(f"/api/runs/{run['id']}/pipeline").json()
    assert got["spec"] is not None and got["model"] is None and got["check"] is None


def test_create_run_directly_from_photo_reference_creates_single_v1(client):
    """Старт с фотореференсом сразу создаёт единственную версию v1 с сохранённым фото,
    без промежуточного прогона v1 → v2."""
    import base64
    import io

    from PIL import Image

    buf = io.BytesIO()
    img = Image.new("RGB", (64, 64), (180, 92, 62))
    img.save(buf, format="PNG")
    photo_b64 = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")

    res = client.post("/api/runs", json={
        "plan_run": {**PLAN_RUN, "text": ""},
        "ref_photo_b64": photo_b64,
        "ref_filename": "clipboard.png",
    })
    assert res.status_code == 200
    run_id = res.json()["id"]

    vers = client.get(f"/api/runs/{run_id}/versions").json()
    assert vers["current"] == 1
    assert len(vers["versions"]) == 1
    v1 = vers["versions"][0]
    assert v1["reference_file"] == "reference_v001.png"
    assert "clipboard.png" in v1["prompt"]
    img_res = client.get(f"/files/{run_id}/{v1['reference_file']}")
    assert img_res.status_code == 200 and img_res.content.startswith(b"\x89PNG")
