"""gf#628 — контракт смотрелки проверяется без HTTP-сервера."""

import pytest
from fastapi.testclient import TestClient

from genfacade import config
from genfacade.viewer.app import create_app


@pytest.fixture(scope="module")
def viewer_app():
    return create_app(config.load())


def test_json_responses_have_named_models(viewer_app):
    schema = viewer_app.openapi()
    missing = []
    for path, methods in schema["paths"].items():
        for method, operation in methods.items():
            content = operation["responses"]["200"].get("content", {})
            if "application/json" not in content:
                continue
            body = content["application/json"]["schema"]
            ref = body.get("items", body).get("$ref")
            if not ref or not schema["components"]["schemas"][ref.split("/")[-1]].get("properties"):
                missing.append((method, path))
    assert missing == []


def test_studio_labels_are_required_and_populated(viewer_app):
    labels = TestClient(viewer_app).get("/api/options").json()
    required = viewer_app.openapi()["components"]["schemas"]["OptionsResponse"]["required"]
    for key in ("door", "casing", "window_grid", "sill", "canopy", "wall_decor"):
        assert key in required
        assert labels[key] and labels[key] == getattr(config.load().drawing.labels, key)
