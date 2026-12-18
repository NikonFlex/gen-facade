"""Тесты маршрутов `/api/lab/metrics/*` и генератора `metrics_hub.json` (gf#739)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.datasets.synthetic import build
from genfacade.schema import Refusal
from genfacade.viewer.app import create_app


@pytest.fixture
def cfg(tmp_path):
    (tmp_path / "viewer.toml").write_text(f'[paths]\nruns_dir = "{tmp_path / "runs"}"\n')
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    return config.load(tmp_path)


@pytest.fixture
def metrics_env(tmp_path, cfg, monkeypatch):
    final = tmp_path / "final"
    blender = tmp_path / "blender"
    photo = tmp_path / "photo"

    sheet = build.sample(0, cfg).sheet
    sheet_json = sheet.model_dump_json()

    for mode in ("blind", "with_openings"):
        for method in ("gpt", "manual", "genplan", "grid", "owl", "owl-snap"):
            mdir = final / mode / method
            mdir.mkdir(parents=True, exist_ok=True)
            (mdir / "st-100.json").write_text(sheet_json, encoding="utf-8")
            (mdir / "st-100.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            sdir = final / "scores" / mode
            sdir.mkdir(parents=True, exist_ok=True)
            status = "PASS" if method in ("gpt", "manual") else "FAIL"
            (sdir / f"{method}.json").write_text(
                json.dumps({
                    "st-100": {
                        "window": [2, 1, 1],
                        "door": [1, 0, 0],
                        "upper": [1, 0, 1],
                        "status": status,
                        "refusal": None,
                        "fails": [] if status == "PASS" else ["wall_bounds"],
                        "sizes": [[1.2, 1.5]],
                        "pan": 0,
                        "slope": 0,
                    },
                }),
                encoding="utf-8",
            )
            rdir = final / "reports" / mode / method
            rdir.mkdir(parents=True, exist_ok=True)
            (rdir / "st-100.json").write_text(
                json.dumps({
                    "profile": "facadebench/0.2.1",
                    "status": status,
                    "checks": {
                        "min_windows": {
                            "status": "PASS",
                            "value": 3,
                            "issues": [],
                            "group": "completeness",
                            "title": "Окна по заданию",
                            "hard": True,
                            "unit": "шт.",
                        },
                        "wall_bounds": {
                            "status": status,
                            "value": 0 if status == "PASS" else 2,
                            "issues": [] if status == "PASS" else [{"message": "выход за стену"}],
                            "group": "geometry",
                            "title": "Границы стены",
                            "hard": True,
                            "unit": "шт.",
                        },
                    },
                }),
                encoding="utf-8",
            )

    for bmethod in ("blender", "gpt"):
        bdir = blender / bmethod
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "9-7-1-FLAT.json").write_text(sheet_json, encoding="utf-8")
    (blender / "comparison.json").write_text(
        json.dumps({
            "profile": "facadebench/0.2.1",
            "total": 1,
            "methods": {
                "blender": {
                    "counts": {"PASS": 1},
                    "metrics": {"min_windows": {"counts": {"PASS": 1}, "median": 6.0}},
                },
                "gpt": {
                    "counts": {"PASS": 1},
                    "metrics": {"min_windows": {"counts": {"PASS": 1}, "median": 5.0}},
                },
            },
        }),
        encoding="utf-8",
    )

    photo.mkdir(parents=True, exist_ok=True)
    (photo / "st-114599-gpt.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    monkeypatch.setenv("GENFACADE_METRICS_FINAL_DIR", str(final))
    monkeypatch.setenv("GENFACADE_METRICS_BLENDER_DIR", str(blender))
    monkeypatch.setenv("GENFACADE_METRICS_PHOTO_DIR", str(photo))
    return tmp_path


def test_metrics_hub_returns_canonical_sections(cfg):
    client = TestClient(create_app(cfg))
    res = client.get("/api/lab/metrics/hub")
    assert res.status_code == 200
    data = res.json()
    assert data["schema_version"] == 1
    assert data["test64"]["total_houses"] == 64
    assert data["test64"]["has_opening_only"] is True
    assert len(data["houses"]) == 64
    assert set(data["test64"]["modes"]) == {"blind", "with_openings"}
    for mode in ("blind", "with_openings"):
        slices = data["test64"]["modes"][mode]["slices"]
        assert set(slices) == {
            "all64", "common_valid", "stroim_rf", "freefarmhouse", "solar_decathlon"
        }
        assert slices["stroim_rf"]["count"] == 15
        assert slices["freefarmhouse"]["count"] == 27
        assert slices["solar_decathlon"]["count"] == 22
        for sl in slices.values():
            gpt_row = next(r for r in sl["rows"] if r["method"] == "gpt")
            assert isinstance(gpt_row["group_loo_c2st"], float)
            assert isinstance(gpt_row["opening_fid"], float)
            assert isinstance(gpt_row["opening_kid"], float)
            assert len(gpt_row["group_loo_c2st_ci"]) == 2
            assert len(gpt_row["opening_fid_ci"]) == 2
            assert len(gpt_row["c2st_ci"]) == 2
            assert sl["paired_headers"] and sl["paired_rows"]
    wo_all = data["test64"]["modes"]["with_openings"]["slices"]["all64"]["rows"]
    gpt_wo = next(r for r in wo_all if r["method"] == "gpt")
    assert gpt_wo["group_loo_c2st"] == 0.631
    assert gpt_wo["c2st"] == 0.751
    assert gpt_wo["opening_fid"] == 6.01
    assert gpt_wo["fid"] == 14.094
    assert data["e2e17"]["runner"] == "gpu"
    assert data["e2e17"]["passed"] == 16
    assert len(data["e2e17"]["cases"]) == 17
    assert data["facadebench"]["total_checks"] == 47


def test_house_diff_svg_png_and_3d(cfg, metrics_env):
    client = TestClient(create_app(cfg))
    diff = client.get("/api/lab/metrics/house/with_openings/st-100/diff?left=gpt&right=genplan")
    assert diff.status_code == 200
    body = diff.json()
    assert body["total_checks"] == 2
    assert body["changed_checks"] == 1
    assert body["left"]["status"] == "PASS"
    assert body["right"]["status"] == "FAIL"
    assert body["left"]["window_f1"] == 0.6667

    svg = client.get("/api/lab/metrics/house/with_openings/gpt/st-100/sheet.svg")
    assert svg.status_code == 200 and "<svg" in svg.text

    png = client.get("/api/lab/metrics/house/with_openings/owl/st-100/preview.png")
    assert png.status_code == 200 and png.content.startswith(b"\x89PNG")

    h3d = client.get("/api/lab/metrics/house/with_openings/gpt/st-100/house3d")
    assert h3d.status_code == 200 and len(h3d.json()["walls"]) >= 4


def test_blender_photo_and_e2e_routes(cfg, metrics_env):
    client = TestClient(create_app(cfg))
    bdiff = client.get("/api/lab/metrics/blender/9-7-1-FLAT/diff")
    assert bdiff.status_code == 200 and bdiff.json()["changed_checks"] == 1

    bsvg = client.get("/api/lab/metrics/blender/blender/9-7-1-FLAT/sheet.svg")
    assert bsvg.status_code == 200 and "<svg" in bsvg.text

    b3d = client.get("/api/lab/metrics/blender/gpt/9-7-1-FLAT/house3d")
    assert b3d.status_code == 200 and len(b3d.json()["walls"]) >= 4

    ph = client.get("/api/lab/metrics/photo/st-114599-gpt.png")
    assert ph.status_code == 200 and ph.content.startswith(b"\x89PNG")

    plan = client.get("/api/lab/metrics/e2e/e2e-01/plan.svg")
    assert plan.status_code == 200 and "<svg" in plan.text


def test_invalid_method_and_traversal_refused(cfg, metrics_env):
    client = TestClient(create_app(cfg))
    bad_m = client.get("/api/lab/metrics/house/blind/bogus/st-100/sheet.svg")
    assert bad_m.status_code == 400
    assert bad_m.json()["detail"]["code"] == Refusal.INVALID_REQUEST

    bad_p = client.get("/api/lab/metrics/photo/..secret.png")
    assert bad_p.status_code == 400
    assert bad_p.json()["detail"]["code"] == Refusal.INVALID_REQUEST

    miss = client.get("/api/lab/metrics/house/blind/gpt/no-such-house/house3d")
    assert miss.status_code == 404
    assert miss.json()["detail"]["code"] == Refusal.NO_RUN


def test_live_media_flags(cfg, metrics_env, monkeypatch):
    monkeypatch.chdir(metrics_env)
    client = TestClient(create_app(cfg))
    hub = client.get("/api/lab/metrics/hub").json()
    case = hub["e2e17"]["cases"][0]
    assert not case["has_sheet"] and not case["has_3d"] and case["has_preview"]
    assert hub["e2e17"]["cases"][4]["refused"]
    assert not hub["blender12"]["houses"][0]["has_blender"]
    assert not hub["photo3"]["houses"][0]["has_plan_mask"]
    folder = metrics_env / "outputs/e2e-pilot/e2e-01"
    folder.mkdir(parents=True)
    sheet = (metrics_env / "final/blind/gpt/st-100.json").read_bytes()
    (folder / "06_sheet.json").write_bytes(sheet)
    for name in ("ffh-canadian", "ffh-american"):
        (metrics_env / f"final/blind/gpt/{name}.json").write_bytes(sheet)
    hub = client.get("/api/lab/metrics/hub").json()
    assert hub["e2e17"]["cases"][0]["has_sheet"]
    methods = {h["id"]: h["modes"]["blind"]["methods"]["gpt"] for h in hub["houses"]}
    assert methods["ffh-american"]["has_3d"] and methods["ffh-american"]["has_sheet"]
    refused = methods["ffh-canadian"]
    assert refused["refused"] and not refused["has_3d"] and not refused["has_sheet"]


def test_metrics_hub_with_inaccessible_storage(cfg, metrics_env, monkeypatch):
    original = Path.is_file

    def restricted(path):
        if path.is_relative_to(metrics_env / "final"):
            raise PermissionError(path)
        return original(path)

    monkeypatch.setattr(Path, "is_file", restricted)
    hub = TestClient(create_app(cfg)).get("/api/lab/metrics/hub").json()
    cell = hub["houses"][0]["modes"]["blind"]["methods"]["gpt"]
    assert not cell["has_sheet"] and not cell["has_preview"] and not cell["has_3d"]


@pytest.mark.parametrize("folder", ["data/metrics/e2e", "outputs/metrics/e2e", "custom"])
def test_e2e_saved_sheet(cfg, metrics_env, monkeypatch, folder):
    monkeypatch.chdir(metrics_env)
    if folder == "custom":
        monkeypatch.setenv("GENFACADE_METRICS_E2E_DIR", folder)
    target = metrics_env / folder / "e2e-05/06_sheet.json"
    target.parent.mkdir(parents=True)
    target.write_bytes((metrics_env / "final/blind/gpt/st-100.json").read_bytes())
    client = TestClient(create_app(cfg))
    case = client.get("/api/lab/metrics/hub").json()["e2e17"]["cases"][4]
    assert case["refused"] and case["has_sheet"] and case["has_3d"]
    for media in ("sheet.svg", "house3d"):
        url = f"/api/lab/metrics/e2e/e2e-05/{media}"
        assert client.get(url).status_code == 200
        dataset_url = url.replace("metrics", "datasets/item")
        assert client.get(url).content == client.get(dataset_url).content


def test_e2e_pilot_native_filename_and_bad_neighbor(cfg, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for cid in ("e2e-01", "e2e-02"):
        folder = tmp_path / "outputs/e2e-pilot-gpu" / cid
        folder.mkdir(parents=True)
        (folder / "sheet.json").write_text(
            build.sample(0, cfg).sheet.model_dump_json() if cid == "e2e-01" else "{"
        )
    client = TestClient(create_app(cfg))
    items = client.get("/api/lab/datasets/items?source=e2e").json()["items"]
    assert items[0]["preview_url"].endswith("/sheet.svg")
    assert items[1]["preview_url"].endswith("/plan.svg")
    cases = client.get("/api/lab/metrics/hub").json()["e2e17"]["cases"]
    assert cases[0]["has_sheet"] and not cases[1]["has_sheet"]
