"""«Переодеть дом» (gf#527): рестайлинг не смещает геометрию проёмов и не ломает лист и 3D.

Инвариант — координаты `(x_m, y_m, w_m, h_m)` всех окон, дверей и гаражных ворот после смены
стиля совпадают с исходными до `EPS`; палитра проходит балл гармонии, а API смотрелки отдаёт
готовые SVG, дом объёмом и сводку.
"""

import json

import pytest
from fastapi.testclient import TestClient
from simple_house import SIMPLE

from genfacade import color_harmony, config, pipeline, restyle
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    EPS,
    OPENINGS,
    ElementClass,
    Mode,
    PaletteRole,
    Refusal,
    RoofKind,
    VariantKind,
    WindowGrid,
)
from genfacade.viewer.app import create_app

STYLES = sorted(config.load().styles.styles)
PLAN_RUN = {"plan": SIMPLE.stem, "text": "A simple one-storey house with a gable roof.",
            "mode": Mode.BLIND}


def _openings(sheet):
    """Проёмы листа: id → прямоугольник; выведенные элементы (подоконники, ставни) не в счёт."""
    return {e.id: (e.x_m, e.y_m, e.w_m, e.h_m) for f in sheet.facades
            for e in f.elements if e.cls in OPENINGS}


def _windows(sheet):
    """Элементы-окна всех сторон: тип проёма и переплёт после рестайлинга."""
    found = (e for f in sheet.facades for e in f.elements)
    return [e for e in found if e.cls is ElementClass.WINDOW]


@pytest.mark.parametrize("style", STYLES)
def test_all_styles_keep_opening_geometry(house, cfg, style):
    before = _openings(house)
    new, harmony = restyle.restyle_sheet(house, cfg, style=style, palette_seed=5)
    after = _openings(new)
    assert set(after) == set(before)
    for name, box in before.items():
        assert after[name] == pytest.approx(box, abs=EPS), name
    assert harmony >= color_harmony.MIN_SCORE
    assert all(m.color and m.color.startswith("#") for m in new.spec.materials)
    assert "data-cls" in sheet_svg(new, cfg)
    assert house_3d(new, cfg)["walls"]


def _gabled(house):
    """Тот же лист под скатной крышей: у плоской из конвейера уклона и свесов быть не может."""
    roof = house.spec.roof.model_copy(update={"kind": RoofKind.GABLE, "pitch_deg": 30.0,
                                              "overhang_m": 0.4, "gable_overhang_m": 0.3})
    return house.model_copy(update={"spec": house.spec.model_copy(update={"roof": roof})})


def test_pitched_roof_takes_explicit_pitch_and_style_overhang(house, cfg):
    new, _ = restyle.restyle_sheet(_gabled(house), cfg, style="classic", palette_seed=1,
                                   pitch_deg=40.0, overhang_m=0.75)
    styled = cfg.styles.styles["classic"]
    assert new.spec.roof.kind is RoofKind.GABLE
    assert new.spec.roof.pitch_deg == 40.0
    assert new.spec.roof.overhang_m == 0.75
    assert new.spec.roof.gable_overhang_m == styled.gable_overhang_m


def test_flat_roof_has_no_pitch_or_overhang(house, cfg):
    new, _ = restyle.restyle_sheet(house, cfg, style="classic", palette_seed=1,
                                   pitch_deg=40.0, overhang_m=0.75)
    assert new.spec.roof.kind is RoofKind.FLAT
    assert new.spec.roof.pitch_deg == 0.0
    assert new.spec.roof.overhang_m == 0.0
    assert new.spec.roof.gable_overhang_m == 0.0


def test_arch_fan_makes_regular_windows_arched(house, cfg):
    new, _ = restyle.restyle_sheet(house, cfg, style="mediterranean", palette_seed=0,
                                   window_grid=WindowGrid.ARCH_FAN)
    windows = _windows(new)
    assert windows
    assert all(w.variant.kind is VariantKind.ARCH for w in windows)
    assert all(w.variant.muntin is WindowGrid.ARCH_FAN for w in windows)


def test_arch_fan_keeps_panoramic_window(house, cfg):
    sheet = house.model_copy(deep=True)
    window = _windows(sheet)[0]
    window.variant = window.variant.model_copy(update={"kind": VariantKind.PANORAMIC})
    restyled, _ = restyle.restyle_sheet(sheet, cfg, style="mediterranean", palette_seed=0,
                                        window_grid=WindowGrid.ARCH_FAN)
    kept = next(e for e in _windows(restyled) if e.id == window.id)
    assert kept.variant.kind is VariantKind.PANORAMIC


def test_explicit_trim_kinds_win_over_style(house, cfg):
    new, _ = restyle.restyle_sheet(house, cfg, style="modern", palette_seed=0,
                                   door="double", shutters="louvered", casing="wide")
    assert (new.spec.trim.door, new.spec.trim.shutters, new.spec.trim.casing) == (
        "double", "louvered", "wide")


@pytest.mark.parametrize("style", STYLES)
def test_style_sets_the_material_kinds(house, cfg, style):
    """Вид материала каждой роли — из палитры выбранного стиля, а не прежний (gf#541)."""
    new, _ = restyle.restyle_sheet(house, cfg, style=style, palette_seed=5)
    palette = cfg.styles.styles[style].palette
    for material in new.spec.materials:
        assert material.kind in palette[PaletteRole(material.id)], material.id


