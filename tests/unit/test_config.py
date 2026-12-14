import pytest
from pydantic import ValidationError

from genfacade import config
from genfacade.render.svg import sheet_svg
from genfacade.schema import FacadeSheet


def test_user_toml_overrides_one_key(tmp_path, cfg):
    (tmp_path / "sheet.toml").write_text("[levels]\noffset_m = 3.0\n")
    user = config.load(tmp_path)
    assert user.sheet.levels.offset_m == 3.0
    # остальное — из умолчаний
    assert user.sheet.levels.shelf_left_m == cfg.sheet.levels.shelf_left_m
    assert user.library == cfg.library


def test_later_user_folder_overrides_earlier(tmp_path, cfg):
    """Папка машины и поверх — настройки этапа (tools/retrain.sh): ключ второй перекрывает
    первую, остальные ключи первой остаются."""
    machine, stage = tmp_path / "machine", tmp_path / "stage"
    machine.mkdir()
    stage.mkdir()
    (machine / "train.toml").write_text("[model]\nlayers = 1\n\n[fit]\nepochs = 7\nbatch = 4\n")
    (stage / "train.toml").write_text("[fit]\nepochs = 2\n")
    train = config.load(machine, stage).train
    assert (train.model.layers, train.fit.epochs, train.fit.batch) == (1, 2, 4)
    assert train.model.width == cfg.train.model.width


def test_typo_in_user_toml_rejected(tmp_path):
    (tmp_path / "sheet.toml").write_text("[levels]\nofset_m = 3.0\n")
    with pytest.raises(ValidationError, match="ofset_m"):
        config.load(tmp_path)


def test_user_css_goes_after_defaults(tmp_path, cfg):
    (tmp_path / "sheet.css").write_text(".ground { stroke-width: 0.2px; }")
    css = config.load(tmp_path).css
    assert css.startswith(cfg.css) and css.rstrip().endswith(".ground { stroke-width: 0.2px; }")


def test_material_color_from_library(raw_house, cfg):
    # В палитре дома цвет не задан — берётся цвет вида из библиотеки.
    assert raw_house["spec"]["materials"][1] == {"id": "plinth", "kind": "concrete", "color": None}
    sheet = FacadeSheet.model_validate(raw_house)
    assert f'fill="{cfg.library.kinds["concrete"]}"' in sheet_svg(sheet, cfg)


def test_unknown_kind_without_color_rejected(raw_house, cfg):
    raw_house["spec"]["materials"][1] = {"id": "plinth", "kind": "unobtainium"}
    sheet = FacadeSheet.model_validate(raw_house)
    with pytest.raises(ValueError, match="unobtainium"):
        sheet_svg(sheet, cfg)


def test_drawing_overrides_legacy_viewer_settings(tmp_path):
    machine, stage = tmp_path / "machine", tmp_path / "stage"
    machine.mkdir()
    stage.mkdir()
    (machine / "viewer.toml").write_text('[house3d]\nriser_m = 0.19\n[labels.role]\nmain = "Стена"')
    (stage / "drawing.toml").write_text("[house3d]\nriser_m = 0.15")
    drawing = config.load(machine, stage).drawing
    assert drawing.house3d.riser_m == 0.15
    assert drawing.labels.role["main"] == "Стена"
