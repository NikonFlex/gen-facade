"""Продуктовый сайт «GenFacade Studio» (gf#536): витрина генерации и просмотра прогона.

Сайт не считает ничего своего: все маршруты прогонов, рестайлинга, ведомостей, IFC и DXF —
те же, что у инженерной смотрелки (`viewer/app.create_app`). Здесь только корень с чистой
страницей, старая смотрелка по `/debug` и одна сводка пайплайна для вкладки «Пайплайн».
"""

import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse

from genfacade import pipeline
from genfacade.config import Config
from genfacade.schema import OPENINGS, FacadeSheet
from genfacade.viewer.app import STATIC, _run_dir, create_app

STUDIO = STATIC.joinpath("studio")


def create_studio_app(cfg: Config) -> FastAPI:
    """Тот же API, что у смотрелки, но `/` — витрина; старая страница остаётся по `/debug`."""
    app = create_app(cfg)
    _drop_home(app)
    _pipeline_api(app, cfg.viewer.paths.runs_dir)
    _studio_api(app)

    @app.get("/", include_in_schema=False)
    def studio_page() -> FileResponse:
        return FileResponse(str(STUDIO.joinpath("index.html")))

    @app.get("/debug", include_in_schema=False)
    def debug_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("index.html")))

    return app


def _studio_api(app: FastAPI) -> None:
    @app.get("/api/studio")
    def studio_info() -> dict:
        """Что витрина умеет на этом стенде: полный чертёж АР приходит отдельной задачей
        (gf#535) — без его маршрута страница сразу берёт лист прогона, без запроса в 404."""
        ar_svg = any(getattr(route, "path", "") == "/api/runs/{run_id}/ar.svg"
                     for route in app.router.routes)
        return {"ar_svg": ar_svg}


def _drop_home(app: FastAPI) -> None:
    """Убрать корень старой смотрелки: витрина встаёт на `/`, остальные маршруты не трогаются."""
    app.router.routes[:] = [
        route for route in app.router.routes
        if not (getattr(route, "path", None) == "/" and "GET" in getattr(route, "methods", ()))]


def _pipeline_api(app: FastAPI, runs_dir: Path) -> None:
    @app.get("/api/runs/{run_id}/pipeline")
    def run_pipeline(run_id: str) -> dict:
        """Четыре шага прогона одной ручкой: вход, параметры дома, выход модели, проверка."""
        folder = _run_dir(runs_dir, run_id)
        meta = json.loads((folder / pipeline.META).read_text())
        return pipeline_view(folder, meta, run_id)


def pipeline_view(folder: Path, meta: dict, run_id: str) -> dict:
    """Вкладка «Пайплайн»: что подали, что прочитала модель и что сделал код после неё."""
    request = meta.get("request") or {}
    return {
        "run": {"id": run_id, "date": meta.get("date"), "text": request.get("text"),
                "plan": request.get("plan"), "mode": request.get("mode")},
        "plan_svg": meta.get("plan_input"),
        "spec": _spec_part(folder),
        "model": _model_part(folder, meta),
        "check": _check_part(folder, meta),
    }


def _spec_part(folder: Path) -> dict | None:
    """Шаг 1: параметры дома и цвета палитры — то, из чего строятся все стены."""
    file = folder / pipeline.SPEC
    return json.loads(file.read_text()) if file.is_file() else None


def _model_part(folder: Path, meta: dict) -> dict | None:
    """Шаг 4: сколько элементов и зон поставила модель и каким чекпойнтом (или стабом)."""
    step = next((s for s in meta.get("steps", []) if s.get("n") == 4 and s.get("json")), None)
    layout = meta.get("layout")
    if step is None or layout is None:
        return None
    sheet = FacadeSheet.model_validate_json((folder / step["json"]).read_text())
    elements = [e for facade in sheet.facades for e in facade.elements]
    return {"file": step["json"], "name": layout.get("model"),
            "attempts": len(layout.get("attempts", [])), "facades": len(sheet.facades),
            "elements": len(elements), "zones": sum(len(f.zones) for f in sheet.facades)}


def _check_part(folder: Path, meta: dict) -> dict | None:
    """Шаг 5: валидатор после привязки к сетке — ошибки, предупреждения и проёмы."""
    step = next((s for s in meta.get("steps", []) if s.get("n") == 5 and s.get("json")), None)
    if step is None or "errors" not in meta:
        return None
    sheet = FacadeSheet.model_validate_json((folder / step["json"]).read_text())
    return {"file": step["json"], "errors": meta["errors"], "warnings": meta["warnings"],
            "openings": _openings(sheet), "violations": _violations(folder, meta)}


def _openings(sheet: FacadeSheet) -> int:
    return sum(1 for facade in sheet.facades for e in facade.elements if e.cls in OPENINGS)


def _violations(folder: Path, meta: dict) -> list[dict]:
    """Нарушения валидатора с кодом правила и стороной — те же, что на шаге 5 смотрелки."""
    file = meta.get("violations")
    return json.loads((folder / file).read_text()) if file else []
