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


def test_schedule_translates_window_grid_and_api_drops_nullish_query() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен")
    root = Path(__file__).resolve().parents[2]
    sched_src = (root / "genfacade/viewer/static/schedule.js").read_text(encoding="utf-8")
    # Извлекаем только formatVariant без DOM-импорта /static/dom.js
    fn_start = sched_src.index("export function formatVariant")
    fn_end = sched_src.index("\n\n", fn_start)
    fn_code = sched_src[fn_start:fn_end].replace("export ", "")
    api_src = (root / "genfacade/viewer/static/gen/api.js").read_text(encoding="utf-8")
    script = f"""
{fn_code}
const labels = {{
  variant: {{ regular: "обычное" }},
  door: {{ plain: "гладкая" }},
  window_grid: {{ colonial: "колониальная", craftsman: "крафтсман" }},
}};
const a = formatVariant("regular colonial 2×2", labels);
const b = formatVariant("regular craftsman", labels);
const c = formatVariant("plain", labels);
{api_src[api_src.index("export async function readJson"):]}
globalThis.fetch = async url => ({{ok: true, json: () => url}});
const query = {{x: undefined, y: null, n: 0, flag: false, q: ""}};
const url = await api("GET", "/test", {{query}});
console.log(JSON.stringify({{ a, b, c, url }}));
"""
    out = subprocess.check_output(  # noqa: S603
        [node, "--input-type=module", "-e", script], text=True
    )
    got = json.loads(out)
    assert got["a"] == "обычное колониальная 2×2"
    assert got["b"] == "обычное крафтсман"
    assert got["c"] == "гладкая"
    assert got["url"] == "/test?n=0&flag=false&q="


def test_lab_extract_md_tables_uses_nearest_subheading(tmp_path: Path) -> None:
    from genfacade.viewer import lab

    md = tmp_path / "metrics.md"
    md.write_text(
        "## Секция\n\n"
        "**Первая таблица:**\n\n"
        "| A | B |\n|---|---|\n| 1 | 2 |\n\n"
        "### Вторая таблица\n\n"
        "| C | D |\n|---|---|\n| 3 | 4 |\n",
        encoding="utf-8",
    )
    tables = lab._extract_md_tables(md)
    assert [t["name"] for t in tables] == ["Первая таблица", "Вторая таблица"]


def test_lab_js_datasets_loader_and_md_cell() -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен")
    root = Path(__file__).resolve().parents[2]
    lab_src = (root / "genfacade/viewer/static/lab/lab.js").read_text(encoding="utf-8")
    ds_start = lab_src.index("async function renderDatasets")
    ds_await = lab_src.index("await api(", ds_start)
    assert "Загрузка датасетов" in lab_src[ds_start:ds_await]
    fn_start = lab_src.index("function renderMdCell")
    fn_end = lab_src.index("\n\nasync function renderMetrics", fn_start)
    fn_code = lab_src[fn_start:fn_end]
    script = f"""
function el(tag, attrs, ...children) {{ return `<${{tag}}>${{children.join("")}}</${{tag}}>`; }}
{fn_code}
console.log(JSON.stringify(renderMdCell("a **`bold`** and `code` tail")));
"""
    out = subprocess.check_output(  # noqa: S603
        [node, "--input-type=module", "-e", script], text=True
    )
    assert json.loads(out) == [
        "a ", "<strong><code>bold</code></strong>", " and ", "<code>code</code>", " tail"
    ]
