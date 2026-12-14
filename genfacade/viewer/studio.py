"""Продуктовый сайт «GenFacade Studio» (gf#536): витрина генерации и просмотра прогона.

Сайт не считает ничего своего: все маршруты прогонов, рестайлинга, ведомостей, IFC и DXF —
те же, что у инженерной смотрелки (`viewer/app.create_app`). Здесь только корень с чистой
страницей, старая смотрелка по `/debug` и одна сводка пайплайна для вкладки «Пайплайн».
"""

from fastapi import FastAPI
from fastapi.responses import FileResponse

from genfacade.config import Config
from genfacade.viewer.app import STATIC, create_app, pipeline_view

STUDIO = STATIC.joinpath("studio")

__all__ = ["STUDIO", "create_studio_app", "pipeline_view"]


def create_studio_app(cfg: Config) -> FastAPI:
    """Тот же API, что у смотрелки, но `/` — витрина; старая страница остаётся по `/debug`."""
    app = create_app(cfg)
    _drop_home(app)

    @app.get("/", include_in_schema=False)
    def studio_page() -> FileResponse:
        return FileResponse(str(STUDIO.joinpath("index.html")))

    @app.get("/debug", include_in_schema=False)
    def debug_page() -> FileResponse:
        return FileResponse(str(STATIC.joinpath("index.html")))

    return app


def _drop_home(app: FastAPI) -> None:
    """Убрать корень старой смотрелки: витрина встаёт на `/`, остальные маршруты не трогаются."""
    app.router.routes[:] = [
        route for route in app.router.routes
        if not (getattr(route, "path", None) == "/" and "GET" in getattr(route, "methods", ()))]
