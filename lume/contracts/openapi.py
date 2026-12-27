"""Генератор спецификации OpenAPI 3.1 для всех 8 маршрутов веб-студии LUME-2."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from lume.contracts.base import SCHEMA_VERSION
from lume.contracts.enums import RefusalCode, SearchStatus

STUDIO_ROUTES: tuple[str, ...] = (
    "/studio",
    "/lab",
    "/markup",
    "/data",
    "/catalog",
    "/rules",
    "/review",
    "/study",
)


def _enum_schema(enum_cls: type[StrEnum]) -> dict[str, Any]:
    return {"type": "string", "enum": [member.value for member in enum_cls]}


def build_studio_openapi() -> dict[str, Any]:
    """Собрать синхронизированную со StrEnum схему OpenAPI 3.1 для веб-студии."""
    paths: dict[str, Any] = {
        route: {"get": {"responses": {"200": {"description": "OK"}}}}
        for route in STUDIO_ROUTES
    }
    return {
        "openapi": "3.1.0",
        "info": {"title": "LUME-2 Studio API", "version": SCHEMA_VERSION},
        "paths": paths,
        "components": {
            "schemas": {
                "RefusalCode": _enum_schema(RefusalCode),
                "SearchStatus": _enum_schema(SearchStatus),
            }
        },
    }
