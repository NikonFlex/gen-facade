"""gf#932. Каталог без предрасчёта и переход от GLB к полному проекту."""

import json
import re
import shutil
import struct
import subprocess
from collections import Counter
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient

from lume import contracts, data, pipeline, studio


def _client(tmp_path):
    with patch.object(pipeline, "build_showcase_gallery", side_effect=AssertionError):
        return TestClient(studio.create_live_app(tmp_path / "g100.db"))


def test_slot_matrix():
    slots = pipeline.hundred_gallery_slots()
    assert slots == pipeline.hundred_gallery_slots()
    assert [s.slot_id for s in slots] == list(map(str, range(1, 101)))
    assert [s.style_profile_id for s in slots[:24]] == list(range(1, 25))
    assert min(Counter(s.style_profile_id for s in slots).values()) >= 4
    recipes = [s.options.recipe for s in slots]
    assert {r.template for r in recipes} == set(data.Template)
    assert {r.roof for r in recipes} == set(contracts.RoofKind)
    assert {r.full_storeys for r in recipes} == {1, 2}
    assert {r.has_attic for r in recipes} == {False, True}
    assert {s.options.terrain_mode for s in slots} == set(contracts.TerrainMode)
    assert {s.options.parcel_shape for s in slots} == set(contracts.ParcelShapeKind)
    priorities = set(contracts.YardPriority).difference([contracts.YardPriority.BALANCED])
    assert {s.options.priority for s in slots} == priorities


def test_instant_gallery(tmp_path):
    start = perf_counter()
    client = _client(tmp_path)
    response = client.request("GET", "/studio")
    assert response.status_code == 200 and perf_counter() - start < 3
    html = response.text
    assert html.count("data-profile=") == html.count('class="mini3d"') == 100
    assert "mesh.glb" not in html and 'id="shown-count"' in html
    assert 'name="storeys"' in html and 'name="attic"' in html
    for number in range(1, 101):
        assert f'data-src="/studio/mesh/{number}?lighting=day"' in html
    assert client.request("GET", "/gallery").text == html


def _mesh(client, path):
    response = client.request("GET", "/studio/mesh/" + path)
    assert response.headers["content-type"] == "model/gltf-binary"
    raw = response.content
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", raw)
    assert (magic, version, size, kind) == (b"glTF", 2, len(raw), b"JSON")
    nodes = json.loads(raw[20 : length + 20])["nodes"]
    assert nodes and all({"material", "category"} <= n["extras"].keys() for n in nodes)
    return raw


def test_mesh_then_project(tmp_path):
    client = _client(tmp_path)
    with patch("lume.pipeline.showcase._passports", side_effect=AssertionError):
        _mesh(client, "1?lighting=day")
        evening = _mesh(client, "27?lighting=evening")
    with patch.object(data, "synthesize_rich_house", side_effect=AssertionError):
        page = client.request("GET", "/studio?house=27&lighting=day")
        assert page.status_code == 200 and "COMPLETED" in page.text
        for word in ("facade.svg", "site_plan.svg", "Паспорт элемента", "data-element-id"):
            assert word in page.text
        assert _mesh(client, "27?lighting=evening") == evening
        assert _mesh(client, "27") != evening
        assert client.request("GET", "/studio/mesh/101").status_code == 404


def test_uncertified_slot(tmp_path):
    client = _client(tmp_path)
    seed = pipeline.hundred_gallery_slots()[-1].seed
    with patch.object(data, "synthesize_rich_house", side_effect=data.UncertifiedCase) as synth:
        response = client.request("GET", "/studio/mesh/100")
    assert response.status_code == 422
    assert [c.args[0] for c in synth.call_args_list] == [seed + 100 * i for i in range(5)]


def test_shared_canvas_script(tmp_path):
    html = _client(tmp_path).request("GET", "/studio?lighting=night").text
    assert '/studio/mesh/100?lighting=night' in html
    script = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", html, re.DOTALL))
    assert len(re.findall(r"""getContext\(['"]webgl2['"]""", script)) == 1
    for feature in ("IntersectionObserver", "drawImage", "window.__lumeGallery", "spinCard"):
        assert feature in script
    executable = shutil.which("node")
    assert executable
    subprocess.run((executable, "--check"), text=True, input=script, check=True)  # noqa: S603
