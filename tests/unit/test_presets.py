"""Тесты пресетов планов, загрузки SVG/PNG/OBJ и Step 1 LoRA на старте Studio (gf#536)."""

import base64
import io
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from genfacade import config
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.schema import RoofKind
from genfacade.viewer import presets
from genfacade.viewer.studio import create_studio_app


def _make_client(tmp_path: Path) -> TestClient:
    cfg = config.load()
    paths_cfg = cfg.viewer.paths.model_copy(update={"runs_dir": tmp_path / "runs"})
    viewer_cfg = cfg.viewer.model_copy(update={"paths": paths_cfg})
    return TestClient(create_studio_app(cfg.model_copy(update={"viewer": viewer_cfg})))


def _simple_obj_bytes() -> bytes:
    # Куб 10x5x6 м (Y вверх, совпадает с пропорциями simple_house для stub-фолбэка)
    verts = [
        (0, 0, 0), (10, 0, 0), (10, 0, 5), (0, 0, 5),
        (0, 6, 0), (10, 6, 0), (10, 6, 5), (0, 6, 5),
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


def test_upload_svg_png_and_obj_runs(tmp_path: Path) -> None:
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

    with patch.object(presets, "plan_to_svg", return_value=svg_bytes.decode("utf-8")):
        r_obj = client.post(
            "/api/runs/upload",
            json={
                "filename": "box_house.obj",
                "content_b64": base64.b64encode(_simple_obj_bytes()).decode("ascii"),
                "text": "шале с вальмовой крышей",
                "mode": "blind",
            },
        )
    assert r_obj.status_code == 200
    obj_id = r_obj.json()["id"]
    assert (tmp_path / "runs" / obj_id / "input_model.obj").is_file()

    # Проверяем саму функцию plan_to_svg на реальном Plan из OBJ
    from genfacade.plan import mesh3d

    tmp_obj = tmp_path / "check.obj"
    tmp_obj.write_bytes(_simple_obj_bytes())
    plan, _ = mesh3d.mesh_to_plan(tmp_obj)
    svg_out = presets.plan_to_svg(plan)
    assert "<svg " in svg_out and svg_out.count("<rect ") >= 4

    r_bad = client.post(
        "/api/runs/upload",
        json={"filename": "bad.txt", "content_b64": base64.b64encode(b"hi").decode("ascii")},
    )
    assert r_bad.status_code == 400


def test_apply_step1_if_loaded_updates_run_when_adapter_present(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    class _FakePredictor:
        def has_adapter(self) -> bool:
            return True

        def predict(self, prompt: str, state: dict, cfg: object) -> Step1Response:
            return Step1Response(
                patch=Step1Patch(style="chalet", roof_kind=RoofKind.FLAT),
                reply="Применил стиль шале и плоскую крышу.",
            )

    with patch.object(presets, "predictor_from_env", return_value=_FakePredictor()):
        res = client.post(
            "/api/runs",
            json={
                "plan_run": {
                    "plan": "simple_house",
                    "text": "шале с плоской крышей",
                    "mode": "blind",
                }
            },
        )
    assert res.status_code == 200
    run_id = res.json()["id"]
    run_dir = tmp_path / "runs" / run_id
    assert (run_dir / "versions" / "history.json").is_file()
    detail = client.get(f"/api/lab/runs/{run_id}").json()
    assert detail["summary"]["step1_model"] == "qlora-v3"
    assert detail["summary"]["roof"] == "flat"
