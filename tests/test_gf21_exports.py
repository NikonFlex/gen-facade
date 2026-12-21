"""Small binary fixtures independent of the WebGL driver."""

import struct

import pytest

from tools.hybrid.fresh.verify21 import check_vertices, vertices


def test_prism_translation_and_depth():
    points = [[0, 0], [1, 0], [0, 1]]
    data = b"head" + b"".join(struct.pack("<fff", u, y, z) for z in [0, 0.1] for u, y in points)
    gltf = {
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"type": "VEC3", "componentType": 5126, "bufferView": 0, "count": 6}],
        "bufferViews": [{"byteOffset": 4}],
    }
    node = {"mesh": 0, "matrix": [0, 0, -1, 0, 0, 1, 0, 0, 1, 0, 0, 0, 12, 0, 0, 1]}
    wall = {"start": [12, 0], "end": [12, 8]}
    part = {"key": "prism", "points": points, "z": 0, "depth": 0.1}
    actual = vertices(gltf, data, node)
    check_vertices(wall, part, actual)
    with pytest.raises(ValueError, match="prism"):
        check_vertices(wall, {**part, "depth": 0.2}, actual)
    with pytest.raises(ValueError, match="prism"):
        check_vertices(wall, part, actual[1:])


def test_rooftop_missing_triangle():
    from tools.hybrid.fresh.verify21 import check_roof

    item = {"role": "panel", "triangles": [[[1, 0, 0], [1, 0, 1], [1, 1, 0]]]}
    roof = {"id": 131, "solids": [item]}
    with pytest.raises(ValueError, match="rooftop"):
        check_roof(roof, {}, [], b"")


def test_atlas_rejects_missing_visual_changes_and_wrong_exports():
    from tools.hybrid.fresh.atlas21 import publish

    row = {"info": [1, "wall", "P0", "Пример"], "check": {"ids": [1]}, "changed": True}
    assert publish({1: row}) == [row]
    with pytest.raises(ValueError, match="unchanged"):
        publish({1: {**row, "changed": False}})
    with pytest.raises(ValueError, match="export"):
        publish({1: {**row, "check": {"ids": [2]}}})
    with pytest.raises(ValueError, match="export"):
        publish({2: row})


def test_roof_projection_requires_matching_color_and_points():
    from tools.hybrid.fresh.verify21 import check_projection

    face = {"wall": 3, "points": [[0, 0], [1, 0], [1, 1]], "color": "#223344"}
    roof = {"id": 125, "projection": [face]}
    svg = '<g data-gf21-roof="125"><polygon points="0,0 1,0 1,-1" fill="#223344"/></g>'
    check_projection(roof, svg)
    for wrong in [svg.replace("1,-1", "1,1"), svg.replace("223344", "000000"), svg + svg]:
        with pytest.raises(ValueError, match="roof SVG"):
            check_projection(roof, wrong)
