"""Сервер смотрелки: список планов, запуск по плану, трасса, кэш страницы."""

import json
import os
import re

import pytest
from fastapi.testclient import TestClient
from sheets import with_foreign_parts
from simple_house import SIMPLE

from genfacade import config, derive
from genfacade.datasets import manual, store
from genfacade.render.ifc import counts
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    REFUSAL_TEXT,
    ElementClass,
    Mode,
    Refusal,
    RoofKind,
    RunOutcome,
    VariantKind,
    ZoneRole,
)
from genfacade.train import tokens
from genfacade.viewer import houses
from genfacade.viewer.app import STATIC, create_app

PLAN_RUN = {"plan": SIMPLE.stem, "text": "A simple one-storey house.", "mode": Mode.BLIND}


@pytest.fixture
def client(tmp_path):
    (tmp_path / "viewer.toml").write_text(
        f'[paths]\nruns_dir = "{tmp_path / "runs"}"\nplans_dirs = ["{SIMPLE.parent}"]\n'
        "[samples]\nshown = 2\n")
    (tmp_path / "data.toml").write_text(f'[paths]\nsamples_dir = "{tmp_path / "samples"}"\n')
    return TestClient(create_app(config.load(tmp_path)))


def test_page_served(client):
    assert "смотрелка" in client.get("/").text


def test_page_and_static_revalidated(client):
    # Без этого браузер держит старый app.js при новом index.html — кнопки ломаются.
    for path in ("/", "/static/app.js", "/static/style.css", "/static/stage.js"):
        assert client.get(path).headers["cache-control"] == "no-cache", path


def test_options_label_every_enum_value(client):
    """Режимы и подписи страница берёт с сервера: у каждого значения enum есть подпись."""
    options = client.get("/api/options").json()
    assert [m["value"] for m in options["modes"]] == list(Mode)
    assert all(m["title"] and m["hint"] for m in options["modes"])
    assert options["default_mode"] in list(Mode)
    for key, enum in (("cls", ElementClass), ("role", ZoneRole), ("variant", VariantKind),
                      ("roof", RoofKind), ("outcome", RunOutcome)):
        assert set(options[key]) == set(enum), key
        assert all(options[key].values()), key


def test_page_does_not_repeat_enum_values():
    """Одно значение — в одном месте: в JS и HTML значений enum из schema.py нет."""
    values = [*Mode, *ElementClass, *VariantKind, *ZoneRole, *RoofKind, *RunOutcome]
    quoted = re.compile("[\"'`](" + "|".join(map(re.escape, values)) + ")[\"'`]")
    key = re.compile(r"\b(" + "|".join(map(re.escape, values)) + r"):")
    for name in ("app.js", "stage.js", "review.js", "newhouse.js", "datapage.js", "rules.js",
                 "schedule.js"):
        text = STATIC.joinpath(name).read_text()
        assert not quoted.findall(text) and not key.findall(text), name
    html = STATIC.joinpath("index.html").read_text()
    assert not re.findall('value="(' + "|".join(Mode) + ')"', html)


def test_review_page_does_not_assemble_done_from_marks():
    """«Дом размечен» отдаёт сервер (`done`): страница не считает отметки и не сравнивает их
    число с числом мест (C12, gf#293)."""
    text = STATIC.joinpath("review.js").read_text()
    assert ".done" in text
    assert "Object.values(item.marks)" not in text and "=== item.slots" not in text


def test_one_plan_listed_and_served(client):
    assert client.get("/api/plans").json() == [{"name": SIMPLE.stem}]
    svg = client.get(f"/api/plans/{SIMPLE.stem}")
    assert svg.status_code == 200 and svg.text.startswith("<?xml")
    assert client.get("/api/plans/nope").status_code == 404


@pytest.mark.slow
def test_plan_run_traces_every_step(client):
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    assert [r["id"] for r in client.get("/api/runs").json()] == [run_id]
    meta = client.get(f"/api/runs/{run_id}").json()
    assert all(s["file"] for s in meta["steps"]) and meta["errors"] == 0
    assert client.get(f"/files/{run_id}/{meta['plan_input']}").status_code == 200
    sheet = next(s for s in meta["steps"] if s["n"] == 6)
    assert "data-cls" in client.get(f"/files/{run_id}/{sheet['file']}").text


