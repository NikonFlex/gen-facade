"""Страница /markup: проверка и правка автоматической разметки домов строим.дом.рф (gf#348).

Дом — `<id>.toml` папки разметки. Страница рисует рамки поверх листов, а что с ними делать,
решает сервер: правка применяется и пересчитывается в `datasets/markup_edit.py`, записывается в
TOML того же формата (`datasets/markup_toml.py`), состояние дома и время на него — в
`markup_queue.py`. Браузер ничего не пересчитывает: ни метры, ни этажи, ни состояние дома.
"""

import shutil
import tomllib
from pathlib import Path
from typing import get_args

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import ValidationError, model_validator

from genfacade.config import Config
from genfacade.datasets import manual, markup_edit, markup_toml
from genfacade.plan.genplan_svg import PlanError
from genfacade.render.house3d import house_3d
from genfacade.render.plan_svg import plan_svg
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    CheckState,
    DormerRoof,
    MarkKind,
    Model,
    PaletteRole,
    PorchKind,
    Refusal,
    Refused,
    RejectReason,
    RoofKind,
)
from genfacade.viewer import data_responses, markup_queue, markup_sheet, review
from genfacade.viewer.data_responses import Control

EDIT_LOCK = "markup.lock"  # правка файла разметки и решение о доме — одним замком, по одной
ROOF_ITEMS = (MarkKind.CHIMNEY,)  # отметки, что прячет `roof_items = false` (вместе с водостоком)
STATUS = {Refusal.NO_MARKUP_HOUSE: 404, Refusal.NO_MARKUP_SHEET: 404, Refusal.BAD_MARKUP_EDIT: 422,
          Refusal.BAD_CHECK_STEP: 409, Refusal.BAD_CHECK_STATE: 500,
          Refusal.HOUSE_NOT_BUILT: 422}


TRIM_PREFIX = "trim."   # поле обрамления на панели: trim.<элемент>, как в `TrimMark`
# подписи панели: лист, 3D, входной план с исходной страницей и «собираю…»
BUILD_LABELS = ("build_sheet", "build_house", "build_plan", "build_source_plan", "build_wait")
NUMBERS = ("pitch_deg", "overhang_m", "gable_overhang_m", "roof_down")  # порядок панели


class Decision(Model):
    """Решение о доме: «хорошо» (с правкой или без) или «негоден» с причиной из списка."""

    good: bool
    reason: RejectReason | None = None
    note: str = ""
    edit: markup_edit.Edit | None = None

    @model_validator(mode="after")
    def _reason_for_rejection(self) -> "Decision":
        if self.good == (self.reason is not None):
            raise ValueError("причина нужна негодному дому и только ему")
        return self


def api(app: FastAPI, cfg: Config, folder: Path) -> None:
    _build_routes(app, cfg, folder)

    @app.get("/api/markup", response_model=data_responses.Queue, response_model_exclude_unset=True)
    def queue():
        return _guard(lambda: _queue(cfg, folder))

    @app.post("/api/markup/{house}/open",
              response_model=data_responses.OpenHouse, response_model_exclude_unset=True)
    def open_house(house: str):
        return _guard(lambda: _open(cfg, folder, house))

    @app.post("/api/markup/{house}/preview",
              response_model=data_responses.Preview, response_model_exclude_unset=True)
    def preview(house: str, edit: markup_edit.Edit):
        """Линии сторон после правки, без записи: потянули линию — стороны пересчитаны."""
        m = _applied(cfg, folder, house, edit)
        return {"geometry": [markup_edit.geometry(m, k) for k in range(len(m.sides))],
                "roles": _guard(lambda: _roles(m))}

    @app.post("/api/markup/{house}/decision",
              response_model=data_responses.DecisionResponse, response_model_exclude_unset=True)
    def decision(house: str, decision: Decision):
        return _guard(lambda: _decide(cfg, folder, house, decision))

    @app.get("/api/markup/{house}/page/{number}.jpg", response_class=FileResponse)
    def sheet(house: str, number: int) -> FileResponse:
        m = manual.read(_guard(lambda: _file(folder, house)))
        return FileResponse(str(_guard(lambda: markup_sheet.page_image(cfg, m, number))))


