"""Постоянный сервер Studio и Lab. Состояние дома живёт только на VPS."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from genfacade import config
from genfacade.models import bridge
from genfacade.models.stub import ModelError
from genfacade.viewer.studio import create_studio_app


def attach(app: FastAPI) -> None:
    @app.exception_handler(ModelError)
    async def unavailable(request: Request, exc: ModelError):
        return JSONResponse({"detail": exc.record()}, status_code=503)

    @app.middleware("http")
    async def gpu_session(request: Request, call_next):
        path = request.url.path.rstrip("/")
        if request.method != "POST" or not (
            path in ("/api/runs", "/api/runs/upload")
            or path.endswith(("/edit", "/edit-reference"))
        ):
            return await call_next(request)
        try:
            session = await run_in_threadpool(bridge.connect)
        except ModelError as exc:
            return await unavailable(request, exc)
        token = bridge.current.set(session)
        try:
            return await call_next(request)
        finally:
            bridge.current.reset(token)


def create() -> FastAPI:
    app = create_studio_app(config.load())
    attach(app)
    return app
