"""Полный чертёж АР и векторный PDF (gf#535): лист A3, марки, выноски, ведомости, штамп, API.

Проверки идут по нашему же SVG: разбор ищет классы оформления листа, а числа берёт из
`schedule.FacadeSchedule` — марки на фасадах и строки ведомостей обязаны совпасть.
"""

import json
import re
from pathlib import Path
from xml.etree import ElementTree

import pytest
from fastapi.testclient import TestClient
from test_schedule import with_gable

from genfacade import config, pipeline
from genfacade.datasets import manual
from genfacade.render import pdf
from genfacade.render.sheet_ar import mark_label, sheet_ar_svg
from genfacade.schedule import build_schedule
from genfacade.schema import Refusal, Refused
from genfacade.viewer.app import create_app

ROOT = Path(__file__).parents[2]
COMPLEX = ROOT / "markup" / "stroim" / "st-54687.toml"


def root_of(sheet, cfg) -> ElementTree.Element:
    return ElementTree.fromstring(sheet_ar_svg(sheet, cfg, "test-house"))


def texts(root: ElementTree.Element, css: str) -> list[str]:
    return [node.text or "" for node in root.iter() if node.get("class") == css]


def cells(root: ElementTree.Element) -> list[str]:
    """Тексты ячеек таблиц: класс несёт выравнивание вторым словом."""
    return [node.text or "" for node in root.iter()
            if "ar-cell-text" in (node.get("class") or "").split()]


def inner_sheet(root: ElementTree.Element) -> ElementTree.Element:
    return next(node for node in root.iter() if node.tag.endswith("svg") and node is not root)


def test_sheet_is_a3_with_a_gost_frame(house, cfg):
    """Лист A3 альбомный 420 × 297 мм; рамка ГОСТ 21.101 — 20 мм слева, по 5 мм с других сторон."""
    root = root_of(house, cfg)
    assert root.get("viewBox") == "0 0 420 297"
    assert root.get("width") == "420mm" and root.get("height") == "297mm"
    frames = [node for node in root.iter() if "ar-frame" in (node.get("class") or "")]
    inner = next(node for node in frames if "inner" in node.get("class"))
    assert [float(inner.get(key)) for key in ("x", "y", "width", "height")] == [
        20.0, 5.0, 395.0, 287.0]


def test_rect_house_has_four_embedded_views(house, cfg):
    """Прямоугольный дом: лист фасадов встроен целиком, в нём четыре стороны."""
    root = root_of(with_gable(house), cfg)
    sheet = inner_sheet(root)
    facades = [node for node in sheet.iter() if (node.get("class") or "") == "facade"]
    assert sorted(int(node.get("data-side")) for node in facades) == [0, 1, 2, 3]


def test_complex_house_is_four_whole_orthographic_views(cfg):
    """Сложный Г-дом: четыре цельных вида, а не карточка на каждый отрезок стены."""
    sheet = manual.house(manual.read(COMPLEX), cfg.data.manual)[0].sheet
    root = root_of(sheet, cfg)
    views = [node for node in inner_sheet(root).iter() if node.get("class") == "view"]
    facades = [node for node in inner_sheet(root).iter() if node.get("class") == "facade"]
    assert len(views) == 4
    assert len(facades) == len(sheet.facades) > 4


def test_opening_marks_match_the_schedule(house, cfg):
    """Марки на фасадах 1-в-1 со спецификацией: `Ок-1`…, `Д-1`, по одной на каждый проём."""
    sheet = with_gable(house)
    root = root_of(sheet, cfg)
    marks = texts(root, "ar-mark")
    for row in build_schedule(sheet, cfg).openings:
        assert marks.count(mark_label(row.mark)) == row.count
    assert mark_label("ОК1") == "Ок-1" and mark_label("Д2") == "Д-2"


def test_callouts_number_the_finish_rows(house, cfg):
    """Кружки-выноски нумеруют ровно строки ведомости отделки: 1…N без пропусков."""
    sheet = with_gable(house)
    schedule = build_schedule(sheet, cfg)
    root = root_of(sheet, cfg)
    assert texts(root, "ar-callout-text") == [str(i) for i in range(1, len(schedule.finishes) + 1)]


def test_tables_and_wwr_are_filled_from_the_schedule(house, cfg):
    """Обе таблицы и строка WWR: подписи строк, материалы, марки, размеры и проценты."""
    sheet = with_gable(house)
    schedule = build_schedule(sheet, cfg)
    root = root_of(sheet, cfg)
    body = " ".join(cells(root))
    for row in schedule.finishes:
        assert row.label in body
    for row in schedule.openings:
        assert mark_label(row.mark) in body
        assert f"{row.width_mm}×{row.height_mm}" in body
    wwr = " ".join(texts(root, "ar-text"))
    assert all(f"{side.direction.value} {side.wwr * 100:.0f} %" in wwr
               for side in schedule.wwr_by_side)