def _build_routes(app: FastAPI, cfg: Config, folder: Path) -> None:
    """Сборка дома и страница плана — маршруты, которым нужна разметка с правкой или без."""
    @app.post("/api/markup/{house}/build",
              response_model=data_responses.Build, response_model_exclude_unset=True)
    def build(house: str, edit: markup_edit.Edit):
        """Лист, 3D и входной план дома, как их соберёт модуль из разметки с правкой, без записи."""
        m = _applied(cfg, folder, house, edit)
        return _guard(lambda: _built(cfg, m))

    @app.get("/api/markup/{house}/plan.jpg", response_class=FileResponse)
    def source_plan(house: str) -> FileResponse:
        """Страница плана с листа строим.дом.рф — для сверки контура со сборкой."""
        m = manual.read(_guard(lambda: _file(folder, house)))
        return FileResponse(str(_guard(lambda: markup_sheet.plan_image(cfg, m))))


def _guard(call):
    """Отказ очереди, листа или правки — HTTP-ответом с кодом из контракта (`Refusal`)."""
    try:
        return call()
    except Refused as e:
        raise HTTPException(STATUS[e.code], e.record()) from e


def _file(folder: Path, house: str) -> Path:
    if house not in markup_queue.houses(folder):
        raise Refused(Refusal.NO_MARKUP_HOUSE, house)
    return folder / f"{house}.toml"


def _applied(cfg: Config, folder: Path, house: str, edit: markup_edit.Edit) -> manual.Markup:
    """Разметка дома с правкой, ещё не записанной: одно тело у предпросмотра линий и сборки."""
    old = manual.read(_guard(lambda: _file(folder, house)))
    return _guard(lambda: _edited(cfg, old, markup_edit.uncolored(edit)))


def _built(cfg: Config, m: manual.Markup) -> dict:
    """Лист, 3D и план тем же кодом, что `genfacade manual`; не собралось — отказ текстом."""
    try:
        if not cfg.viewer.markup.roof_items:  # отложено: файл цел, строим без них
            m = m.model_copy(update={"chimneys": [], "gutters": False})
        sample = manual.house(m, cfg.data.manual)[0]
        plan = sample.plan
        if plan is None:  # сборка из разметки строит план всегда
            raise Refused(Refusal.HOUSE_NOT_BUILT, "у разметки нет плана")
        return {"sheet": sheet_svg(sample.sheet, cfg), "house3d": house_3d(sample.sheet, cfg),
                "plan": plan_svg(plan, cfg), "plan_sides": len(plan.sides),
                "source_plan": f"/api/markup/{m.id}/plan.jpg"}
    except (manual.Unsupported, manual.BadMarkup, PlanError) as e:
        raise Refused(Refusal.HOUSE_NOT_BUILT, str(e)) from e


def _edited(cfg: Config, m: manual.Markup, edit: markup_edit.Edit) -> manual.Markup:
    """Правка применена и проверена: вид крыши, уклон, скат — `Markup`, виды — по каталогам, цвета —
    у ролей, что есть в палитре."""
    try:
        new = markup_edit.apply(m, edit)
        manual.check_kinds(new, cfg)
        markup_edit.check_materials(new, cfg.library.kinds)
        manual.check_colors(new)
        return new
    except (ValueError, ValidationError, manual.BadMarkup) as e:
        raise Refused(Refusal.BAD_MARKUP_EDIT, str(e)) from e


def _roles(m: manual.Markup) -> list[PaletteRole]:
    """Роли палитры дома — у них есть цвет на панели; два вида второй отделки — отказ."""
    try:
        return list(manual.palette_roles(m))
    except manual.BadMarkup as e:
        raise Refused(Refusal.BAD_MARKUP_EDIT, str(e)) from e


