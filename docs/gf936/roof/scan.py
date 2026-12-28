"""Дневной GLB витрины. Сравнение точек сетки с верхней поверхностью скатов."""

import csv
import json
import struct
import sys
from pathlib import Path

import numpy as np


def meshes(path):
    b = path.read_bytes()
    size = struct.unpack_from("<I", b, 12)[0]
    d = json.loads(b[20 : 20 + size])
    for n in d["nodes"]:
        a = d["accessors"][d["meshes"][n["mesh"]]["primitives"][0]["attributes"]["POSITION"]]
        v = d["bufferViews"][a["bufferView"]]
        yield (
            n["extras"]["layer"],
            n["extras"]["category"],
            np.frombuffer(
                b, "<f", 3 * a["count"], 28 + size + v.get("byteOffset", 0) + a.get("byteOffset", 0)
            )
            .reshape(-1, 3)
            .astype(float),
        )


def audit(path):
    m = list(meshes(path))
    triangles = np.vstack([p for layer, c, p in m if layer == c == "roof"]).reshape(-1, 3, 3)
    records = []
    for category in (
        "wall",
        "ground_storey",
        "upper_storey",
        "gable_field",
        "eave_cornice",
        "corner_board",
        "fascia",
    ):
        arrays = [p for layer, c, p in m if c == category]
        if not arrays:
            continue
        tri = np.vstack(arrays).reshape(-1, 3, 3)
        p = tri.reshape(-1, 3)
        q = np.roll(tri, 1, axis=1).reshape(-1, 3)
        p = np.vstack(
            [p, (p + q) * 0.5, p * 0.25 + q * 0.75, p * 0.75 + q * 0.25, tri.mean(axis=1)]
        )
        p = p[p[:, 1] >= triangles[:, :, 1].min() - 0.01]
        if not len(p):
            continue
        heights = np.full(len(p), -np.inf)
        for t in triangles:
            a, b, c = t
            v = np.array([b - a, c - a])[:, [0, 2]]
            if abs(np.linalg.det(v)) < 1e-10:
                continue
            uv = (p - a)[:, [0, 2]] @ np.linalg.inv(v)
            valid = (uv.min(axis=1) >= -1e-6) & (uv.sum(axis=1) <= 1.000001)
            h = a[1] + uv @ (t[1:, 1] - a[1])
            heights[valid] = np.maximum(heights[valid], h[valid])
        delta = p[:, 1] - heights
        delta = delta[np.isfinite(delta)]
        if len(delta):
            records.append(
                (
                    category,
                    len(delta),
                    sum(delta > 0.001),
                    sum(abs(delta) <= 0.001),
                    round(delta.max(), 5),
                )
            )
    return records


if __name__ == "__main__":
    w = csv.writer(sys.stdout, lineterminator="\n")
    w.writerow(["slot", "category", "tested", "above", "touch", "max_m"])
    for i in [*range(1, 101), 501, 502, 503]:
        rows = audit(Path(sys.argv[1]) / f"{i}-mesh.glb")
        for row in rows:
            w.writerow([i, *row])
