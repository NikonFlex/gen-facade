"""API «Переодеть дом» в смотрелке (gf#527): список выбора и рестайлинг прогона.

Страница ничего не пересобирает сама: палитру, отделку и крышу меняет `genfacade.restyle`, лист и
дом объёмом рисует тот же `render/`, что и на выходе. Предпросмотр по умолчанию в прогон не
пишется; `save=true` сохраняет новую ревизию листа.
"""

from collections.abc import Callable
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from genfacade import pipeline, restyle, revisions
from genfacade.config import Config
from genfacade.plan.genplan_svg import PlanError
from genfacade.render.house3d import house_3d
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    NONE_KIND,
    FacadeSheet,
    HouseSpec,
    Refusal,
    RoofKind,
    WindowGrid,
    refusal_record,
)
from genfacade.viewer import responses


class RestyleRequest(BaseModel):
    """Что поменять; поле не задано — по стилю или как было."""

    style: str | None = None
    palette_seed: int | None = None
    window_grid: WindowGrid | None = None
    door: str | None = None
    shutters: str | None = None
    casing: str | None = None
    roof_kind: RoofKind | None = None
    pitch_deg: float | None = Field(default=None, gt=0, lt=90)
    overhang_m: float | None = Field(default=None, ge=0)
    save: bool = False


def api(app: FastAPI, cfg: Config, run_dir: Callable[[str], Path]) -> None:
    """GET /api/restyle/options и POST /api/runs/{run_id}/restyle; `run_dir` — резолвер прогона
    смотрелки (404 неизвестного прогона), чтобы не повторять его правила в модуле."""

    @app.get("/api/restyle/options",
             response_model=responses.RestyleOptions, response_model_exclude_unset=True)
    def options():
        return _options(cfg)

    @app.post("/api/runs/{run_id}/restyle",
              response_model=responses.RestyleResponse, response_model_exclude_unset=True)
    def apply(run_id: str, body: RestyleRequest):
        folder = run_dir(run_id)
        with revisions.locked(folder, shared=not body.save):
            return _apply(folder, cfg, body)


def _options(cfg: Config) -> dict:
    """12 стилей с русскими подписями, схемы переплёта и виды элементов дома."""
    labels = cfg.drawing.labels
    return {
        "styles": [{"value": name, "title": labels.style.get(name, name)}
                   for name in cfg.styles.styles],
        "window_grid": [_choice(k, labels.window_grid.get(k)) for k in WindowGrid],
        "roof_kind": [_choice(k, labels.roof.get(k)) for k in RoofKind],
        "door": [_choice(k, labels.door.get(k)) for k in cfg.derive.door],
        "shutters": _element_kinds(cfg.derive.shutters, labels.shutters, labels.none),
        "casing": _element_kinds(cfg.derive.casing, labels.casing, labels.none),
    }


def _choice(value: object, title: str | None) -> dict:
    return {"value": value, "title": title or str(value)}


def _element_kinds(kinds: dict, labels: dict[str, str], none: str) -> list[dict]:
    """Виды элемента дома и «нет»: у ставен и наличников элемент бывает не у каждого дома."""
    return [_choice(k, labels.get(k)) for k in kinds] + [_choice(NONE_KIND, none)]


def _apply(folder: Path, cfg: Config, body: RestyleRequest) -> dict:
    sheet = _sheet(folder)
    try:
        new, harmony = restyle.restyle_sheet(
            sheet, cfg, style=body.style, palette_seed=body.palette_seed,
            window_grid=body.window_grid, door=body.door, shutters=body.shutters,
            casing=body.casing, pitch_deg=body.pitch_deg, overhang_m=body.overhang_m,
            roof_kind=body.roof_kind)
        house = house_3d(new, cfg)
    except ValueError as e:
        raise _refuse(422, Refusal.INVALID_REQUEST, str(e)) from e
    except PlanError as e:
        raise _refuse(404, Refusal.HOUSE_NOT_BUILT, str(e)) from e
    if body.save:
        message = revisions.entry(body.model_dump_json(exclude_none=True, exclude={"save"}),
                                  "Облик дома обновлён.", [])
        svg, _ = pipeline.save_revision(folder, new, cfg, message)
    else:
        svg = sheet_svg(new, cfg)
    return {"svg": svg, "house3d": house, "harmony_score": harmony,
            "palette": _palette(new), "accent_trim": new.spec.accent_trim,
            "spec_summary": _summary(new.spec)}


def _sheet(folder: Path) -> FacadeSheet:
    sheet = pipeline.read_sheet_locked(folder)
    if sheet is None:
        raise _refuse(404, Refusal.NO_SHEET, folder.name)
    return sheet


def _palette(sheet: FacadeSheet) -> list[dict]:
    """Палитра по ролям в порядке материалов: свотчи и подписи рисует страница."""
    return [{"role": m.id, "kind": m.kind, "color": m.color}
            for m in sheet.spec.materials if m.color]


def _summary(spec: HouseSpec) -> dict:
    return {"style": spec.style, "trim": spec.trim.model_dump(),
            "roof": spec.roof.model_dump(mode="json")}


def _refuse(status: int, code: Refusal, detail: str) -> HTTPException:
    return HTTPException(status, refusal_record(code, detail))