def test_modern_theme_restricts_compatible_material_kinds(house, cfg):
    """Тема «монохром графит + светлая штукатурка» не получает дерево на акцент, а «белый куб +
    планкен» всегда получает дерево на акцент (совместимость темы и материала)."""
    themes = cfg.styles.styles["modern"].theme
    monochrome = next(t for t in themes if "светлая штукатурка" in t.name)
    planken = next(t for t in themes if "планкен" in t.name)
    assert monochrome.kinds[PaletteRole.ACCENT] == ["plaster", "stone"]
    assert planken.kinds[PaletteRole.ACCENT] == ["wood"]

    seen_mono, seen_plank = False, False
    for seed in range(60):
        new, _ = restyle.restyle_sheet(house, cfg, style="modern", palette_seed=seed)
        mats = {PaletteRole(m.id): m for m in new.spec.materials}
        main_hex = (mats[PaletteRole.MAIN].color or "").lstrip("#")
        acc_hex = (mats[PaletteRole.ACCENT].color or "").lstrip("#")
        main_l = sum(int(main_hex[i:i + 2], 16) for i in (0, 2, 4)) / 3
        acc_l = sum(int(acc_hex[i:i + 2], 16) for i in (0, 2, 4)) / 3
        if main_l < 110 and acc_l > 200:
            seen_mono = True
            assert mats[PaletteRole.ACCENT].kind in {"plaster", "stone"}
        if main_l > 215 and acc_l < 160:
            seen_plank = True
            assert mats[PaletteRole.ACCENT].kind == "wood"
    assert seen_mono and seen_plank


def _with_kind(sheet, kind: str):
    """Дом с заданным видом основного материала — как после генерации с другим стилем."""
    spec = sheet.spec.model_copy(update={"materials": [
        m.model_copy(update={"kind": kind}) if m.id == PaletteRole.MAIN else m
        for m in sheet.spec.materials]})
    return sheet.model_copy(update={"spec": spec})


def _reveals(sheet, cfg) -> list[float]:
    return [o["reveal_m"] for wall in house_3d(sheet, cfg)["walls"] for o in wall["openings"]]


def test_style_changes_wall_kind_and_the_3d_reveal(house, cfg):
    """Дерево → английский кирпич: kind стены меняется, и 3D сразу берёт глубокий откос (gf#541)."""
    wooden = _with_kind(house, "wood")
    new, _ = restyle.restyle_sheet(wooden, cfg, style="english", palette_seed=3)
    main = next(m for m in new.spec.materials if m.id == PaletteRole.MAIN)
    assert main.kind in cfg.styles.styles["english"].palette[PaletteRole.MAIN]
    assert main.kind != "wood"
    assert set(_reveals(wooden, cfg)) == {cfg.drawing.house3d.reveal_m.kinds["wood"]}
    assert set(_reveals(new, cfg)) == {cfg.drawing.house3d.reveal_m.kinds[main.kind]}


@pytest.fixture
def client(tmp_path):
    (tmp_path / "viewer.toml").write_text(
        f'[paths]\nruns_dir = "{tmp_path / "runs"}"\nplans_dirs = ["{SIMPLE.parent}"]\n')
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    return TestClient(create_app(config.load(tmp_path)))


def _new_run(client) -> str:
    return client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]


def test_restyle_options_list_styles_and_choices(client):
    got = client.get("/api/restyle/options").json()
    assert {s["value"] for s in got["styles"]} == set(STYLES)
    assert all(s["title"] for s in got["styles"])
    assert {g["value"] for g in got["window_grid"]} == set(WindowGrid)
    assert all(item["title"] for key in ("window_grid", "door", "shutters", "casing")
               for item in got[key])
    assert "none" in {item["value"] for item in got["shutters"]}
    assert "none" in {item["value"] for item in got["casing"]}


def test_restyle_endpoint_returns_sheet_and_house(client):
    run_id = _new_run(client)
    res = client.post(f"/api/runs/{run_id}/restyle",
                      json={"style": "chalet", "palette_seed": 4, "window_grid": "arch_fan"})
    assert res.status_code == 200
    got = res.json()
    assert got["svg"].startswith("<svg") and "data-cls" in got["svg"]
    assert got["house3d"]["walls"]
    assert got["harmony_score"] >= color_harmony.MIN_SCORE
    assert got["accent_trim"].startswith("#") and got["palette"]
    assert got["spec_summary"]["style"] == "chalet"


@pytest.mark.slow
def test_restyle_save_writes_run_files(client, tmp_path):
    run_id = _new_run(client)
    folder = tmp_path / "runs" / run_id
    before = (folder / pipeline.SHEET_JSON).read_text()
    got = client.post(f"/api/runs/{run_id}/restyle",
                      json={"style": "american", "palette_seed": 2, "save": True}).json()
    saved = json.loads((folder / pipeline.SHEET_JSON).read_text())
    assert saved["spec"]["style"] == "american"
    assert (folder / pipeline.SHEET_JSON).read_text() != before
    assert (folder / pipeline.SHEET).read_text() == got["svg"]


def test_restyle_unknown_style_is_invalid_request(client):
    run_id = _new_run(client)
    res = client.post(f"/api/runs/{run_id}/restyle", json={"style": "nope"})
    assert res.status_code == 422
    assert res.json()["detail"]["code"] == Refusal.INVALID_REQUEST