def test_runs_listed_as_house_cards(client):
    """Страница «Дома» (gf#356) рисует карточку из ответа: итог, режим, модель, параметры дома и
    картинку листа считает сервер."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    [card] = client.get("/api/runs").json()
    assert (card["outcome"], card["mode"], card["model"]) == (RunOutcome.CLEAN, Mode.BLIND, "stub")
    assert card["house"] == {"floors": 1, "roof": RoofKind.FLAT, "walls": "plaster",
                             "color": card["house"]["color"], "sides": 4}
    assert card["house"]["color"].startswith("#") and card["text"] == PLAN_RUN["text"]
    picture = client.get(card["thumb"])
    assert picture.status_code == 200 and picture.headers["content-type"].startswith("image/")
    sheet = client.get(f"/api/runs/{run_id}/sheet.svg")
    assert sheet.status_code == 200 and "data-cls" in sheet.text


def test_card_without_png_shows_sheet(client, tmp_path):
    """PNG листа не собрался (pipeline.finish) — картинка карточки — лист, нарисованный
    сервером, а не пустое место."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    meta_path = tmp_path / "runs" / run_id / "meta.json"
    meta_path.write_text(json.dumps({**json.loads(meta_path.read_text()), "preview": None}))
    [card] = client.get("/api/runs").json()
    picture = client.get(card["thumb"])
    assert picture.headers["content-type"].startswith("image/svg") and "data-cls" in picture.text


@pytest.mark.parametrize(("meta", "want"), [
    ({"errors": 0}, RunOutcome.CLEAN),
    ({"errors": 2}, RunOutcome.DEFECT),
    ({"refusal": {"code": Refusal.PLAN_REJECTED}}, RunOutcome.REFUSED),
    ({}, RunOutcome.UNCHECKED),
])
def test_run_outcome_from_meta(meta, want):
    """Итог прогона: отказ, ошибки валидатора или нет; лист без шага 5 — не проверен, а не «без
    брака»."""
    assert houses.outcome(meta) is want


def test_defective_run_card_has_no_sheet(client):
    """Отказ до листа: карточка с итогом «отказ», параметрами шага 1 и без картинки."""
    bad = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>'
    client.post("/api/runs", json={"plan_run": PLAN_RUN, "svg": bad})
    [card] = client.get("/api/runs").json()
    assert (card["outcome"], card["thumb"], card["model"]) == (RunOutcome.REFUSED, None, None)
    assert card["house"]["floors"] == 1 and card["house"]["sides"] is None
    refused = client.get(f"/api/runs/{card['id']}/sheet.svg").json()["detail"]
    assert refused["code"] == Refusal.NO_SHEET


def test_plan_run_with_sent_svg(client):
    svg = SIMPLE.read_text()
    res = client.post("/api/runs", json={"plan_run": {**PLAN_RUN, "plan": "мой план"}, "svg": svg})
    assert res.status_code == 200


def test_unknown_plan_and_run(client):
    missing = {"plan_run": {**PLAN_RUN, "plan": "nope"}}
    assert client.post("/api/runs", json=missing).status_code == 404
    assert client.get("/api/runs/nope").status_code == 404


def test_defective_plan_explained(client):
    """Отказ — 400 с причиной, а прогон с ней и с шагом 1 — в списке смотрелки."""
    bad = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"></svg>'
    res = client.post("/api/runs", json={"plan_run": PLAN_RUN, "svg": bad})
    assert res.status_code == 400 and res.json()["detail"]["code"] == Refusal.PLAN_REJECTED
    [run] = client.get("/api/runs").json()
    meta = client.get(f"/api/runs/{run['id']}").json()
    assert meta["refusal"] == res.json()["detail"]
    assert [s["n"] for s in meta["steps"] if s["file"]] == [1]


def test_no_samples_no_sources(client):
    assert client.get("/api/samples").json() == []


def test_samples_listed_by_source(client, sample, tmp_path):
    """Вкладка «Датасеты»: первые `shown` примеров источника и опись по всем."""
    for name in ("c", "a", "b"):
        store.write(sample.model_copy(update={"id": name}), tmp_path / "samples")
    [found] = client.get("/api/samples").json()
    assert (found["source"], found["ids"]) == (sample.source, ["a", "b"])
    assert (found["samples"], found["walls"], found["splits"]) == (3, 12, {sample.split: 3})
    assert set(found["elements"]) <= set(client.get("/api/options").json()["cls"])


def test_sample_thumbnail_is_its_sheet(client, sample, tmp_path, cfg):
    store.write(sample, tmp_path / "samples")
    res = client.get(f"/api/samples/{sample.source}/{sample.id}/sheet.svg")
    assert res.headers["content-type"].startswith("image/svg+xml")
    assert res.text.count("data-cls") == sheet_svg(sample.sheet, cfg).count("data-cls") > 0
    assert client.get(f"/api/samples/{sample.source}/nope/sheet.svg").status_code == 404