def test_finish_table_names_materials_in_russian(house, cfg):
    """Форма 9: в колонке «Материал» — подпись вида из `drawing.toml`, а не английский id."""
    sheet = with_gable(house)
    body = cells(root_of(sheet, cfg))
    kinds = [row.kind for row in build_schedule(sheet, cfg).finishes if row.kind]
    assert kinds
    for kind in kinds:
        assert cfg.drawing.labels.kind[kind] in body
        assert kind not in body


def test_finish_table_falls_back_to_the_kind_id(house, cfg):
    """Вида нет в `[labels.kind]` — в ведомости остаётся сам id, а не пустая ячейка."""
    sheet = with_gable(house)
    kind = next(row.kind for row in build_schedule(sheet, cfg).finishes if row.kind)
    local = cfg.model_copy(deep=True)
    del local.drawing.labels.kind[kind]
    assert kind in cells(root_of(sheet, local))


def test_stamp_has_project_sheet_scale_and_author(house, cfg):
    """Штамп АР: проект, наименование листа, организация, масштаб и формат A3."""
    root = root_of(house, cfg)
    body = " ".join(texts(root, "ar-heading") + texts(root, "ar-text") + texts(root, "ar-small"))
    assert "Проект: test-house" in body
    assert "Фасады 1–4. Ведомости отделки и проёмов" in body
    assert "GenFacade · ИТМО" in body
    assert re.search(r"Масштаб 1:\d+", body)
    assert "А3 · ГОСТ 21.101" in body


def test_pdf_without_browser_is_a_refusal(monkeypatch, house, cfg):
    """Нет Chrome — отказ NO_PDF_BROWSER, а не пустой файл и не 500 без причины."""
    monkeypatch.setattr(pdf, "browser_path", lambda: None)
    with pytest.raises(Refused) as exc:
        pdf.svg_to_pdf(sheet_ar_svg(house, cfg))
    assert exc.value.code is Refusal.NO_PDF_BROWSER


@pytest.mark.slow
@pytest.mark.skipif(pdf.browser_path() is None, reason="нет Chrome для печати PDF")
def test_pdf_is_a3_landscape_vector(house, cfg):
    """PDF — настоящий векторный A3 альбомный: размер страницы в точках совпадает с 420 × 297 мм."""
    data = pdf.svg_to_pdf(sheet_ar_svg(with_gable(house), cfg))
    assert data.startswith(b"%PDF-") and len(data) > 5000
    box = re.search(rb"/MediaBox \[0 0 ([\d.]+) ([\d.]+)\]", data)
    assert box is not None
    assert float(box[1]) == pytest.approx(420 / 25.4 * 72, abs=2.0)
    assert float(box[2]) == pytest.approx(297 / 25.4 * 72, abs=2.0)


def _client(tmp_path: Path, house) -> tuple[TestClient, Path]:
    """Смотрелка на временной папке и прогон с готовым листом (без шагов конвейера)."""
    site = tmp_path / "cfg"
    site.mkdir()
    runs = tmp_path / "runs"
    folder = runs / "run-ar"
    folder.mkdir(parents=True)
    (site / "viewer.toml").write_text(f'[paths]\nruns_dir = "{runs}"\nplans_dirs = []\n')
    (site / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    cfg = config.load(site)
    (folder / pipeline.SHEET_JSON).write_text(house.model_dump_json())
    (folder / pipeline.META).write_text(json.dumps(
        {"steps": [], "sheet_json": pipeline.SHEET_JSON}))
    return TestClient(create_app(cfg)), folder


def test_ar_svg_and_pdf_endpoints(tmp_path, house):
    """Смотрелка отдаёт лист АР как SVG и скачивает PDF с именем прогона."""
    client, folder = _client(tmp_path, house)
    svg = client.get(f"/api/runs/{folder.name}/ar.svg")
    assert svg.status_code == 200
    assert svg.headers["content-type"].startswith("image/svg+xml")
    assert "ar-stamp" in svg.text
    if pdf.browser_path() is None:
        refused = client.get(f"/api/runs/{folder.name}/sheet.pdf")
        assert refused.status_code == 503
        assert refused.json()["detail"]["code"] == Refusal.NO_PDF_BROWSER
        return
    got = client.get(f"/api/runs/{folder.name}/sheet.pdf")
    assert got.status_code == 200
    assert got.headers["content-type"] == "application/pdf"
    assert got.headers["content-disposition"] == (
        f'attachment; filename="{folder.name}-ar.pdf"')
    assert got.content.startswith(b"%PDF-")


def test_run_without_sheet_is_refused(tmp_path, house):
    """У прогона нет листа — 404 с кодом отказа NO_SHEET, а не пустой чертёж."""
    client, folder = _client(tmp_path, house)
    empty = folder.parent / "empty-run"
    empty.mkdir()
    (empty / pipeline.META).write_text(json.dumps({"steps": []}))
    for name in ("ar.svg", "sheet.pdf"):
        got = client.get(f"/api/runs/{empty.name}/{name}")
        assert got.status_code == 404
        assert got.json()["detail"]["code"] == Refusal.NO_SHEET
