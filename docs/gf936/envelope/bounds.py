"""Размеры рам фиксированных проёмов в выгрузке галереи."""

import csv
import json
import struct
import sys
from pathlib import Path

import numpy as np


def compare(plan, path):
    b = path.read_bytes()
    size = struct.unpack_from("<I", b, 12)[0]
    doc = json.loads(b[20 : 20 + size])
    nodes = {n["name"]: n for n in doc["nodes"]}
    walls = {w["wall_id"]: w for w in plan["walls"]}
    for o in plan["openings"]:
        ident = o["opening_id"]
        node = nodes.get(f"opening:{ident}:frame")
        if not node:
            yield [ident, "missing", "", "", ""]
            continue
        acc = doc["accessors"][
            doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]
        ]
        wall = walls[o["wall_id"]]
        a = np.array([wall["start"]["x"], -wall["start"]["y"]])
        v = np.array([wall["end"]["x"], -wall["end"]["y"]]) - a
        u = v / np.linalg.norm(v)
        ext = sorted((np.array(acc[k])[[0, 2]] - a) @ u for k in ("min", "max"))
        x = o["offset_m"]
        y = o["sill_m"]
        delta = [
            ext[0] - x,
            ext[1] - x - o["width_m"],
            acc["min"][1] - y,
            acc["max"][1] - y - o["height_m"],
        ]
        yield [ident, *[round(float(z), 5) for z in delta]]


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["slot", "id", "left_m", "right_m", "bottom_m", "top_m"])
    for k, item in data.items():
        for row in compare(item["plan"], Path(sys.argv[2]) / f"{k}-mesh.glb"):
            out.writerow([k, *row])
