"""Проверка выходных файлов GLB галереи LUME без импорта генератора."""

import csv
import hashlib
import json
import struct
import sys
from pathlib import Path

import numpy as np


def bounds(raw):
    length = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + length])
    counts = {}
    walls = []
    for n in doc["nodes"]:
        info = n["extras"]
        if not (all(info[k] for k in ["category", "layer", "material"])):
            raise ValueError("Missing node metadata")
        group = info["category"]
        counts[group] = counts.get(group, 0) + 1
        if not (not set(n).intersection(["translation", "rotation", "scale", "matrix"])):
            raise ValueError("Local node transform unsupported")
        for prim in doc["meshes"][n["mesh"]]["primitives"]:
            a = doc["accessors"][prim["attributes"]["POSITION"]]
            v = doc["bufferViews"][a["bufferView"]]
            if not (a["componentType"] == 5126 and a["type"] == "VEC3" and "byteStride" not in v):
                raise ValueError("Unexpected vertex layout")
            pos = 28 + length + v.get("byteOffset", 0) + a.get("byteOffset", 0)
            p = np.frombuffer(raw, "<f4", a["count"] * 3, pos).reshape(-1, 3)
            if not (np.isfinite(p).all()):
                raise ValueError("Nonfinite vertex")
            if not (np.allclose(p.min(0), a["min"]) and np.allclose(p.max(0), a["max"])):
                raise ValueError("Accessor bounds mismatch")
            if group == "wall":
                walls.append(p)
    w, _, d = np.ptp(np.concatenate(walls), axis=0)
    return [round(float(w), 3), round(float(d), 3), len(doc["nodes"]), counts]


def main(root):
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["slot", "w", "d", "nodes", "sha256", "categories"])
    for i in range(1, 101):
        raw = (Path(root) / f"{i}-mesh.glb").read_bytes()
        *size, counts = bounds(raw)
        out.writerow(
            [i, *size, hashlib.sha256(raw).hexdigest(), json.dumps(counts, sort_keys=True)]
        )


if __name__ == "__main__":
    main(sys.argv[1])
