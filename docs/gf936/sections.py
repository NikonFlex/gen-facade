"""Проверка сечений экспортированной сетки GLB. Вертикаль в GLB — Y."""

import csv
import json
import struct
import sys
from pathlib import Path

import numpy as np
import shapely


def read_mesh(path):
    raw = path.read_bytes()
    length = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + length])
    for n in doc["nodes"]:
        name = n["name"]
        if not (
            name.startswith(("wall:", "finish:", "plinth:"))
            or name.endswith(":support")
            or name == "yard:terrain"
        ):
            continue
        attributes = doc["meshes"][n["mesh"]]["primitives"][0]["attributes"]
        a = doc["accessors"][attributes["POSITION"]]
        view = doc["bufferViews"][a["bufferView"]]
        offset = 28 + length + view.get("byteOffset", 0) + a.get("byteOffset", 0)
        yield (
            name,
            np.frombuffer(raw, "<f4", a["count"] * 3, offset).astype(float).reshape(-1, 3, 3),
        )


def cut(faces, h):
    a = faces.reshape(-1, 3)
    b = np.roll(faces, 1, axis=1).reshape(-1, 3)
    mask = (a[:, 1] < h) != (b[:, 1] < h)
    a, b = a[mask], b[mask]
    t = (h - a[:, 1]) / (b[:, 1] - a[:, 1])
    points = a[:, ::2] + t[:, None] * (b[:, ::2] - a[:, ::2])
    if not len(points):
        return shapely.Polygon()
    lines = shapely.linestrings(points.round(6).reshape(-1, 2, 2))
    return shapely.build_area(shapely.union_all(lines))


def gap(faces, terrain):
    bottom = np.unique(faces.reshape(-1, 3), axis=0)
    bottom = sorted(bottom.tolist(), key=lambda p: -p[1])
    bottom = {(x, z): (x, y, z) for x, y, z in bottom}.values()
    gaps = []
    for x, y, z in bottom:
        levels = []
        for tri in terrain:
            matrix = np.vstack([tri[:, 0], tri[:, 2], np.ones(3)])
            if abs(np.linalg.det(matrix)) < 1e-10:
                continue
            weights = np.linalg.solve(matrix, [x, z, 1])
            if min(weights) >= -1e-7:
                levels.append(weights @ tri[:, 1])
        gaps.append(y - max(levels))
    return max(gaps)


def measure(path):
    groups = dict(read_mesh(path))
    row = dict(slot=path.stem)
    for prefix, h in [("wall:", 0.13), ("finish:", 0.13), ("plinth:", -0.09)]:
        shapes = [cut(mesh, h) for k, mesh in groups.items() if k.startswith(prefix)]
        if not shapes or any(s.is_empty for s in shapes if prefix != "finish:"):
            raise ValueError(f"{path} {prefix} нет сечения")
        row[prefix[:-1] + "_overlap_cm2"] = round(
            (sum(s.area for s in shapes) - shapely.union_all(shapes).area) * 10000, 3
        )
    gaps = [
        gap(faces, groups["yard:terrain"])
        for key, faces in groups.items()
        if key.endswith(":support")
    ]
    row["supports"] = len(gaps)
    row["gap_mm"] = round(max([0, *gaps]) * 1000, 2)
    return row


if __name__ == "__main__":
    for i, name in enumerate(sys.argv[1:]):
        result = measure(Path(name))
        if not i:
            writer = csv.DictWriter(sys.stdout, fieldnames=result, lineterminator="\n")
            writer.writeheader()
        writer.writerow(result)
