"""Ведомости фасадов (gf#528): проёмы по ГОСТ 21.501, отделка в м² и WWR по сторонам света.

Аналитические значения — по плану и параметрам дома, а не по тому же коду: площадь стен,
проёмов и стекла считаются из сторон, карниза и прямоугольников элементов листа.
"""

import csv
import io
import math

import pytest
from fastapi.testclient import TestClient
from simple_house import SIMPLE

from genfacade import config
from genfacade.schedule import build_schedule, schedule_csv
from genfacade.schema import (
    OPENINGS,
    ElementClass,
    FinishRole,
    Mode,
    Refusal,
    RoofKind,
    WorldSide,
)
from genfacade.viewer.app import create_app

PLAN_RUN = {"plan": SIMPLE.stem, "text": "A simple one-storey house.", "mode": Mode.BLIND}
PITCH_DEG = 30.0


def _schedule_client(tmp_path) -> TestClient:
    runs, samples = tmp_path / "runs", tmp_path / "samples"
    (tmp_path / "viewer.toml").write_text(
        f'[paths]\nruns_dir = "{runs}"\nplans_dirs = ["{SIMPLE.parent}"]\n'
    )
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{samples}"\n')
    return TestClient(create_app(config.load(tmp_path)))


def with_gable(sheet):
    """Тот же дом, но с двускатной крышей: появляются фронтоны над короткими стенами."""
    roof = sheet.spec.roof.model_copy(update={"kind": RoofKind.GABLE, "pitch_deg": PITCH_DEG})
    return sheet.model_copy(update={"spec": sheet.spec.model_copy(update={"roof": roof})})


def finished(schedule, role: FinishRole) -> float:
    return sum(row.area_m2 for row in schedule.finishes if row.role is role)


def wall_finish(schedule) -> float:
    """Отделка стен без кровли — сходится со стенами минус проёмы."""
    return sum(row.area_m2 for row in schedule.finishes if row.role is not FinishRole.ROOF)


def wall_area(sheet) -> float:
    return sum(f.side.length_m * sheet.spec.eaves_m for f in sheet.facades)


def opening_area(sheet) -> float:
    return sum(e.w_m * e.h_m for f in sheet.facades for e in f.elements if e.cls in OPENINGS)


def glass_area(sheet) -> float:
    return sum(e.w_m * e.h_m for f in sheet.facades for e in f.elements
               if e.cls is ElementClass.WINDOW)


def plinth_area(sheet) -> float:
    """Цоколь — по периметру стен: во всю длину стены и на высоту цоколя."""
    return sum(f.side.length_m for f in sheet.facades) * sheet.spec.plinth_m


def test_rect_house_areas_counts_and_wwr(house, cfg):
    """Прямоугольный дом: отделка — стены минус проёмы, марки считают те же окна и двери, WWR —
    стекло к стенам по сторонам света и по дому."""
    schedule = build_schedule(house, cfg)
    wall, holes, glass = wall_area(house), opening_area(house), glass_area(house)
    assert schedule.total_wall_area_m2 == pytest.approx(wall)
    assert schedule.total_glass_area_m2 == pytest.approx(glass, abs=1e-3)
    assert schedule.total_wwr == pytest.approx(glass / wall, abs=1e-4)
    assert wall_finish(schedule) == pytest.approx(wall - holes, abs=1e-2)
    assert finished(schedule, FinishRole.PLINTH) == pytest.approx(plinth_area(house), abs=1e-3)
    windows = [row for row in schedule.openings if row.cls is ElementClass.WINDOW]
    doors = [row for row in schedule.openings if row.cls is ElementClass.DOOR]
    assert sum(row.count for row in windows) == sum(
        e.cls is ElementClass.WINDOW for f in house.facades for e in f.elements)
    assert sum(row.count for row in doors) == sum(
        e.cls is ElementClass.DOOR for f in house.facades for e in f.elements)
    assert [row.mark for row in windows] == [f"ОК{i}" for i in range(1, len(windows) + 1)]
    assert [row.mark for row in doors] == [f"Д{i}" for i in range(1, len(doors) + 1)]
    assert windows[0].total_area_m2 >= windows[-1].total_area_m2


def test_wwr_by_world_side(house, cfg):
    """WWR по стороне света: стена и стекло той стороны, куда смотрит её наружная нормаль."""
    schedule = build_schedule(house, cfg)
    rows = {row.direction: row for row in schedule.wwr_by_side}
    assert [row.direction for row in schedule.wwr_by_side] == list(WorldSide)
    for side in WorldSide:
        facades = [f for f in house.facades if WorldSide.of(f.side.orientation) is side]
        assert rows[side].wall_area_m2 == pytest.approx(
            sum(f.side.length_m * house.spec.eaves_m for f in facades), abs=1e-3)
        assert rows[side].glass_area_m2 == pytest.approx(
            sum(e.w_m * e.h_m for f in facades for e in f.elements
                if e.cls is ElementClass.WINDOW), abs=1e-3)
        assert rows[side].wwr == pytest.approx(rows[side].glass_area_m2 / rows[side].wall_area_m2,
                                               abs=1e-4)
    south = next(f for f in house.facades if f.side.has_entrance)
    assert rows[WorldSide.of(south.side.orientation)].glass_area_m2 > 0


