"""Юнит-тесты переработанной вкладки «Датасеты» в Lab (gf#741)."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.datasets import store
from genfacade.datasets.synthetic import build
from genfacade.schema import RoofKind, Source, Split
from genfacade.viewer.studio import create_studio_app


def _make_client(tmp_path: Path) -> tuple[TestClient, config.Config]:
    (tmp_path / "viewer.toml").write_text(
        f'[paths]\nruns_dir = "{tmp_path / "runs"}"\n', encoding="utf-8"
    )
    (tmp_path / "data.toml").write_text(
        f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n', encoding="utf-8"
    )
    local_cfg = config.load(tmp_path)
    return TestClient(create_studio_app(local_cfg)), local_cfg


def test_datasets_overview_passport_and_distributions(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)
    res = client.get("/api/lab/datasets/overview")
    assert res.status_code == 200
    body = res.json()

    by_id = {s["id"]: s for s in body["sources"]}
    assert set(by_id) == {"manual", "synthetic", "buildingnet", "resplan", "e2e"}

    manual_src = by_id["manual"]
    assert manual_src["total"] == 146
    assert (manual_src["train"], manual_src["val"], manual_src["test"]) == (67, 15, 64)
    assert manual_src["on_disk"] is True
    assert manual_src["disk_count"] == 146
    origins = {o["name"]: o for o in manual_src["origins"]}
    assert origins["stroim"]["total"] == 97
    assert (origins["stroim"]["train"], origins["stroim"]["val"], origins["stroim"]["test"]) == (
        67, 15, 15
    )
    assert origins["freefarmhouse"]["total"] == 27
    assert origins["solar-decathlon"]["total"] == 22

    assert by_id["synthetic"]["total"] == 9996
    assert (by_id["synthetic"]["train"], by_id["synthetic"]["val"]) == (9492, 504)
    assert by_id["synthetic"]["on_disk"] is False

    assert by_id["buildingnet"]["total"] == 618
    assert (by_id["buildingnet"]["train"], by_id["buildingnet"]["val"],
            by_id["buildingnet"]["test"]) == (498, 53, 67)
    assert by_id["buildingnet"]["on_disk"] is False

    assert by_id["resplan"]["total"] == 89
    assert by_id["e2e"]["total"] == 17
    assert by_id["e2e"]["on_disk"] is True

    assert body["dev82"]["total"] == 82
    assert body["dev82"]["train"] == 67
    assert body["dev82"]["val"] == 15
    assert body["dev82"]["clean"] == 78
    assert body["distributions"]["floors"]
    assert body["distributions"]["roofs"]
    assert body["distributions"]["stepped"]
    assert body["synthetic_profile"]["styles_count"] >= 10


def test_datasets_items_filters_pagination_and_offline_notice(tmp_path: Path) -> None:
    client, _ = _make_client(tmp_path)

    manual_all = client.get("/api/lab/datasets/items?source=manual&limit=10").json()
    assert manual_all["total"] == 146
    assert manual_all["source_on_disk"] is True
    assert len(manual_all["items"]) == 10

    dev82 = client.get("/api/lab/datasets/items?source=manual&split=dev82&limit=100").json()
    assert dev82["total"] == 82
    assert all(it["dev82"] for it in dev82["items"])

    gable_1 = client.get(
        f"/api/lab/datasets/items?source=manual&floors=1&roof={RoofKind.GABLE.value}&limit=50"
    ).json()
    assert gable_1["total"] > 0
    assert all(it["floors"] == 1 and it["roof"] == RoofKind.GABLE.value for it in gable_1["items"])

    stepped_yes = client.get("/api/lab/datasets/items?source=manual&stepped=yes&limit=50").json()
    assert stepped_yes["total"] > 0
    assert all(it["stepped"] is True for it in stepped_yes["items"])

    fb_fail = client.get("/api/lab/datasets/items?source=manual&facadebench=fail&limit=50").json()
    assert fb_fail["total"] == 4
    assert all(it["facadebench_status"] == "fail" for it in fb_fail["items"])

    searched = client.get("/api/lab/datasets/items?source=manual&q=st-100804").json()
    assert searched["total"] == 1
    assert searched["items"][0]["id"] == "st-100804"

    e2e = client.get("/api/lab/datasets/items?source=e2e&limit=24").json()
    assert e2e["total"] == 17
    assert e2e["items"][0]["id"] == "e2e-01"

    offline = client.get("/api/lab/datasets/items?source=synthetic").json()
    assert offline["source_on_disk"] is False
    assert offline["total"] == 0
    assert offline["source_notice"]


def test_datasets_item_detail_and_four_modes_manual_and_e2e(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    stroim_dir = tmp_path / "data" / "stroim" / "100804"
    stroim_dir.mkdir(parents=True)
    (stroim_dir / "facade0.jpg").write_bytes(b"fake-facade-jpg")
    (stroim_dir / "plan0.jpg").write_bytes(b"fake-plan-jpg")

    client, _ = _make_client(tmp_path)

    detail = client.get("/api/lab/datasets/item/manual/st-100804")
    assert detail.status_code == 200
    body = detail.json()
    assert body["item"]["id"] == "st-100804"
    assert body["item"]["split"] == Split.TRAIN.value
    assert body["item"]["dev82"] is True
    assert body["raw_format"] == "toml"
    assert 'id = "st-100804"' in body["raw_text"]
    assert body["spec"]["floors"] == 1
    assert body["facadebench"]["status"] in ("PASS", "FAIL", "WARNING", "REFUSAL")
    assert body["dev82_info"] is not None
    assert len(body["source_images"]) == 2
    assert client.get(body["source_images"][0]["url"]).content == b"fake-facade-jpg"

    svg = client.get(body["sheet_svg_url"])
    assert svg.status_code == 200 and "<svg" in svg.text
    plan = client.get(body["plan_svg_url"])
    assert plan.status_code == 200 and "<svg" in plan.text
    h3d = client.get(body["house3d_url"])
    assert h3d.status_code == 200 and "walls" in h3d.json()

    monkeypatch.setenv("GENFACADE_METRICS_E2E_DIR", str(tmp_path))
    url = "/api/lab/datasets/item/e2e/e2e-01"
    missing = client.get(url).json()
    assert not missing.get("sheet_svg_url") and missing["facadebench"]["status"] == "N/A"
    sheet = build.sample(0, config.load()).sheet
    target = tmp_path / "e2e-01/06_sheet.json"
    target.parent.mkdir()
    target.write_text(sheet.model_dump_json())
    e2e_detail = client.get("/api/lab/datasets/item/e2e/e2e-01")
    assert e2e_detail.status_code == 200
    e2e_body = e2e_detail.json()
    assert e2e_body["prompt"]
    assert e2e_body["spec"]["floors"] == sheet.spec.floors
    assert e2e_body["item"]["openings"] == sum(
        e.cls.value in ("window", "door", "garage_door") for f in sheet.facades for e in f.elements
    )
    assert e2e_body["facadebench"]["checks_total"] > 0
    assert client.get(e2e_body["plan_svg_url"]).status_code == 200
    assert client.get(e2e_body["sheet_svg_url"]).status_code == 200
    assert "walls" in client.get(e2e_body["house3d_url"]).json()

    assert client.get("/api/lab/datasets/item/manual/missing-house").status_code == 404
    assert client.get("/api/lab/datasets/item/unknown/x").status_code == 404
    assert client.get("/api/lab/datasets/item/manual/..secret").status_code in (400, 404)


def test_datasets_on_disk_synthetic_buildingnet_and_resplan(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    client, local_cfg = _make_client(tmp_path)
    samples_dir = local_cfg.data.paths.samples_dir

    synth = build.sample(2, local_cfg)
    store.write(synth, samples_dir)
    bnet = synth.model_copy(update={"source": Source.BUILDINGNET, "id": "bn-demo-1"})
    store.write(bnet, samples_dir)

    resplan_dir = tmp_path / "data" / "resplan"
    resplan_dir.mkdir(parents=True)
    (resplan_dir / "rp-001.json").write_text(
        json.dumps({"id": "rp-001", "rooms": 4, "area_m2": 84.5}), encoding="utf-8"
    )
    (resplan_dir / "rp-001.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<rect x="10" y="10" width="80" height="80" fill="#eee" stroke="#333"/></svg>',
        encoding="utf-8",
    )

    for src, sid in (("synthetic", synth.id), ("buildingnet", "bn-demo-1")):
        listing = client.get(f"/api/lab/datasets/items?source={src}").json()
        assert listing["source_on_disk"] is True
        assert listing["total"] == 1
        assert listing["items"][0]["id"] == sid
        det = client.get(f"/api/lab/datasets/item/{src}/{sid}")
        assert det.status_code == 200
        dbody = det.json()
        assert client.get(dbody["sheet_svg_url"]).status_code == 200
        assert client.get(dbody["plan_svg_url"]).status_code == 200
        assert "walls" in client.get(dbody["house3d_url"]).json()

    rp_list = client.get("/api/lab/datasets/items?source=resplan").json()
    assert rp_list["source_on_disk"] is True
    assert rp_list["total"] == 1
    rp_det = client.get("/api/lab/datasets/item/resplan/rp-001").json()
    assert rp_det["raw_format"] == "json"
    assert client.get(rp_det["plan_svg_url"]).status_code == 200


def test_synthetic_page_and_direct_read(tmp_path, monkeypatch):
    client, cfg = _make_client(tmp_path)
    root = cfg.data.paths.samples_dir
    sample = build.sample(2, cfg)
    path = store.write(sample, root)
    compact = sample.model_dump_json()
    path.write_text(compact)
    store.write(sample.model_copy(update={"id": "zzz"}), root)
    reads = []
    original = Path.open

    def track(file, *args, **kwargs):
        if file.parent == path.parent:
            reads.append(file)
        return original(file, *args, **kwargs)

    monkeypatch.setattr(Path, "open", track)
    url = "/api/lab/datasets/items?source=synthetic&limit=1"
    listing = client.get(url).json()
    assert listing["total"] == 2 and reads == [path]
    reads.clear()
    assert client.get(url).json() == listing and not reads
    monkeypatch.setattr(store, "ids", lambda *_: pytest.fail("detail scanned directory"))
    detail = client.get(listing["items"][0]["detail_url"]).json()
    assert reads == [path]
    assert detail["raw_text"] == compact[:40000]
    assert detail["item"]["openings"] == listing["items"][0]["openings"]


def test_resplan_nested_json(tmp_path):
    client, cfg = _make_client(tmp_path)
    houses = tmp_path / "resplan" / "houses"
    houses.mkdir(parents=True)
    (houses / "_manifest.json").write_text("{}")
    plan = build.sample(2, cfg).plan
    (houses / "resplan-42.json").write_text(json.dumps({
        "split": "train", "plan": plan.model_dump(mode="json"),
    }))
    listing = client.get("/api/lab/datasets/items?source=resplan").json()
    assert listing["total"] == 1
    card = listing["items"][0]
    assert card["split"] == "train"
    detail = client.get(card["detail_url"]).json()
    assert detail["plan_svg_url"] == card["preview_url"]
    assert "<svg" in client.get(card["preview_url"]).text


def test_stroim_sibling_images(tmp_path):
    client, _ = _make_client(tmp_path)
    folder = tmp_path / "stroim" / "100804"
    folder.mkdir(parents=True)
    (folder / "plan0-0.jpg").write_bytes(b"plan")
    images = client.get("/api/lab/datasets/item/manual/st-100804").json()["source_images"]
    assert len(images) == 1
    assert client.get(images[0]["url"]).content == b"plan"


def test_resplan_overview_uses_local_split(tmp_path):
    client, _ = _make_client(tmp_path)
    folder = tmp_path / "resplan" / "houses"
    folder.mkdir(parents=True)
    (folder / "resplan-42.json").write_text('{"split":"val"}')
    sources = client.get("/api/lab/datasets/overview").json()["sources"]
    summary = next(s for s in sources if s["id"] == "resplan")
    assert (summary["total"], summary["val"], summary["test"]) == (1, 1, 0)
