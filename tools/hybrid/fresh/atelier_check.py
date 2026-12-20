"""D32. Извлечение отверстий из GLB собственной серии. Формат экспортёра Three r160."""

import json
import struct
from statistics import mean

import numpy
from shapely import box, polygons, union_all
from shapely.affinity import translate

from tools.hybrid.fresh.atelier import DEST, REPORT, collection, export


def triangles(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + size])
    if any(set(n) & {"matrix", "translation", "rotation", "scale"} for n in doc["nodes"]):
        raise ValueError("Ожидались мировые координаты")
    (node,) = [n for n in doc["nodes"] if n["name"] == "Facade"]
    (prim,) = doc["meshes"][node["mesh"]]["primitives"]
    acc = doc["accessors"][prim["attributes"]["POSITION"]]
    v = doc["bufferViews"][acc["bufferView"]]
    if "indices" in prim or acc["componentType"] != 5126 or v.get("byteStride", 12) != 12:
        raise ValueError("Неожиданный формат")
    off = 28 + size + v.get("byteOffset", 0) + acc.get("byteOffset", 0)
    return (
        numpy.frombuffer(data, "<f4", count=3 * acc["count"], offset=off)
        .reshape(-1, 3, 3)
        .astype(float)
    )


def compare(found, expected):
    if len(found) != len(expected) or not found:
        raise ValueError("Расхождение числа прорезей")
    errors = []
    for f in found:
        matches = [e for e in expected if f.intersection(e).area > 0]
        if len(matches) != 1:
            raise ValueError("Неоднозначная прорезь")
        errors.append(f.centroid.distance(matches[0].centroid) * 1000)
    a, b = union_all(found), union_all(expected)
    return (a & b).area / (a | b).area, max(errors)


def measure(h):
    tri = triangles(DEST / "glb" / f"{h['id']}.glb")
    # Исключить фронтон, трубу и выступ парапета над верхом последнего ряда.
    tri = tri[tri[:, :, 1].max(axis=1) <= h["pitch"] * h["levels"] + 1e-6]
    tri = tri[numpy.ptp(tri[:, :, 1], axis=1) > 1e-6]  # Без нижней грани парапета.
    x, z = tri[:, :, [0, 2]].reshape(-1, 2).T
    footprint = box(min(x), min(z), max(x), max(z))
    plan = box(-h["w"] / 2, -h["d"] / 2, h["w"] / 2, h["d"] / 2)
    full = h["pitch"] * h["levels"]
    for i, side in enumerate("SENW"):
        axis = 2 if i % 2 == 0 else 0
        sign = 1 if i < 2 else -1
        depth = tri[:, :, axis] * sign
        length = h["w"] if i % 2 == 0 else h["d"]
        face = tri[numpy.all(abs(depth - depth.max()) < 1e-6, axis=1)][:, :, [2 - axis, 1]].copy()
        face[:, :, 0] = face[:, :, 0] * ([1, -1, -1, 1][i]) + length / 2
        material = union_all(polygons(face), grid_size=1e-5)
        holes = box(0, 0, length, full).difference(material, grid_size=1e-5)
        parts = [p for p in getattr(holes, "geoms", [holes]) if p.area > 0.00001]
        goal = []
        for o in h["openings"]:
            if o["side"] == side:
                a = o["x"]
                d = o["width"] / 2
                y = o["level"] * h["pitch"]
                goal.append(box(a - d, y + o["low"], a + d, y + o["top"]))
        iou, mm = compare(parts, goal)
        control, shift = compare([translate(p, xoff=0.1) for p in parts], goal)
        if iou < 0.9999 or mm > 0.05 or control >= iou or abs(shift - 100) > 0.05:
            raise ValueError(h["id"], side, iou, mm, control, shift)
        yield dict(
            id=h["id"],
            side=side,
            n=len(parts),
            outline=(footprint & plan).area / (footprint | plan).area,
            iou=iou,
            max_mm=mm,
            shift_iou=control,
            shift_mm=shift,
        )


if __name__ == "__main__":
    rows = [row for h in collection() for row in measure(h)]
    export(rows, REPORT / "atelier-geometry.tsv")
    print(
        len(rows),
        sum(r["n"] for r in rows),
        min(r["iou"] for r in rows),
        max(r["max_mm"] for r in rows),
        mean(r["shift_iou"] for r in rows),
    )
