"""Материалы и цвета в GLB должны соответствовать ведомости конкретного дома."""

import json

import pytest

from lume import pipeline
from lume.cad import palette
from lume.cad.model import Lighting


def _surfaces(blob):
    size = int.from_bytes(blob[12:16], "little")
    doc = json.loads(blob[20 : 20 + size])
    for n in doc["nodes"]:
        category = n["extras"]["category"]
        if category not in ("gable_field", "drain", "clamp", "gutter", "funnel"):
            continue
        mesh = doc["meshes"][n["mesh"]]["primitives"][0]
        acc = doc["accessors"][mesh["attributes"]["COLOR_0"]]
        view = doc["bufferViews"][acc["bufferView"]]
        start = 28 + size + view["byteOffset"]
        rgba = blob[start : start + 4]
        assert acc["count"] > 0 and blob[start : start + view["byteLength"]] == rgba * acc["count"]
        yield n["name"], category, n["extras"]["material"], "#" + rgba[:3].hex()


@pytest.fixture(scope="module")
def exports():
    houses = [pipeline.hundred_gallery_slots()[i - 1].solve() for i in (4, 8, 12)]
    return [(house, tuple(_surfaces(house.mesh(Lighting.DAY)))) for house in houses]


@pytest.mark.slow
def test_gable_follows_adjacent_storey_or_house_palette(exports):
    choices = set()
    for house, surfaces in exports:
        zones = house.solution.details.finish_zones
        style = house.compiled.context.spec.palette
        parts = {k: (m, c) for k, kind, m, c in surfaces if kind == "gable_field"}
        assert parts
        for gable in (z for z in zones if z.role == "gable_field"):
            local = {z.role: z for z in zones if z.wall_id == gable.wall_id}
            wall = local.get("upper_storey", local["ground_storey"])
            assert parts["finish:" + gable.zone_id] == (gable.material, palette.srgb(gable.color))
            if gable.color == wall.color:
                choices.add("same" if gable.material == wall.material else "texture")
            else:
                assert gable.color == style.accent_color
                choices.add("accent")
    assert choices == {"same", "texture", "accent"}


@pytest.mark.slow
def test_drainage_has_one_palette_per_house(exports):
    tones = set()
    for house, surfaces in exports:
        drainage = [(kind, c) for _, kind, _, c in surfaces if kind != "gable_field"]
        assert {k for k, _ in drainage} == {"clamp", "drain", "gutter", "funnel"}
        colors = {c for _, c in drainage}
        assert len(colors) == 1
        detail = house.solution.details
        assert colors <= {
            palette.METAL,
            palette.srgb(detail.roof_color),
            palette.srgb(detail.opening_details[0].frame_color),
            palette.srgb(house.compiled.context.spec.palette.primary_color),
        }
        tones.update(colors)
    assert len(tones) > 1