def test_sample_thumbnail_is_cached_until_file_changes(client, sample, tmp_path, monkeypatch):
    """Рендер листа ~0,7 с: повторная прокрутка его не считает, смена файла — считает."""
    drawn = []

    def counting(sheet, cfg):
        drawn.append(1)
        return sheet_svg(sheet, cfg)

    monkeypatch.setattr("genfacade.viewer.app.sheet_svg", counting)
    store.write(sample, tmp_path / "samples")
    url = f"/api/samples/{sample.source}/{sample.id}/sheet.svg"
    first = client.get(url).text
    assert client.get(url).text == first and len(drawn) == 1
    file = store.path(tmp_path / "samples", sample.source, sample.id)
    stat = file.stat()
    os.utime(file, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    client.get(url)
    assert len(drawn) == 2


@pytest.fixture
def opened(client, tmp_path):
    """Записать пример и открыть его в смотрелке → (имя папки просмотра, её meta)."""
    def open_(sample) -> tuple[str, dict]:
        store.write(sample, tmp_path / "samples")
        run_id = client.post(f"/api/samples/{sample.source}/{sample.id}").json()["id"]
        return run_id, client.get(f"/api/runs/{run_id}").json()

    return open_


def test_sample_opens_as_plan_tokens_and_sheet(client, sample, opened):
    """Пример открывается тем же экраном, что прогон; в список прогонов не попадает."""
    run_id, meta = opened(sample)
    assert [s["n"] for s in meta["steps"]] == [2, 4, 6] and "input" not in meta
    assert meta["sample"]["split"] == sample.split
    for step in meta["steps"]:
        expected = "<house>" if step["file"] == meta["tokens"] else "<svg"
        assert expected in client.get(f"/files/{run_id}/{step['file']}").text, step
    assert client.get("/api/runs").json() == []


def test_sample_tokens_shown_for_every_mode(client, sample, opened, cfg):
    """Шаг «Токены»: по режиму — условие и ответ; строки складываются в ту же цепочку."""
    run_id, meta = opened(sample)
    shown = client.get(f"/files/{run_id}/{meta['tokens']}").json()
    assert set(shown) == set(Mode)
    for mode in Mode:
        given, answer = shown[mode]
        assert " ".join(given["lines"]).split() == tokens.condition(sample.sheet, mode, cfg)
        assert " ".join(answer["lines"]).split() == tokens.answer(sample.sheet, mode, cfg)
        assert answer["count"] == len(tokens.answer(sample.sheet, mode, cfg))
        # своя строка — у <answer>, типоразмеров, каждой стены, каждого элемента и зоны, и у <end>;
        # подоконник — признак окна, а не элемент (gf#212)
        walls = sample.sheet.facades
        rows = 3 + len(walls) + sum(len(derive.base(f.elements)) + len(f.zones) for f in walls)
        assert len(answer["lines"]) == rows


def test_sample_that_cannot_be_tokenized_opens_without_tokens(sample, opened):
    """Дом со стилем не из словаря: план и лист открываются, шага «Токены» нет."""
    odd = sample.sheet.spec.model_copy(update={"style": "gothic"})
    _, meta = opened(sample.model_copy(update={
        "sheet": sample.sheet.model_copy(update={"spec": odd})}))
    assert [s["n"] for s in meta["steps"]] == [2, 6] and meta["tokens"] is None


def test_unknown_sample_and_source(client):
    assert client.post("/api/samples/synthetic/nope").status_code == 404
    assert client.post("/api/samples/nope/simple_house").status_code == 422


@pytest.mark.slow
def test_run_house_in_3d(client):
    """Дом объёмом по листу прогона: стена на сторону, у стены — SVG фасада."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    house = client.get(f"/api/runs/{run_id}/house3d").json()
    assert len(house["walls"]) == 4 and all("data-cls" in w["svg"] for w in house["walls"])
    assert client.get("/api/options").json()["house3d"]["three_url"].startswith("https://")
    assert client.get("/api/runs/nope/house3d").status_code == 404


def test_run_house_in_ifc(client):
    """Дом прогона в BIM (gf#392): текст IFC4 для просмотра и файл для скачивания; число окон и
    дверей — как в листе прогона; прогона нет — 404 с отказом."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    sheet = client.get(f"/files/{run_id}/sheet.json").json()
    elements = [e["cls"] for f in sheet["facades"] for e in f["elements"]]
    got = client.get(f"/api/runs/{run_id}/house.ifc")
    assert got.text.startswith("ISO-10303-21;") and "attachment" not in got.headers.get(
        "content-disposition", "")
    kinds = counts(got.text)
    assert kinds.get("IFCWINDOW", 0) == elements.count("window")
    assert kinds["IFCDOOR"] == elements.count("door")
    saved = client.get(f"/api/runs/{run_id}/house.ifc?download=true")
    assert f'filename="{run_id}.ifc"' in saved.headers["content-disposition"]
    assert client.get("/api/runs/nope/house.ifc").status_code == 404
    assert client.get("/api/options").json()["house3d"]["web_ifc_url"].startswith("https://")


def test_every_refusal_has_its_text():
    """Код без текста — ошибка сборки (docs/clean-contour.md, п. 17): текст у каждого кода свой."""
    assert set(REFUSAL_TEXT) == set(Refusal)
    assert len(set(REFUSAL_TEXT.values())) == len(Refusal)


@pytest.mark.parametrize(("method", "path", "code"), [
    ("post", "/api/samples/synthetic/nope", Refusal.NO_SAMPLE),
    ("post", "/api/samples/nope/simple_house", Refusal.INVALID_REQUEST),
    ("get", "/api/runs/nope", Refusal.NO_RUN),
    ("get", "/api/runs/nope/house3d", Refusal.NO_RUN),
    ("get", "/api/plans/nope", Refusal.NO_PLAN),
    ("get", f"/api/review/{Mode.BLIND}/x/0/sheet.svg", Refusal.NO_REVIEW),
])
def test_refusal_reaches_page_with_code_and_text(client, method, path, code):
    """Страница рисует отказ из ответа: код из списка и текст к нему, своих текстов не держит."""
    detail = getattr(client, method)(path).json()["detail"]
    assert (detail["code"], detail["text"]) == (code, REFUSAL_TEXT[code])


def test_invalid_request_lines_name_the_field(client):
    got = client.post("/api/runs", json={"plan_run": {**PLAN_RUN, "mode": "nope"}}).json()
    assert got["detail"]["code"] == Refusal.INVALID_REQUEST
    assert any(line.startswith("plan_run.mode: ") for line in got["detail"]["detail"])


def test_page_keeps_no_refusal_codes_or_texts():
    """Отказ — только из ответа: кодов и текстов отказов в JS нет, `detail` не подменяется."""
    words = [*Refusal, *REFUSAL_TEXT.values()]
    for name in ("app.js", "review.js", "house3d.js", "house3d_relief.js", "ifc_view.js",
                 "refusal.js", "schedule.js"):
        text = STATIC.joinpath(name).read_text()
        assert not [w for w in words if w in text], name
        assert ".detail ??" not in text and "err.detail" not in text, name


def test_page_waits_for_its_own_answers():
    """Гонки страницы (C13, gf#293; проверено в браузере с задержанными ответами): форма плана
    неактивна до ответов, ответ шага, с которого ушли, экран не трогает."""
    html, js = STATIC.joinpath("index.html").read_text(), STATIC.joinpath("app.js").read_text()
    assert '<form class="nh" id="nh" inert>' in html
    assert '$("nh").inert = false;' not in js  # inert снимает mountNewHouse после ответов
    assert "form.inert = false;" in STATIC.joinpath("newhouse.js").read_text()
    assert "await mountNewHouse(" in js
    # withData (шаги JSON и токенов), renderSvgStep, renderInput сверяют шаг после ответа
    assert js.count("if (stale(shown)) return;") == 2
    assert "if (!stale(shown)) render(step, data);" in js
    # Запоздавший ответ также не выставляет ready/error для уже другого экрана Braille.
    assert "nav === state.nav && !stale(shown)" in js
    assert "withData(step, renderJsonStep)" in js and "withData(step, renderTokensStep)" in js


@pytest.mark.slow
def test_run_with_stale_part_numbers_is_refused_not_crashed(client, tmp_path):
    """Сохранённый лист со старыми номерами частей: лист и 3D отвечают 409 с кодом отказа, а не 500
    (gf#322): прогоны живут дольше разбиения контура на крылья."""
    run_id = client.post("/api/runs", json={"plan_run": PLAN_RUN}).json()["id"]
    meta = client.get(f"/api/runs/{run_id}").json()
    sheet = manual.house(manual.read(SIMPLE.parent / "contours" / "ffh-western.toml"),
                         config.load().data.manual)[0].sheet
    old = with_foreign_parts(sheet)
    (tmp_path / "runs" / run_id / meta["sheet_json"]).write_text(old.model_dump_json())
    for tail in ("sheet.svg", "house3d"):
        res = client.get(f"/api/runs/{run_id}/{tail}")
        assert res.status_code == 409 and res.json()["detail"]["code"] == Refusal.SHEET_PARTS_STALE