def test_same_size_openings_are_one_mark(house, cfg):
    """Два одинаковых окна — один типоразмер: одна марка, количество два, площадь за оба."""
    facade = house.facades[0]
    window = next(e for e in facade.elements if e.cls is ElementClass.WINDOW)
    twin = window.model_copy(update={"id": f"{window.id}_2"})
    sheet = house.model_copy(update={"facades": [
        facade.model_copy(update={"elements": [*facade.elements, twin]}), *house.facades[1:]]})
    size = (round(window.w_m * 1000), round(window.h_m * 1000))
    rows = [row for row in build_schedule(sheet, cfg).openings
            if (row.width_mm, row.height_mm) == size]
    assert len(rows) == 1 and rows[0].count == 2
    assert rows[0].total_area_m2 == pytest.approx(rows[0].area_m2 * 2, abs=1e-3)


def test_gable_house_adds_gables_and_sloped_roof(house, cfg):
    """Дом с фронтоном: треугольники над карнизом — в основную отделку и в площадь стен, кровля —
    по скату, а не по пятну застройки; акцентная зона остаётся вырезом в основной."""
    schedule = build_schedule(with_gable(house), cfg)
    short = min(f.side.length_m for f in house.facades)
    long = max(f.side.length_m for f in house.facades)
    rise = short / 2 * math.tan(math.radians(PITCH_DEG))
    gables = 2 * short * rise / 2
    footprint = short * long
    assert schedule.total_wall_area_m2 == pytest.approx(wall_area(house) + gables, abs=1e-3)
    assert finished(schedule, FinishRole.PLINTH) == pytest.approx(plinth_area(house), abs=1e-3)
    assert finished(schedule, FinishRole.ACCENT) > 0
    roof = next(row for row in schedule.finishes if row.role is FinishRole.ROOF)
    assert roof.area_m2 == pytest.approx(footprint / math.cos(math.radians(PITCH_DEG)), abs=1e-2)
    assert roof.color.startswith("#") and roof.kind
    assert wall_finish(schedule) == pytest.approx(
        schedule.total_wall_area_m2 - opening_area(house), abs=1e-2)


def test_csv_has_three_sections_and_excel_numbers(house, cfg):
    """CSV: BOM, три раздела, марки по порядку ведомости, десятичная запятая и итог WWR."""
    schedule = build_schedule(house, cfg)
    text = schedule_csv(schedule)
    assert text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(text.removeprefix("\ufeff")), delimiter=";"))
    assert [row[0] for row in rows if len(row) == 1] == [
        "Ведомость проёмов", "Ведомость отделки фасадов", "Коэффициент остекления (WWR)"]
    marks = [row[0] for row in rows if row and row[0] in {r.mark for r in schedule.openings}]
    assert marks == [row.mark for row in schedule.openings]
    for row in schedule.openings:
        found = next(line for line in rows if line and line[0] == row.mark)
        assert found[4] == f"{row.area_m2:.2f}".replace(".", ",")
    assert any(row[:1] == ["Итого"] for row in rows)


def test_run_schedule_endpoints(tmp_path):
    """Смотрелка: JSON ведомостей и тот же расчёт файлом CSV с именем schedule.csv."""
    client = _schedule_client(tmp_path)
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    got = client.get(f"/api/runs/{run_id}/schedule")
    assert got.status_code == 200
    data = got.json()
    assert data["openings"] and data["finishes"] and data["wwr_by_side"]
    assert [row["direction"] for row in data["wwr_by_side"]] == [side.value for side in WorldSide]
    assert sum(row["count"] for row in data["openings"]) == sum(
        1 for f in client.get(f"/files/{run_id}/sheet.json").json()["facades"]
        for e in f["elements"] if e["cls"] in ("window", "door", "garage_door"))
    saved = client.get(f"/api/runs/{run_id}/schedule.csv")
    assert saved.status_code == 200
    assert saved.headers["content-type"] == "text/csv; charset=utf-8"
    assert saved.headers["content-disposition"] == 'attachment; filename="schedule.csv"'
    assert saved.text.startswith("\ufeff") and "Ведомость проёмов" in saved.text


def test_schedule_of_run_without_sheet_is_refused(tmp_path):
    """Прогон остановлен до листа — 404 с кодом отказа, а не пустая ведомость."""
    client = _schedule_client(tmp_path)
    bad = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>'
    client.post("/api/runs", json={"plan_run": PLAN_RUN, "svg": bad})
    [run] = client.get("/api/runs").json()
    detail = client.get(f"/api/runs/{run['id']}/schedule").json()["detail"]
    assert detail["code"] == Refusal.NO_SHEET