def _queue(cfg: Config, folder: Path) -> dict:
    found = markup_queue.sync(cfg.viewer.markup, folder)
    items = [{"id": k, "state": r.state, "reason": r.reason, "seconds": r.seconds}
             for k, r in found.items()]
    return {"folder": str(folder), "items": items, "next": markup_queue.next_unchecked(found),
            "counts": markup_queue.counts(found), "options": _options(cfg)}


def _options(cfg: Config) -> dict:
    """Всё, что странице нужно знать о значениях: подписи, цвета, размеры — из конфига."""
    editor = cfg.viewer.markup
    return {"colors": editor.colors.model_dump(mode="json"),
            "labels": {"state": editor.labels.state, "reason": editor.labels.reason,
                       "level": editor.labels.level, "mark_kind": editor.labels.mark_kind,
                       "mark_depth": editor.labels.mark_depth,
                       "variant_kind": editor.labels.variant_kind,
                       "variant_cols": editor.labels.variant_cols,
                       "variant_rows": editor.labels.variant_rows,
                       "no_variant": editor.labels.no_variant,
                       **{k: getattr(editor.labels, k) for k in BUILD_LABELS},
                       "delete_mark": editor.labels.delete_mark,
                       "empty_kind": editor.labels.empty_kind, "no_color": editor.labels.no_color,
                       "delete_zone": editor.labels.delete_zone, "role": editor.labels.role,
                       "cls": cfg.drawing.labels.cls},
            "add_classes": editor.add_classes,
            "default_size_m": {k: list(v) for k, v in editor.default_size_m.items()},
            "house3d": {**cfg.drawing.house3d.model_dump(), "px_per_m": editor.build_px_per_m,
                        "pixel_ratio_max": editor.build_pixel_ratio},
            "min_box_m": editor.min_box_m,
            "build_height_px": editor.build_height_px, "build_delay_ms": editor.build_delay_ms,
            "view_pad_m": editor.view_pad_m, "mark_depth_step_m": editor.mark_depth_step_m,
            "zone": editor.zone.model_dump(mode="json"),
            "marks": {k: {**v.model_dump(mode="json"), "field": markup_edit.MARK_FIELDS[k]}
                      for k, v in editor.marks.items() if editor.roof_items or k not in ROOF_ITEMS},
            "choices": {"roof_kind": list(RoofKind), "dormer_roof": list(DormerRoof)},
            "porch_kind": [[k, editor.porch_kind_labels[k]] for k in PorchKind],
            "variant_kinds": markup_edit.VARIANT_KINDS,
            "house_form": _house_form(cfg)}


def _house_form(cfg: Config) -> list[dict]:
    """Панель полей дома: порядок, тип поля, варианты — всё из кода и конфига, JS списков не держит.
    Виды — из `library.toml` (отделка, кровля) и `derive.toml` (обрамление, дверь)."""
    editor, library = cfg.viewer.markup, sorted(cfg.library.kinds)
    # не записан — вид по умолчанию: пустое значение у всего, что в `HouseEdit` может быть None
    trims = [(f"{TRIM_PREFIX}{n}", cfg.derive.kinds(n)) for n in manual.TrimMark.model_fields]
    selects = [("roof_kind", list(RoofKind)), ("overhang_by", list(manual.OverhangBy)),
               ("roof_material", library), ("material", library),
               ("plinth_material", library), ("trim_material", library),
               ("second_material", library), *trims]
    rows: list[dict] = [
        {"name": n, "type": Control.SELECT, "choices": c, "empty": _nullable(n),
         "label": editor.labels.house[n]} for n, c in selects]
    rows += [{"name": n, "type": Control.NUMBER, "step": editor.house_step[n],
              "empty": _nullable(n), "label": editor.labels.house[n]} for n in NUMBERS]
    if editor.roof_items:
        rows.append({"name": "gutters", "type": Control.FLAG,
                     "label": editor.labels.house["gutters"]})
    return rows


