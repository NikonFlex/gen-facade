"""Вычисления за обратным SSH-туннелем. Сеанс привязан к одному HTTP-запросу."""

import json
from contextvars import ContextVar
from http.client import HTTPConnection, HTTPException

from pydantic import BaseModel

from genfacade.models.step1_schema import Step1Response
from genfacade.models.stub import ModelError
from genfacade.schema import FacadeSheet, Refusal, Violation

PORT = 18014
UNAVAILABLE = "Видеокарта занята или отключена. Сохранённые проекты доступны."


class Session(BaseModel, frozen=True):
    label: str
    native: bool
    protocol: int = 1

    def request(self, route: str, **fields) -> dict:
        return call(route, {"session": self.model_dump(), **fields})

    def text(self, prompt, state) -> Step1Response:
        result = self.request("/text", prompt=prompt, state=state)
        return Step1Response.model_validate(result)


current: ContextVar[Session | None] = ContextVar("gpu_session", default=None)


class LayoutResult(BaseModel):
    raw: FacadeSheet
    sheet: FacadeSheet
    violations: list[Violation]
    layout: dict


def call(path: str, body: dict | None = None) -> dict:
    connection = HTTPConnection("127.0.0.1", PORT, timeout=5 if body is None else 480)
    try:
        connection.request("GET" if body is None else "POST", path,
                           None if body is None else json.dumps(body).encode(),
                           {"Content-Type": "application/json"})
        response = connection.getresponse()
        if response.status == 422:
            detail = json.load(response)["detail"]
            raise ModelError(Refusal(detail["code"]), detail["detail"])
        if response.status != 200:
            raise ModelError(Refusal.MODEL_NO_ANSWER, UNAVAILABLE)
        data = json.load(response)
        if not isinstance(data, dict):
            raise ModelError(Refusal.MODEL_MISMATCH, UNAVAILABLE)
        return data
    except ModelError:
        raise
    except (HTTPException, OSError, ValueError, TypeError, KeyError) as exc:
        raise ModelError(Refusal.MODEL_NO_ANSWER, UNAVAILABLE) from exc
    finally:
        connection.close()


def connect() -> Session:
    try:
        session = Session.model_validate(call("/status"))
    except ValueError as exc:
        raise ModelError(Refusal.MODEL_NO_ANSWER, UNAVAILABLE) from exc
    if session.protocol != 1:
        raise ModelError(Refusal.MODEL_MISMATCH, UNAVAILABLE)
    return session
