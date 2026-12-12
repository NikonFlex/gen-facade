"""Режим «Презентация» дома объёмом (gf#396): переключатели в шапке 3D-вида, предсцена участка,
свет и тени, снимки четырёх ракурсов. Проверяются файлы смотрелки и их синтаксис; сами картинки
смотрит хозяин глазами в смотрелке.
"""

import json
import re
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient
from simple_house import SIMPLE

from genfacade import config
from genfacade.render.house3d import house_3d
from genfacade.schema import GroundCover, Mode, Surface, TreeKind
from genfacade.viewer.app import STATIC, create_app

SCRIPTS = ("house3d.js", "house3d_scene.js", "house3d_texture.js", "app.js")
PLAN_RUN = {"plan": SIMPLE.stem, "text": "A simple one-storey house.", "mode": Mode.BLIND}
STYLES = ("classic", "modern", "scandinavian", "barnhouse", "chalet", "russian",
          "russian_timber", "american", "craftsman", "prairie", "mediterranean", "english")


@pytest.fixture
def client(tmp_path):
    cfg = config.load()
    cfg = cfg.model_copy(update={
        "viewer": cfg.viewer.model_copy(update={
            "paths": cfg.viewer.paths.model_copy(update={
                "runs_dir": tmp_path / "runs",
                "plans_dirs": [SIMPLE.parent],
            }),
        }),
        "data": cfg.data.model_copy(update={
            "paths": cfg.data.paths.model_copy(update={"samples_dir": tmp_path / "samples"}),
        }),
    })
    return TestClient(create_app(cfg))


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
    отмостка, дорожка и деревья — в house3d_scene.js; вырезы проёмов с откосами, рамой и
    3D-стеклом — по `openings` стены (gf#534)."""
    js = (STATIC / "house3d.js").read_text()
    for word in ("castShadow", "PCFSoftShadowMap", "ACESFilmicToneMapping", "FogExp2",
                 "bumpMap", "normalMap", "roughnessMap", "MeshPhysicalMaterial", "HemisphereLight",
                 "openings", "reveal_m", "glazing", "clearcoat"):
        assert word in js, word
    scene = (STATIC / "house3d_scene.js").read_text()
    for word in ("buildPrescene", "offsetContour", "tree", "grassTexture", "receiveShadow",
                 "normalTexture", "roughnessTexture"):
        assert word in scene, word


def test_presentation_surfaces_are_matte():
    """gf#529, хозяин 11.12.2026: «материалы все бликуют». Штукатурка, бетон, кирпич, камень,
    дерево, сайдинг и черепица в презентации матовые (roughness ≥ 0.80, metalness 0), лёгкий
    отблеск остаётся только у металла. Значения берём из живого `surfaceOf`, а не из текста."""
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен — таблицу рельефов не прочитать")
    matte = ["plaster", "concrete", "brick", "brick_1_5", "brick_long", "clinker", "stone",
             "ashlar", "wood", "log", "blockhouse", "imitation_timber", "board_batten",
             "board_batten_narrow", "siding", "siding_narrow", "siding_wide", "siding_dutch",
             "tile_roof", "shingle_roof", "ondulin"]
    kinds = [*matte, "metal"]
    script = "\n".join([
        f"import {{ surfaceOf }} from {json.dumps((STATIC / 'house3d_texture.js').as_uri())};",
        f"const kinds = {json.dumps(kinds)};",
        "console.log(JSON.stringify(Object.fromEntries(kinds.map((k) => [k, surfaceOf(k)]))));",
    ])
    got = subprocess.run([node, "--input-type=module", "-e", script],  # noqa: S603
                         check=True, capture_output=True, text=True)
    surfaces = json.loads(got.stdout)
    for kind in matte:
        assert surfaces[kind]["roughness"] >= 0.80, kind
        assert surfaces[kind]["metalness"] == 0, kind
    metal = surfaces["metal"]
    assert 0.40 <= metal["roughness"] <= 0.50
    assert 0.45 <= metal["metalness"] <= 0.60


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


def test_every_style_has_its_own_biome(cfg):
    """Окружение 3D-презентации (gf#560): у каждого из 12 стилей своя запись [house3d.environments],
    подписи русские, деревья и покрытия — из закрытых наборов."""
    envs = cfg.viewer.house3d.environments
    assert set(cfg.styles.styles) == set(STYLES)
    for name, rule in cfg.styles.styles.items():
        assert rule.environment in envs, name
    assert len({rule.environment for rule in cfg.styles.styles.values()}) == len(STYLES)
    assert cfg.viewer.house3d.environment_default in envs
    for env in envs.values():
        assert re.search(r"[А-Яа-яЁё]", env.title), env.title
        assert env.trees and set(env.trees) <= set(TreeKind)
        assert env.ground_kind in GroundCover
        assert env.path_kind in Surface and env.apron_kind in Surface


def test_house_data_carries_style_and_environment(house, cfg):
    """Ответ дома объёмом называет стиль и окружение — по ним смотрелка ставит биом."""
    data = house_3d(house, cfg)
    assert data["style"] == house.spec.style
    assert data["environment"] == cfg.styles.styles[house.spec.style].environment


def test_viewer_options_list_environment_titles(client, cfg):
    """Переключатель среды берёт подписи из конфига: таблица окружений, «Авто» и «Среда» — в ответе
    смотрелки, а не в JS."""
    house3d = client.get("/api/options").json()["house3d"]
    assert set(house3d["environments"]) == set(cfg.viewer.house3d.environments)
    assert all(env["title"] and re.search(r"[А-Яа-яЁё]", env["title"])
               for env in house3d["environments"].values())
    assert house3d["environment_label"] == "Среда"
    assert house3d["environment_auto"] == "Авто (по стилю)"


def test_restyle_follows_style_in_auto_environment(client, cfg):
    """«Переодеть дом» в режиме «Авто»: дом объёмом приходит с окружением нового стиля."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    res = client.post(f"/api/runs/{run_id}/restyle", json={"style": "chalet", "palette_seed": 4})
    assert res.status_code == 200
    house3d = res.json()["house3d"]
    assert house3d["style"] == "chalet"
    assert house3d["environment"] == cfg.styles.styles["chalet"].environment
    assert house3d["environment"] != cfg.styles.styles["modern"].environment


@pytest.mark.parametrize("name", SCRIPTS)
def test_scripts_parse(name):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node не установлен — синтаксис JS не проверить")
    subprocess.run([node, "--check", str(STATIC / name)], check=True)  # noqa: S603
