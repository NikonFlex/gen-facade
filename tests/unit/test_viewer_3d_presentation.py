"""Режим «Презентация» дома объёмом (gf#396): переключатели в шапке 3D-вида, предсцена участка,
свет и тени, снимки четырёх ракурсов. Проверяются файлы смотрелки и их синтаксис; сами картинки
смотрит хозяин глазами в смотрелке.
"""

import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.render.house3d import house_3d
from genfacade.viewer.app import STATIC, create_app

SCRIPTS = ("house3d.js", "house3d_scene.js", "house3d_texture.js", "app.js")


@pytest.fixture
def client(tmp_path):
    (tmp_path / "viewer.toml").write_text(f'[paths]\nruns_dir = "{tmp_path / "runs"}"\n')
    return TestClient(create_app(config.load(tmp_path)))


def test_prescene_script_is_served(client):
    """Отдельный модуль предсцены отдаётся смотрелкой — страница грузит его как ES-модуль."""
    res = client.get("/static/house3d_scene.js")
    assert res.status_code == 200 and "javascript" in res.headers["content-type"]
    assert "buildPrescene" in res.text


def test_presentation_controls_in_page():
    """Переключатели вида и освещения и кнопка снимков — в шапке 3D-вида, не в HTML-шаблоне:
    разметку вкладки собирает JS."""
    js = (STATIC / "house3d.js").read_text()
    for word in ("Технический", "Презентация", "День", "Закат", "4 ракурса PNG"):
        assert word in js, word
    app = (STATIC / "app.js").read_text()
    assert ".controls()" in app or "controls()" in app


def test_presentation_light_and_materials():
    """Солнце с тенями, ACES-тонмаппинг, туман и рельеф материалов — в house3d.js; газон,
    отмостка, дорожка и деревья — в house3d_scene.js."""
    js = (STATIC / "house3d.js").read_text()
    for word in ("castShadow", "PCFSoftShadowMap", "ACESFilmicToneMapping", "FogExp2",
                 "bumpMap", "MeshPhysicalMaterial", "HemisphereLight"):
        assert word in js, word
    scene = (STATIC / "house3d_scene.js").read_text()
    for word in ("buildPrescene", "offsetContour", "tree", "grassTexture", "receiveShadow"):
        assert word in scene, word


def test_presentation_settings_are_in_config(cfg):
    """Настройки режима — в config/viewer.toml, а не числами в JS: карта теней и снимок."""
    pres = cfg.viewer.house3d.presentation
    assert pres.shadow_map_px == 2048
    assert (pres.snap_width, pres.snap_height) == (1600, 1000)
    assert pres.apron_m > 0 and pres.path_width_m > 0
    assert 0 < pres.sun_day_elevation < 1.6 and 0 < pres.sun_sunset_elevation < 0.5


def test_house_data_names_material_kinds(house, cfg):
    """Вид материала (кирпич, дерево, штукатурка…) приходит из листа: по нему режим презентации
    выбирает шероховатость и рельеф — в смотрелке таблицы видов нет."""
    data = house_3d(house, cfg)
    assert data["kinds"] and set(data["kinds"].values()) <= set(cfg.library.kinds)
    assert all("material" in wall for wall in data["walls"])
    assert set(data["swatches"]) <= set(data["kinds"])


@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_parse(name):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен — синтаксис JS не проверить")
    subprocess.run([node, "--check", str(STATIC / name)], check=True)  # noqa: S603
