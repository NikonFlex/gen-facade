"""Ярус 5: интерактивная студия просмотра результатов lume."""

from .cards import HeightQuery, RunCard, Waiting
from .web import Comparison, Variant, Workspace, build_live_workspace, create_app, create_live_app


def studio_openapi_stub() -> dict[str, object]:
    """Контрактная заглушка публикации OpenAPI схемы веб-студии."""
    raise NotImplementedError("studio_openapi_stub awaiting studio routes implementation")


__all__ = [
    "studio_openapi_stub",
    "HeightQuery",
    "RunCard",
    "Waiting",
    "Comparison",
    "Variant",
    "Workspace",
    "create_app",
    "build_live_workspace",
    "create_live_app",
]
