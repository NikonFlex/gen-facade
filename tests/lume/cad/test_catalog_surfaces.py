"""Каталожные позиции на реальных поверхностях витрины."""

import json

import pytest

from lume import pipeline
from lume.cad.model import Lighting


@pytest.mark.parametrize(
    ("slot", "item", "category", "layer"),
    [
        (2, 132, "roof_window", "roof"),
        (29, 140, "light_fixture", "decor"),
    ],
)
def test_catalog_host(slot, item, category, layer):
    house = pipeline.hundred_gallery_slots()[slot - 1].solve()
    records = house.solution.details.decor_placements
    placed = [p for p in records if p.catalog_item_id == item]
    assert placed and all(p.kind.value == category for p in placed)
    assert not {p.catalog_item_id for p in records} & {144, 159}
    blob = house.mesh(Lighting.DAY)
    doc = json.loads(blob[20 : 20 + int.from_bytes(blob[12:16], "little")])
    nodes = {n["name"]: n for n in doc["nodes"]}
    assert any(n["extras"]["category"] == "apron" for n in nodes.values())
    for placement in placed:
        key = f"decor:{placement.decor_id}"
        base = nodes[key]
        assert base["extras"]["layer"] == layer
        assert base["extras"]["category"] == category
        assert key + ":relief" not in nodes
        assert nodes[key + ":glass"]["extras"]["material"] == "glass"
        if item == 132:
            attr = doc["meshes"][base["mesh"]]["primitives"][0]["attributes"]
            bounds = doc["accessors"][attr["POSITION"]]
            assert bounds["max"][1] > bounds["min"][1] >= 5.9


def _faces(doc, binary, node):
    import numpy

    attr = doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]
    access = doc["accessors"][attr["POSITION"]]
    buf = doc["bufferViews"][access["bufferView"]]
    start = buf.get("byteOffset", 0) + access.get("byteOffset", 0)
    return numpy.frombuffer(binary, "<f4", access["count"] * 3, start).reshape(-1, 3, 3)


@pytest.mark.parametrize(("slot", "item"), [(2, 132), (29, 124)])
def test_roof_is_open_under_glass(slot, item):
    import shapely

    house = pipeline.hundred_gallery_slots()[slot - 1].solve()
    blob = house.mesh(Lighting.DAY)
    size = int.from_bytes(blob[12:16], "little")
    doc = json.loads(blob[20 : 20 + size])
    binary = memoryview(blob)[28 + size :]
    nodes = {n["name"]: n for n in doc["nodes"]}
    panels = [
        shapely.Polygon(tri[:, [0, 2]])
        for n in nodes.values()
        if n["extras"]["layer"] == "roof" and n["extras"]["category"] == "roof"
        for tri in _faces(doc, binary, n)
    ]
    assert panels
    openings = [p for p in house.solution.details.decor_placements if p.catalog_item_id == item]
    assert openings
    for p in openings:
        pane = _faces(doc, binary, nodes[f"decor:{p.decor_id}:glass"])
        middle = shapely.Point(((pane.min((0, 1)) + pane.max((0, 1))) / 2)[[0, 2]])
        assert all(not tri.covers(middle) for tri in panels)
