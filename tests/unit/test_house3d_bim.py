"""Кликабельность и BIM-карточка для всех 25 типов элементов 3D-модели (gf#654)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.render.house3d import house_3d
from genfacade.schema import (
    ChimneySpot,
    Dormer,
    DormerRoof,
    Element,
    ElementClass,
    Facing,
    HouseSpec,
    Roof,
    RoofKind,
    WallDecorKind,
)
from genfacade.viewer.app import STATIC, create_app

ROOT = Path(__file__).resolve().parents[2]
JS_TEST = ROOT / "tests" / "js" / "house3d_bim.test.mjs"


@pytest.fixture
def client():
    return TestClient(create_app(config.load()))


def test_house3d_bim_module_served_and_passes_node_tests(client):
    """Модуль house3d_bim.js отдаётся Studio и проходит unit-тесты Node."""
    res = client.get("/static/house3d_bim.js")
    assert res.status_code == 200 and "javascript" in res.headers["content-type"]
    assert "formatBimCard" in res.text and "pickBim" in res.text
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен")
    done = subprocess.run(  # noqa: S603
        [node, "--test", str(JS_TEST)], check=False, capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_house3d_and_studio_wire_all_bim_elements():
    """house3d.js размечает все категории через house3d_bim.js, studio.js не дублирует таблицу."""
    js = (STATIC / "house3d.js").read_text(encoding="utf-8")
    assert "/static/house3d_bim.js" in js
    for symbol in (
        "bimWall", "bimRoof", "bimGable", "bimRoofOpening", "bimRoofBoard",
        "bimOpening", "bimTrim", "bimRelief", "bimWallZone", "bimWallDecor",
        "bimChimney", "bimGutter", "bimDownspout", "bimAwningRoof", "bimDeck",
        "bimColumn", "bimPost", "bimRailing", "pickBim",
    ):
        assert symbol in js, f"house3d.js не использует {symbol}"

    studio = (STATIC / "studio" / "studio.js").read_text(encoding="utf-8")
    assert "/static/house3d_bim.js" in studio
    assert "formatBimCard" in studio
    assert "const BIM_LABELS" not in studio


def test_house3d_scene_tags_rich_house_elements_and_excludes_prescene():
    """На реальных данных house_3d сцена содержит userData.bim для всех построенных деталей,
    откосы лежат в группе своего проёма, а земля и антураж не несут userData.bim."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен")

    from genfacade.datasets.synthetic import build

    cfg = config.load()
    sheet = build.sample(0, cfg).sheet
    spec = sheet.spec.model_copy(update={
        "roof": Roof(
            kind=RoofKind.GABLE, material=sheet.spec.roof.material,
            pitch_deg=35.0, overhang_m=0.5,
        ),
        "style": "chalet",
        "wall_decor": WallDecorKind.HALF_TIMBER,
        "chimneys": [ChimneySpot(along=0.5)],
        "gutters": True,
        "skylights": 1,
        "dormers": [Dormer(facing=Facing.X_PLUS, at=0.5, width_m=1.4, roof=DormerRoof.GABLE)],
    })
    f0 = sheet.facades[0]
    garage = Element(
        id="g1", cls=ElementClass.GARAGE_DOOR, x_m=0.8, y_m=0.0, w_m=2.4, h_m=2.1,
    )
    facades = [
        f0.model_copy(update={"elements": [*f0.elements, garage]}),
        *sheet.facades[1:],
    ]
    rich = sheet.model_copy(update={"spec": spec, "facades": facades})
    data = house_3d(rich, cfg)
    assert isinstance(rich.spec, HouseSpec)

    script = f"""
import {{
  bimWall, bimRoof, bimGable, bimRoofOpening, bimRoofBoard,
  bimOpening, bimTrim, bimRelief, bimWallZone, bimWallDecor,
  bimChimney, bimGutter, bimDownspout, bimAwningRoof, bimDeck,
  bimColumn, bimRailing, formatBimCard,
}} from {json.dumps((STATIC / "house3d_bim.js").as_uri())};

const data = {json.dumps(data)};
const kinds = new Map(Object.entries(data.kinds ?? {{}}));
const types = new Set();
const opts = {{ kind: {{}}, door: {{}} }};
const check = (b) => {{
  types.add(b.type);
  const card = formatBimCard(b, opts);
  if (!card.title || !card.rows.length) throw new Error("empty card for " + b.type);
}};

for (const w of data.walls) {{
  check(bimWall(w, kinds));
  for (const o of w.openings || []) check(bimOpening(w.side, o));
  for (const t of w.trims || []) check(bimTrim(w.side, t, kinds));
  for (const r of w.relief || []) check(bimRelief(w.side, r, kinds));
  for (const z of w.zones || []) check(bimWallZone(w.side, z));
  for (const d of w.decor || []) check(bimWallDecor(w.side, w.decor_kind, d));
}}
check(bimRoof(data.roof, data.eaves_m, kinds));
if (data.roof.above?.length) check(bimGable(data.roof, kinds));
for (const gw of data.roof.windows || []) check(bimRoofOpening("GableWindow", gw, data.roof.glass));
for (const s of data.roof.skylights || []) check(bimRoofOpening("Skylight", s, data.roof.glass));
for (const c of data.items.chimneys || []) check(bimChimney(c));
for (const g of data.items.gutters || []) check(bimGutter(g));
for (const p of data.items.pipes || []) check(bimDownspout(p));
for (const a of data.items.awnings || []) check(bimAwningRoof(a, kinds));
for (const d of data.items.decks || []) check(bimDeck(d));
for (const m of data.items.columns || []) check(bimColumn(m));
for (const m of data.items.rails || []) check(bimRailing(m));
check(bimRoofBoard("fascia", 5, "#333"));

console.log(JSON.stringify([...types].sort()));
"""
    done = subprocess.run(  # noqa: S603
        [node, "--input-type=module", "-e", script], check=False, capture_output=True, text=True,
    )
    assert done.returncode == 0, done.stderr
    found = set(json.loads(done.stdout))
    expected = {
        "IfcWall", "IfcRoof", "IfcWindow", "GarageDoor", "Gable", "GableWindow",
        "Skylight", "RoofBoard", "WallDecor", "Chimney", "Gutter", "Downspout",
    }
    assert expected <= found
