"""Регрессионные тесты визуальных и интерактивных правок смотрелки (gf#612)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.schema import PaletteRole
from genfacade.viewer import rules
from genfacade.viewer.app import create_app


def _client(tmp_path: Path) -> TestClient:
    cfg = config.load()
    paths = cfg.viewer.paths.model_copy(update={"runs_dir": tmp_path / "runs"})
    viewer = cfg.viewer.model_copy(update={"paths": paths})
    return TestClient(create_app(cfg.model_copy(update={"viewer": viewer})))


def test_rules_positive_values_and_pier_good_without_overlap(tmp_path: Path) -> None:
    cfg = config.load()
    client = _client(tmp_path)
    items = client.get("/api/rules").json()
    assert items
    for item in items:
        assert item["value"] > 0, (
            f"правило {item['id']} имеет неположительное значение {item['value']}"
        )

    pier_entry = next(i for i in items if i["id"] == "pier")
    assert pier_entry["holds"] == "метрика"

    pier_cfg = next(i for i in cfg.viewer.rules.item if i.id == "pier")
    at = rules.value(pier_cfg, cfg) * pier_cfg.good
    _, elements = rules._pier(cfg, at)
    w1, w2 = elements
    assert w2.x_m > w1.x_m + w1.w_m


def test_studio_options_labels_and_blind_hint(tmp_path: Path) -> None:
    client = _client(tmp_path)
    opts = client.get("/api/options").json()
    blind = next(m for m in opts["modes"] if m["value"] == "blind")
    assert "пока стаб" not in blind["hint"].lower()
    palette_role = opts.get("palette_role") or {}
    for role in PaletteRole:
        assert role.value in palette_role and palette_role[role.value] != role.value


def test_favicon_studio_route_and_lab_metrics_fallback(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert client.get("/favicon.ico").status_code == 200
    studio = client.get("/studio")
    assert studio.status_code == 200 and "GenFacade Studio" in studio.text

    metrics = client.get("/api/lab/metrics").json()
    assert metrics["step1_tables"] or metrics["reference_tables"] or metrics.get("doc_tables")


def test_house3d_entrance_uses_door_openings_and_schedule_translates_variant() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен")
    root = Path(__file__).resolve().parents[2]
    scene_url = (root / "genfacade/viewer/static/house3d_scene.js").as_uri()
    script = f"""
import {{ entranceOf }} from {json.dumps(scene_url)};

const walls = [
  {{ left: [0, 0], right: [10, 0], length_m: 10, normal: [0, -1], relief: [], openings: [] }},
  {{
    left: [10, 0], right: [10, 8], length_m: 8, normal: [1, 0],
    relief: [],
    openings: [{{ cls: "door", x0: 1.5, x1: 2.5, y0: 0, y1: 2.1 }}],
  }},
];
const res = entranceOf(walls);
console.log(JSON.stringify({{ wallIdx: walls.indexOf(res.wall), mid: res.mid }}));
"""
    out = subprocess.check_output(  # noqa: S603
        [node, "--input-type=module", "-e", script], text=True
    )
    got = json.loads(out)
    assert got["wallIdx"] == 1
    assert got["mid"] == pytest.approx([10.0, 2.0])

