"""Cross-check a local studio export (.json, .svg, .glb, .settings) at the same prefix."""

import json
import math
import re
import struct
import sys
from pathlib import Path

IDENTITY = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
EPS = 1e-5


def require(condition, label):
    if not condition:
        raise ValueError(label)


def chunks(data):
    magic, version, size, length, kind = struct.unpack_from("<4sIII4s", data)
    require((magic, version, size, kind) == (b"glTF", 2, len(data), b"JSON"), "GLB header")
    start = length + 20
    count, name = struct.unpack_from("<I4s", data, start)
    require(name == b"BIN\0" and start + 8 + count == size, "GLB binary")
    return json.loads(data[20:start]), data[start + 8 :]


def vertices(gltf, data, node):
    primitives = gltf["meshes"][node["mesh"]]["primitives"]
    matrix = node.get("matrix", IDENTITY)
    result = []
    for primitive in primitives:
        accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
        require(accessor["type"] == "VEC3" and accessor["componentType"] == 5126, "POSITION format")
        view = gltf["bufferViews"][accessor["bufferView"]]
        offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        for i in range(accessor["count"]):
            xyz = struct.unpack_from("<fff", data, offset + i * view.get("byteStride", 12))
            result.append(
                tuple(sum(matrix[j + k * 4] * v for k, v in enumerate((*xyz, 1))) for j in range(3))
            )
    return result


def check_vertices(wall, part, actual):
    x, b = wall["start"]
    dx, db = wall["end"][0] - x, wall["end"][1] - b
    length = math.hypot(dx, db)
    expected = [
        (x + (u * dx + z * db) / length, y, -b + (z * dx - u * db) / length)
        for u, y in part["points"]
        for z in [part["z"], part["z"] + part["depth"]]
    ]
    for source, target in [(expected, actual), (actual, expected)]:
        for point in source:
            require(
                any(math.dist(point, other) < EPS for other in target),
                part["key"] + " vertex mismatch",
            )


def check_root(gltf, house):
    (root,) = gltf["scenes"][gltf.get("scene", 0)]["nodes"]
    group = gltf["nodes"][root]
    extent = house["extent"]
    site = house["c"].get("site") or {}
    matrix = IDENTITY.copy()
    matrix[12] = -(extent["left"] + extent["right"]) / 2
    matrix[14] = (extent["depth"] - site.get("depth", 0)) / 2
    require(math.dist(group.get("matrix", IDENTITY), matrix) < EPS, "group transform")
    return [gltf["nodes"][index] for index in group["children"]]


def check_roof(roof, gltf, nodes, data):
    features = {n["name"]: n for n in nodes if n.get("name", "").startswith("gf-rooftop-")}
    require(len(features) == len(roof["solids"]), "rooftop mesh count")
    for i, solid in enumerate(roof["solids"]):
        name = f"gf-rooftop-{roof['id']}-{i}"
        require(name in features, name)
        node = features[name]
        require(node["extras"]["rooftop"] == {"id": roof["id"], "role": solid["role"]}, name)
        expected = [p for tri in solid["triangles"] for p in tri]
        actual = vertices(gltf, data, node)
        require(len(expected) == len(actual), name + " vertex count")
        for a, b in zip(expected, actual, strict=True):
            require(math.dist(a, b) < EPS, name + " triangle mismatch")


def check_effects(house, gltf, nodes, data):
    (root,) = gltf["scenes"][gltf.get("scene", 0)]["nodes"]
    effects = house["decor"]["effects"]
    require(gltf["nodes"][root]["extras"]["appearance"] == effects, "scene parameters")
    if "roofPattern" in effects:
        roof = next(n for n in nodes if n.get("name") == "gf-roof")
        mesh = gltf["meshes"][roof["mesh"]]["primitives"][0]
        require("TEXCOORD_0" in mesh["attributes"], "roof UV")
        surface = gltf["materials"][mesh["material"]]["pbrMetallicRoughness"]
        require("baseColorTexture" in surface, "roof texture")
    if "rooftop" in house["decor"]:
        check_roof(house["decor"]["rooftop"], gltf, nodes, data)


def check_projection(roof, svg):
    marks = re.findall(r'<g data-gf21-roof="(\d+)"><polygon points="([^"]+)" fill="([^"]+)"', svg)
    faces = sorted(roof["projection"], key=lambda face: face["wall"])
    require(len(marks) == len(faces), "roof SVG count")
    for (number, coords, color), face in zip(marks, faces, strict=True):
        points = [list(map(float, s.split(","))) for s in coords.split()]
        require(
            int(number) == roof["id"]
            and color == face["color"]
            and points == [[u, -y] for u, y in face["points"]],
            "roof SVG face",
        )


def verify(prefix):
    house = json.loads(prefix.with_suffix(".json").read_bytes())
    require(house["c"] == json.loads(prefix.with_suffix(".settings").read_bytes()), "settings")
    gltf, data = chunks(prefix.with_suffix(".glb").read_bytes())
    children = check_root(gltf, house)
    check_effects(house, gltf, children, data)
    nodes = [n for n in children if n.get("name", "").startswith("gf21-")]
    index = {n["name"]: n for n in nodes}
    svg = prefix.with_suffix(".svg").read_text()
    marks = re.findall(r'<g data-gf21="([^"]+)"><polygon points="([^"]+)" fill="([^"]+)"', svg)
    drawing = {key: (points, color) for key, points, color in marks}
    parts = house["decor"]["parts"]
    require(len(parts) == len(index) == len(nodes) == len(marks) == len(drawing), "part count")
    require(parts or house["decor"]["effects"] or house["decor"].get("rooftop"), "empty result")
    if "rooftop" in house["decor"]:
        feature = house["decor"]["rooftop"]
        check_projection(feature, svg)
        if feature["triangles"]:
            actual = vertices(gltf, data, children[0])
            expected = [v for tri in feature["triangles"] for v in tri]
            require(len(actual) == len(expected), "roof cut count")
            for a, b in zip(actual, expected, strict=True):
                require(math.dist(a, b) < EPS, "roof cut vertex")
    for p in parts:
        key = p["key"]
        node = index[key]
        require(node["extras"]["decor"] == p, key + " metadata")
        coords, color = drawing[key]
        positions = [list(map(float, s.split(","))) for s in coords.split()]
        require(
            positions == [[u, -y] for u, y in p["points"]] and color == p["color"], key + " SVG"
        )
        check_vertices(house["walls"][p["wall"]], p, vertices(gltf, data, node))
    return {
        "parts": len(parts),
        "ids": sorted({r["id"] for r in house["decor"]["log"] if r["status"] == "applied"}),
        "tolerance_m": EPS,
    }


if __name__ == "__main__":
    print(json.dumps(verify(Path(sys.argv[1]))))