def _nullable(name: str) -> bool:
    """Поле дома может быть пустым: у него в `HouseEdit` есть None; обрамление — всегда."""
    return name.startswith(TRIM_PREFIX) or type(None) in get_args(
        markup_edit.HouseEdit.model_fields[name].annotation)


def _open(cfg: Config, folder: Path, house: str) -> dict:
    """Дом для страницы: стороны с рамками и линиями в pt листа, состояние — как хранится."""
    editor = cfg.viewer.markup
    m = manual.read(_file(folder, house))
    markup_queue.sync(editor, folder)
    record = markup_queue.open_house(editor, folder, house)
    sides = [_side(cfg, m, k, house) for k in range(len(m.sides))]
    return {"id": house, "text": m.roof, "unit": m.unit, "state": record.state,
            "reason": record.reason, "note": record.note, "sides": sides,
            "house": markup_edit.house_fields(m), "roles": _roles(m)}


def _side(cfg: Config, m: manual.Markup, k: int, house: str) -> dict:
    e = m.sides[k]
    width, height = markup_sheet.page_size(cfg, m, e.page)
    return {"view": e.view, "page": e.page, "image": f"/api/markup/{house}/page/{e.page}.jpg",
            "size": [width, height], "wall": list(e.wall), "geometry": markup_edit.geometry(m, k),
            "ink": markup_sheet.ink_box(cfg, m, e.page),
            "elements": [x.model_dump(mode="json") for x in e.elements],
            "zones": [z.model_dump(mode="json") for z in e.zones],
            "outline": e.outline, "roof": e.roof,
            "eaves": [s.model_dump(mode="json") for s in e.eaves],
            "marks": markup_edit.side_marks(m, k)}


def _decide(cfg: Config, folder: Path, house: str, d: Decision) -> dict:
    """Решение о доме под замком: правка → TOML (исходная копия — один раз) → состояние."""
    editor, file = cfg.viewer.markup, _file(folder, house)
    with review.locked(folder, EDIT_LOCK):
        before = markup_queue.sync(editor, folder)[house].state
        edited = _changed(cfg, file, d.edit) if d.good and d.edit is not None else None
        state = _state(d.good, before, edited is not None)
        if edited is not None:
            _save(editor, folder, file, edited)
        record = markup_queue.decide(editor, folder, house, (state, d.reason, d.note))
        found = markup_queue.sync(editor, folder)
    return {"state": record.state, "seconds": record.seconds,
            "next": markup_queue.next_unchecked(found, house), "counts": markup_queue.counts(found),
            "assembly": _assembly(cfg, file)}


def _state(good: bool, before: CheckState, changed: bool) -> CheckState:
    """Куда идёт дом: негоден — в REJECTED; правка (или прежняя правка) — EDITED; иначе GOOD."""
    if not good:
        return CheckState.REJECTED
    return CheckState.EDITED if changed or before is CheckState.EDITED else CheckState.GOOD


def _changed(cfg: Config, file: Path, edit: markup_edit.Edit) -> manual.Markup | None:
    """Разметка после правки, если она отличается от записанной; такая же — None."""
    old = manual.read(file)
    new = _edited(cfg, old, edit)
    return None if new == old else new


def _save(editor, folder: Path, file: Path, m: manual.Markup) -> None:
    orig = folder / editor.original_dir / file.name
    if not orig.exists():  # автоматика остаётся как была: по ней считают, сколько хозяин поправил
        orig.parent.mkdir(exist_ok=True)
        shutil.copyfile(file, orig)
    markup_toml.write(file, m)


def _assembly(cfg: Config, file: Path) -> dict:
    """Собирается ли записанная разметка в пример тем же кодом, что `genfacade manual`."""
    try:
        m = manual.read(file)
        manual.check_kinds(m, cfg)
        manual.house(m, cfg.data.manual)
    except (manual.BadMarkup, manual.Unsupported, tomllib.TOMLDecodeError, ValidationError) as e:
        return {"ok": False, "detail": str(e)}
    return {"ok": True, "detail": ""}
