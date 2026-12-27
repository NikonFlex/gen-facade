"""Контракт автономного 3D-просмотрщика на обеих страницах освещения."""

import re
import shutil
import subprocess
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from lume import studio
from lume.studio import showcase_ui
from lume.studio.storage import Projects


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    # Генерация геометрии и экспорт SVG проверяются отдельно в живой галерее.
    yard = SimpleNamespace(priority="garden", candidates=[])
    case = SimpleNamespace(recipe=SimpleNamespace(template="rectangle"), grid=None)
    house = SimpleNamespace(
        style_profile_id=8,
        passports={},
        house_id="8",
        style_label="8",
        full_storeys=1,
        rich_case=SimpleNamespace(case=case, yard=yard),
        roof_kind="gable",
        terrain_mode="flat",
    )
    views = dict.fromkeys(("facade.svg", "site_plan.svg"), b"<svg/>")
    with (
        patch.object(Projects, "find", return_value=house),
        patch.object(Projects, "_views", return_value=views),
        patch.object(showcase_ui, "certificate", return_value=""),
        patch.object(showcase_ui, "editing_forms", return_value=""),
    ):
        client = TestClient(studio.create_app(tmp_path_factory.mktemp("viewer") / "db"))
        results = []
        for mode in ("day", "evening"):
            response = client.request("GET", f"/studio?house=8&lighting={mode}")
            assert response.status_code == 200 and f'data-mode="{mode}"' in response.text
            results.append(response.text)
        return results


def _script(html):
    return next(s for s in re.findall(r"<script>(.*?)</script>", html, re.S) if "COLOR_0" in s)


def test_offline_webgl_context(pages):
    for html in pages:
        assert not re.search(r"<script\b[^>]*\bsrc\s*=", html, re.I)
        assert re.search(r"""getContext\(['"]webgl2['"]""", _script(html))
        assert re.search(r"preserveDrawingBuffer:\s*true", html)
        for token in ("<canvas", "mesh.glb", "Float32Array", "Паспорт элемента"):
            assert token in html


def test_materials_and_shadow_map(pages):
    for html in pages:
        js = _script(html)
        for token in ("createFramebuffer", "DEPTH_COMPONENT24", "2048", "polygonOffset"):
            assert token in js
        glsl = "\n".join(re.findall(r"`#version 300 es(.*?)`", js, re.S))
        for name in ("brick", "wood", "seam", "tile", "stone", "glass", "fresnel", "pcf"):
            assert name in glsl.lower()
        assert "dFdx" in glsl and "dFdy" in glsl


def test_pick_pass_and_passport(pages):
    for html in pages:
        for token in ("readPixels", "RGBA8", "pickAt", "__lumeViewer", "[data-element-id]"):
            assert token in _script(html)
        for key in ("info", "orbit", "passports", "layers", "reset"):
            assert f'id="{key}"' in html


def test_camera_and_layers(pages):
    for html in pages:
        panel = html.split('id="layers"', 1)[1].split("</article>", 1)[0]
        assert panel.count('type="checkbox"') == 5
        for label in (
            "Стены",
            "Кровля и трубы",
            "Окна и двери",
            "Декор 24×183",
            "Участок и деревья",
        ):
            assert label in panel
        assert 'id="proj-toggle"' in panel and "Перспектива" in panel and "Орто" in html
        assert panel.count("data-preset=") == 6
        for view in ("Изометрия", "Спереди", "Справа", "Сзади", "Слева", "Сверху", "Сброс вида"):
            assert view in panel
        assert "WASD" in html and "requestAnimationFrame" in _script(html)


def test_inline_javascript_and_shader_entries(pages):
    node = shutil.which("node")
    assert node
    for html in pages:
        js = _script(html)
        subprocess.run([node, "--check"], input=js, text=True, check=True)  # noqa: S603
        sources = re.findall(r"`#version 300 es(.*?)`", js, re.S)
        assert len(sources) >= 6
        assert all(re.search(r"void\s+main\(\)\s*\{\s*[^}\s]", code) for code in sources)
