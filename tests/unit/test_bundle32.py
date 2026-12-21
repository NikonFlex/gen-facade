"""evaluation · Повторяемый синтетический комплект (gf#854)."""

import json
import struct
from urllib.parse import quote

import pytest

from genfacade.schema import OpeningKind, Side, signed_area
from tools.hybrid.fresh import bundle32


def house(floors):
    pts = [[0, 0], [8, 0], [8, 5], [0, 5]]
    walls: list[dict] = [
        {"index": i, "start": p, "end": pts[(i + 1) % 4], "openings": []} for i, p in enumerate(pts)
    ]
    walls[0]["openings"].append({"kind": "entry", "u": 3, "width": 1.2, "b": 0, "t": 2})
    walls[1]["openings"].append({"kind": "window", "u": 1.5, "width": 1, "b": 0.8, "t": 2})
    if floors == 2:
        walls[3]["openings"].append({"kind": "exit", "u": 3, "width": 1, "b": 3, "t": 5})
    return {
        "storeys": [{"floor": i + 1, "pts": pts} for i in range(floors)],
        "walls": walls,
        "c": {"level": 3, "floors": floors},
    }


@pytest.mark.parametrize("floors", [1, 2])
def test_signed_order_and_nominal_openings(floors):
    levels = bundle32.annotations(house(floors))
    assert len(levels) == floors
    assert signed_area(levels[0]["outline"]) == -40
    sides = [Side.model_validate(side) for side in levels[0]["sides"]]
    assert [s.index for s in sides] == [0, 1, 2, 3]
    assert [s.orientation for s in sides] == [(0, -1), (-1, 0), (0, 1), (1, 0)]
    assert sides[0].has_entrance and sides[0].openings[0].kind is OpeningKind.ENTRANCE
    assert not sides[1].openings
    (window,) = sides[3].openings
    assert window.kind is OpeningKind.WINDOW
    assert window.x_m == 1
    assert levels[0]["walls"] == [0, 3, 2, 1]
    if floors == 2:
        upper = [Side.model_validate(side) for side in levels[1]["sides"]]
        assert not upper[0].openings
        assert upper[1].openings[0].kind is OpeningKind.DOOR


@pytest.mark.parametrize("change", ["side", "x", "cut"])
def test_reference_rejects_moved_window(change):
    original = house(1)
    actual = house(1)
    if change == "side":
        actual["walls"][3]["openings"] = actual["walls"][1].pop("openings")
        actual["walls"][1]["openings"] = []
    elif change == "x":
        actual["walls"][1]["openings"][0]["u"] += 0.1
    else:
        actual["decor"] = {"parts": [{"wall": 1, "opening": 0, "cut": [[0, 1], [1, 1], [1, 2]]}]}
    with pytest.raises(ValueError, match="геометрия"):
        bundle32.check_geometry(actual, original)


def test_wrong_candidate(tmp_path):
    project = {"version": "2.5", "input": {"seed": 12}}
    row = {
        "id": "test",
        "style": 1,
        "attempt": 8,
        "garden": "A",
        "label": "B",
        "href": "../#gf25=" + quote(json.dumps(project)),
        "image": "test.webp",
    }
    data = {
        "options": {"mode": "free", "style": 1},
        "pool": [{"id": 8, "project": project, "garden": "A"}],
    }
    path = tmp_path / "pools" / "free-1.json"
    path.parent.mkdir()
    path.write_text(json.dumps(data))
    assert bundle32.candidate(tmp_path, row)["id"] == 8
    for mutation in ({"attempt": 7}, {"href": row["href"].replace("12", "13")}):
        with pytest.raises(ValueError, match="кандидат"):
            bundle32.candidate(tmp_path, row | mutation)


def test_truncated_model():
    with pytest.raises(ValueError, match="GLB"):
        bundle32.model_info(b"glTF" + bytes(16))


def test_glb_out_of_bounds():
    doc = {"meshes": [{}], "scenes": [{}], "bufferViews": [{"byteOffset": 3, "byteLength": 2}]}
    payload = json.dumps(doc).encode()
    header = struct.pack("<4sIII4s", b"glTF", 2, 32 + len(payload), len(payload), b"JSON")
    data = header + payload + struct.pack("<I4s", 4, b"BIN\0") + bytes(4)
    with pytest.raises(ValueError, match="GLB"):
        bundle32.model_info(data)


def test_side_after_wing_uses_segment_origin():
    h = house(1)
    wing = [[8, 2.5], [10, 2.5], [10, 3.5], [8, 3.5]]
    h["storeys"][0]["pts"][2:2] = wing
    for i in range(3):
        h["walls"].append({"index": i + 4, "start": wing[i], "end": wing[i + 1], "openings": []})
    h["walls"][1]["openings"].append({"kind": "window", "u": 4, "width": 0.8, "b": 1, "t": 2})
    (level,) = bundle32.annotations(h)
    assert level["walls"] == [0, 3, 2, 1, 6, 5, 4, 1]
    assert level["sides"][3]["openings"][0]["x_m"] == pytest.approx(0.1)
    assert level["sides"][7]["openings"][0]["x_m"] == 1


def test_verify_rejects_replaced_mesh_even_with_updated_file_hash(tmp_path):
    doc = {"meshes": [{}], "scenes": [{}], "bufferViews": [{"byteLength": 4}]}
    payload = json.dumps(doc).encode()
    header = struct.pack("<4sIII4s", b"glTF", 2, 32 + len(payload), len(payload), b"JSON")
    data = header + payload + struct.pack("<I4s", 4, b"BIN\0") + bytes(4)

    def store(scene):
        checks = {"sha256": {"scene.glb": bundle32.digest(scene)}}
        files = {"scene.glb": scene, "checks.json": bundle32.encoded(checks)}
        for name, body in files.items():
            (tmp_path / name).write_bytes(body)
        return files

    original = store(data)
    bundle32.verify(tmp_path, original)
    store(data[:-1] + b"\x01")
    with pytest.raises(ValueError, match="GLB"):
        bundle32.verify(tmp_path, original)


def test_svg_files_reject_missing_storey():
    sheet = '<svg xmlns="http://www.w3.org/2000/svg"/>'
    drawings = {"sheet": sheet, "plan": sheet, "elevations": [], "checks": {"openings": 0}}
    with pytest.raises(ValueError, match="Неполный план"):
        bundle32.svg_files(drawings, sheet.encode(), {"walls": [], "storeys": [{}]})
