"""Ортогональная проекция фактических деталей на плоскости стен."""

import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from coverage import meshes, pos


def underside(roofs, xy):
    heights = np.full(len(xy), np.inf)
    for a, b, c in roofs:
        v = np.array([b - a, c - a])[:, [0, 2]]
        if abs(np.linalg.det(v)) < 1e-10:
            continue
        uv = (xy - a[[0, 2]]) @ np.linalg.inv(v)
        valid = (uv.min(axis=1) >= -1e-6) & (uv.sum(axis=1) <= 1.000001)
        y = a[1] + uv @ np.array([b[1] - a[1], c[1] - a[1]])
        heights[valid] = np.minimum(heights[valid], y[valid])
    if not np.isfinite(heights).all():
        raise ValueError("Разрыв в покрытии над стеной")
    return heights


def measure(plan, path):
    parts = list(meshes(path))
    solid = {"wall", "ground_storey", "upper_storey", "gable_field", "plinth"}
    fills = {"glass", "door", "frame", "threshold", "garage_gate", "mullion", "sill", "cheek"}

    def collect(roles):
        arr = np.vstack(
            [
                p
                for layer, c, p in parts
                if (c in roles and layer != "yard")
                or (
                    "roof" in roles
                    and layer == "roof"
                    and c in {"detail", "roof_window", "glass", "frame"}
                )
            ]
        )
        arr[:, 2] *= -1
        return arr.reshape(-1, 3, 3)

    groups = collect(solid), collect(fills)
    roofs = collect({"roof"})
    for w in plan["walls"]:
        a, b = pos(w["start"]), pos(w["end"])
        length = np.linalg.norm(b - a)
        u = (b - a) / length
        width = int(round(length * 100)) + 1
        limit = underside(roofs, a + np.arange(width)[:, None] * u / 100) * 100
        h = int(limit.max())
        canvas = np.zeros((h + 101, width), np.uint8)
        for i, tri in enumerate(groups, 1):
            xy = tri[:, :, [0, 2]] - a
            dist = xy @ np.array([-u[1], u[0]])
            ids = (abs(dist).max(1) < (0.03 if i == 1 else 0.27)) & (np.ptp(dist, axis=1) < 0.01)
            points = np.rint(np.stack([xy[ids] @ u, tri[ids, :, 1]], axis=2) * 100).astype(np.int32)
            for poly in points:
                cv2.fillConvexPoly(canvas, poly, i)
        blocked = []
        for o in plan["openings"]:
            if o["wall_id"] != w["wall_id"]:
                continue
            x = round((o["offset_m"] + o["width_m"] / 2) * 100)
            y = round((o["sill_m"] + o["height_m"] / 2) * 100)
            if canvas[y, x] != 2:
                blocked.append(o["opening_id"])
        exposed = np.arange(h)[:, None] < limit - 3
        holes = ((canvas[:h] == 0) & exposed)[5:, 2:-2].astype(np.uint8)
        _, _, st, _ = cv2.connectedComponentsWithStats(holes)
        largest = max(st[1:], key=lambda row: row[4], default=[0] * 5)
        yield [w["wall_id"], int(holes.sum()), *map(int, largest), "|".join(blocked)]


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["slot", "wall", "cm2", "x", "y", "w", "h", "largest", "unconfirmed"])
    for k, item in data.items():
        for row in measure(item["plan"], Path(sys.argv[2]) / f"{k}-mesh.glb"):
            out.writerow([k, *row])
