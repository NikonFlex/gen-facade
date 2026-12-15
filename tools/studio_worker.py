"""Приватный API home-3060. Не публикует файлы проектов и не принимает пути с VPS."""

import base64
import os
import threading

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from genfacade import config, native_edit, pipeline
from genfacade.models import bridge, step1_lora, step1_reference
from genfacade.models.stub import ModelError
from genfacade.schema import FacadeSheet, Refusal


class Text(BaseModel):
    session: bridge.Session
    prompt: str
    state: dict | None


class Reference(Text):
    photo: str


class Layout(BaseModel):
    session: bridge.Session
    bare: FacadeSheet
    request: pipeline.PlanRun


def create(cfg=None) -> FastAPI:
    cfg = cfg or config.load()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    lock = threading.Lock()
    session = bridge.Session(label=os.environ.get("GENFACADE_STEP1_LABEL", "qlora-v3"),
                             native=native_edit.enabled())

    @app.exception_handler(ModelError)
    async def refusal(request, exc):
        return JSONResponse({"detail": exc.record()}, status_code=422)

    @app.get("/status")
    def status():
        return session

    def check(received):
        if received != session:
            raise HTTPException(503, "Модель сменилась. Повторите запрос.")

    @app.post("/text")
    def text(body: Text):
        check(body.session)
        with lock:
            return _predict(body, cfg)

    @app.post("/layout")
    def layout(body: Layout):
        check(body.session)
        with lock:
            if not cfg.models.layout.checkpoint.is_file():
                raise HTTPException(503, "Нет модели раскладки.")
            result = pipeline.layout(body.bare, body.request, cfg)
            return bridge.LayoutResult(**result._asdict())

    @app.post("/reference")
    def reference(body: Reference):
        check(body.session)
        with lock:
            image = base64.b64decode(body.photo, validate=True)
            result, palette = step1_reference.reference_predictor_from_env().predict(
                image, body.prompt, body.state, cfg)
            if result.fallback:
                raise HTTPException(503, "Модель фото недоступна.")
            return {"answer": result, "palette": palette}

    return app


def _predict(body: Text, cfg):
    predictor = step1_lora.predictor_from_env()
    if not predictor.has_adapter():
        raise HTTPException(503, "Нет адаптера.")
    if body.session.native:
        return predictor.infer_only(body.prompt, body.state)
    result = predictor.predict(body.prompt, body.state, cfg)
    if result.fallback:
        raise ModelError(Refusal.MODEL_NO_ANSWER, "Qwen недоступна.")
    return result
