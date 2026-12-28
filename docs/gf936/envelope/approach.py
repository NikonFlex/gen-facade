"""Высота ближайшей опоры снаружи служебного выхода и ворот."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from coverage import meshes, pos


def surface(p, xy):
    tri = p.reshape(-1, 3, 3)
    plane = tri[:, :, [0, 2]]
    keep = np.all((xy >= plane.min(1) - 1e-6) & (xy <= plane.max(1) + 1e-6), axis=1)
    for a, b, c in tri[keep]:
        v = np.array([b - a, c - a])[:, [0, 2]]
        if abs(np.linalg.det(v)) < 1e-9:
            continue
        uv = (xy - a[[0, 2]]) @ np.linalg.inv(v)
        if uv.min() >= -1e-6 and uv.sum() <= 1.000001:
            yield a[1] + uv @ np.array([b[1] - a[1], c[1] - a[1]])


def measure(item, path):
    plan = item["plan"]
    parts = []
    for _, role, p in meshes(path):
        if p[:, 1].min() > 0.11:
            continue
        p[:, 2] *= -1
        parts.append((role, p))
    walls = {w["wall_id"]: w for w in plan["walls"]}
    for o in plan["openings"]:
        role = item["doors"].get(o["opening_id"])
        if role not in ("service_side", "garage_gate"):
            continue
        w = walls[o["wall_id"]]
        a, b = pos(w["start"]), pos(w["end"])
        u = (b - a) / np.linalg.norm(b - a)
        n = np.array([u[1], -u[0]])
        for t in (0.2, 0.5, 0.8):
            xy = a + (o["offset_m"] + t * o["width_m"]) * u + 0.2 * n
            hits = [(y, c) for c, p in parts for y in surface(p, xy) if y <= 0.11]
            y, c = max(hits, default=(float("-inf"), "missing"))
            yield [role, w["wall_id"], t, c, round(o["sill_m"] - y, 4)]


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["slot", "type", "wall", "fraction", "support", "drop_m"])
    for k, item in data.items():
        if set(item["doors"].values()) & {"service_side", "garage_gate"}:
            for row in measure(item, Path(sys.argv[2]) / f"{k}-mesh.glb"):
                out.writerow([k, *row])
