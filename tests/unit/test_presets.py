"""Тесты пресетов планов, загрузки SVG/PNG/OBJ и Step 1 LoRA на старте Studio (gf#536)."""

import base64
import fcntl
import io
import json
import zipfile
from concurrent.futures import Future
from pathlib import Path
from threading import Thread
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from simple_house import SIMPLE

from genfacade import cli, config, pipeline
from genfacade.models import step1_lora
from genfacade.schema import ElementClass, FacadeSheet, Mode, ZoneRole
from genfacade.validate import errors, validate
from genfacade.viewer import presets
from genfacade.viewer.studio import create_studio_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg = config.load()
    paths_cfg = cfg.viewer.paths.model_copy(update={"runs_dir": tmp_path / "runs"})
    viewer_cfg = cfg.viewer.model_copy(update={"paths": paths_cfg})
    return TestClient(create_studio_app(cfg.model_copy(update={"viewer": viewer_cfg})))


def _simple_obj_bytes(height=6) -> bytes:
    verts = [
        (0, 0, 0), (10, 0, 0), (10, 0, 5), (0, 0, 5),
        (0, height, 0), (10, height, 0), (10, height, 5), (0, height, 5),
    ]
    faces = [
        (1, 2, 3, 4), (5, 8, 7, 6),
        (1, 5, 6, 2), (2, 6, 7, 3),
        (3, 7, 8, 4), (4, 8, 5, 1),
    ]
    lines = [f"v {x} {y} {z}" for x, y, z in verts]
    lines += [f"f {a} {b} {c} {d}" for a, b, c, d in faces]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _simple_raster_plan_bytes() -> bytes:
    img = Image.new("RGB", (600, 350), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle([50, 50, 550, 300], outline="black", width=10)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_api_plans_lists_all_16_presets_with_titles(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    res = client.get("/api/studio/plans")
    assert res.status_code == 200
    items = res.json()
    assert len(items) >= 16
    names = {item["name"] for item in items}
    assert "simple_house" in names
    assert "05_L_classic_12x10" in names
    assert "08_U_courtyard_14x10" in names
    assert "15_cross_villa_13x13" in names
    assert all(item["title"] and item["url"].startswith("/api/plans/") for item in items)
    assert client.get("/api/plans/05_L_classic_12x10").status_code == 200


@pytest.mark.slow
def test_upload_svg_png_runs(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    svg_bytes = Path("tests/fixtures/simple_house.svg").read_bytes()

    r_svg = client.post(
        "/api/runs/upload",
        json={
            "filename": "custom.svg",
            "content_b64": base64.b64encode(svg_bytes).decode("ascii"),
            "text": "двухэтажный дом в современном стиле",
            "mode": "with_openings",
        },
    )
    assert r_svg.status_code == 200
    assert "id" in r_svg.json()

    with patch.object(presets, "raster_to_svg", return_value=svg_bytes.decode("utf-8")):
        r_png = client.post(
            "/api/runs/upload",
            json={
                "filename": "sketch.png",
                "content_b64": "data:image/png;base64,"
                + base64.b64encode(_simple_raster_plan_bytes()).decode("ascii"),
                "text": "коттедж с двускатной крышей",
                "mode": "blind",
            },
        )
    assert r_png.status_code == 200
    png_id = r_png.json()["id"]
    assert (tmp_path / "runs" / png_id / "input_plan.png").is_file()

    r_bad = client.post(
        "/api/runs/upload",
        json={"filename": "bad.txt", "content_b64": base64.b64encode(b"hi").decode("ascii")},
    )
    assert r_bad.status_code == 400


def _check_obj(folder, cfg, eaves, depth):
    sheet = pipeline.read_sheet(folder)
    assert sheet is not None
    assert sheet.spec.eaves_m == eaves
    assert sheet.spec.floor_levels()[-1] == pytest.approx(eaves)
    assert [f.side.length_m for f in sheet.facades] == [10, depth, 10, depth]
    assert not errors(validate(sheet, cfg.checks))
    assert any(e.cls is ElementClass.WINDOW for f in sheet.facades for e in f.elements)
    obj = folder / "obj_export"
    assert "usemtl body" in (obj / "house.obj").read_text()
    assert (obj / "house.mtl").read_text().count("map_Kd ") == 4
    assert len(list(obj.glob("*.png"))) == 4


def test_upload_obj(tmp_path, cfg):
    client = _make_client(tmp_path)
    response = client.post("/api/runs/upload", json={
        "filename": "box_house.obj",
        "content_b64": base64.b64encode(_simple_obj_bytes()).decode("ascii"),
        "text": "шале с вальмовой крышей",
        "mode": "blind",
    })
    assert response.status_code == 200, response.text
    run = response.json()["id"]
    folder = tmp_path / "runs" / run
    assert (folder / "input_model.obj").read_bytes() == _simple_obj_bytes()
    # Горизонтальные грани 10×6 больше 10×5, поэтому AUTO выбирает Z.
    _check_obj(folder, cfg, 5, 6)
    for name in ("house.obj", "house.mtl", "wall_00.png"):
        assert client.get(f"/files/{run}/obj_export/{name}").content == (
            folder / "obj_export" / name).read_bytes()


def test_studio_obj_archive(tmp_path):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    res = client.get(f"/api/runs/{folder.name}/house.zip")
    assert res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(res.content)) as archive:
        assert set(archive.namelist()) == {
            "house.obj", "house.mtl", *(f"wall_{i:02}.png" for i in range(4))}


def test_cli_obj(tmp_path, cfg):
    model = tmp_path / "model.obj"
    model.write_bytes(_simple_obj_bytes(3.25))
    out = tmp_path / "out"
    cli.main(["run", str(model), "-o", str(out)])
    _check_obj(out, cfg, 3.25, 5)


PROMPT = "Дом с двумя этажами и плоской крышей"
HISTORY = "versions/history.json"


def _read(folder, name):
    return json.loads((folder / name).read_text())


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    monkeypatch.setenv(step1_lora.ADAPTER_ENV_VAR, str(tmp_path))
    with patch.object(step1_lora.Step1Predictor, "_generate_raw", return_value=json.dumps({
        "patch": {"style": "chalet", "roof_kind": "flat", "floors": 2},
        "reply": "Два этажа.",
    })) as generate:
        yield generate


def _start(client, tmp_path):
    req = pipeline.PlanRun(plan="simple_house", text=PROMPT, mode=Mode.BLIND)
    res = client.post("/api/runs", json={"plan_run": req.model_dump()})
    assert res.status_code == 200
    return tmp_path / "runs" / res.json()["id"]


def _check_floors(folder):
    spec = _read(folder, pipeline.SPEC)
    assert set(spec) == {"spec", "colors"}
    assert spec["spec"]["floors"] == 2
    assert _read(folder, pipeline.UNFOLD_JSON)["spec"]["floors"] == 2
    for name in (pipeline.LAYOUT_JSON, pipeline.SHEET_JSON):
        sheet = FacadeSheet.model_validate(_read(folder, name))
        for wall in sheet.facades:
            assert any(e.cls is ElementClass.WINDOW and e.floor == 2 for e in wall.elements)
            main = next(z for z in wall.zones if z.role is ZoneRole.MAIN)
            assert max(y for _, y in main.shape) == sheet.spec.eaves_m


def test_cli_step1(tmp_path, adapter):
    cli.main(["run", str(SIMPLE), "-t", PROMPT, "-o", str(tmp_path)])
    adapter.assert_called_once()
    _check_floors(tmp_path)


@pytest.mark.slow
def test_studio_step1_restore(tmp_path, adapter):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    adapter.assert_called_once()
    url = f"/api/runs/{folder.name}"
    assert client.post(f"{url}/versions/1/restore").status_code == 200
    assert _read(folder, "versions/v001.json") == _read(folder, pipeline.SHEET_JSON)
    reply = _read(folder, HISTORY)["versions"][0]["reply"]
    assert "Этажей — 2" in reply and "плоская" in reply
    detail = client.get(f"/api/lab/runs/{folder.name}").json()
    assert detail["summary"]["step1_model"] == "qlora-v3"
    assert detail["summary"]["roof"] == "flat"
    _check_floors(folder)


def test_lab_runs(tmp_path):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    preview = folder.parent / "preview"
    preview.mkdir()
    (preview / pipeline.META).write_text('{"sample": {}}')
    meta = _read(folder, pipeline.META)
    meta["sheet_json"] = None  # Нет листа для подстановки вместо шага 1.
    (folder / pipeline.META).write_text(json.dumps(meta))
    row, = client.get("/api/lab/runs").json()["runs"]
    assert row["prompt"] == PROMPT and row["mode"] == Mode.BLIND
    assert row["plan"] == "simple_house" and row["roof"] == "flat"


def _post(client, url, body):
    result = Future()

    def request():
        result.set_result(client.post(url, json=body))

    Thread(target=request, daemon=True).start()
    return result


@pytest.mark.slow
def test_revision_lock(tmp_path):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    url = f"/api/runs/{folder.name}"
    assert (folder / ".revision.lock").exists()
    with (folder / ".revision.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        edit = _post(client, url + "/edit", {"prompt": "Сделай стены #abcdef"})
        style = _post(client, url + "/restyle", {"save": True, "roof_kind": "hip"})
        with pytest.raises(TimeoutError):
            edit.result(timeout=1)
        assert not style.done()
    for future in (edit, style, _post(client, url + "/versions/1/restore", {})):
        assert future.result(timeout=60).status_code == 200
    assert len(_read(folder, HISTORY)["versions"]) == 3


@pytest.mark.slow
@pytest.mark.parametrize(("route", "body"), [
    ("restyle", {"save": True, "roof_kind": "hip"}),
    ("edit", {"prompt": "Сделай крышу вальмовой"}),
])
def test_revision_files(tmp_path, route, body):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    url = f"/api/runs/{folder.name}"
    initial = _read(folder, pipeline.SHEET_JSON)
    meta = _read(folder, pipeline.META)
    (folder / pipeline.VIOLATIONS).write_text("[42]")
    (folder / pipeline.PREVIEW).write_bytes(b"old")
    response = client.post(f"{url}/{route}", json=body)
    assert response.status_code == 200
    history = _read(folder, HISTORY)
    assert history["current"] == len(history["versions"]) == 2
    assert history["generation_id"] == meta["generation_id"]
    assert _read(folder, pipeline.META)["revision"] == 2
    sheet = _read(folder, pipeline.SHEET_JSON)
    assert sheet != initial and sheet == _read(folder, "versions/v002.json")
    assert _read(folder, pipeline.SPEC)["spec"] == sheet["spec"]
    assert (folder / pipeline.SHEET).read_text() == response.json()["svg"]
    assert _read(folder, pipeline.VIOLATIONS) != [42]
    if meta["preview"]:
        assert (folder / pipeline.PREVIEW).read_bytes().startswith(b"\x89PNG")
    else:
        assert not (folder / pipeline.PREVIEW).exists()
    assert client.post(f"{url}/versions/1/restore").status_code == 200
    assert _read(folder, pipeline.SHEET_JSON) == initial
    assert _read(folder, pipeline.SPEC)["spec"] == initial["spec"]


@pytest.mark.slow
def test_reused_directory(tmp_path):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    url = f"/api/runs/{folder.name}"
    first = client.get(url + "/versions").json()
    cli.main(["run", str(SIMPLE), "-t", "Двухэтажный дом", "-o", str(folder)])
    second = client.get(url + "/versions").json()
    assert second["generation_id"] != first["generation_id"]
    assert second["current"] == first["current"] == 1
    assert _read(folder, "versions/v001.json") == _read(folder, pipeline.SHEET_JSON)


def test_step1_oom(tmp_path, adapter, caplog):
    adapter.side_effect = MemoryError("CUDA out of memory")
    folder = _start(_make_client(tmp_path), tmp_path)
    assert "CUDA out of memory" in caplog.text
    meta = _read(folder, pipeline.META)
    assert meta["step1_fallback"] and meta["step1_model"] == "stub"


def test_legacy_snapshot(tmp_path):
    client = _make_client(tmp_path)
    folder = _start(client, tmp_path)
    versions = folder / "versions"
    versions.mkdir(exist_ok=True)
    (versions / "v001.json").unlink(missing_ok=True)
    initial = _read(folder, pipeline.SHEET_JSON)
    (versions / "v1.json").write_text(json.dumps(initial))
    (folder / HISTORY).write_text('{"current": 1, "versions": [{"version": 1}]}')
    url = f"/api/runs/{folder.name}"
    assert client.post(f"{url}/versions/1/restore").status_code == 200
    assert _read(folder, "versions/v001.json") == initial
