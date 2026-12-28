"""Независимая сверка плана с наружными поверхностями дневного GLB."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
import shapely as sh

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "roof"))
from scan import meshes


def projected(points):
    rings = sh.polygons(points)
    return sh.union_all(rings[sh.area(rings) > 1e-9], grid_size=0.00001)


def pos(v):
    return np.array([v["x"], v["y"]])


def in_plane(triangles, a, b):
    v = b - a
    length = np.linalg.norm(v)
    u = v / length
    xy = triangles[:, :, [0, 2]] - a
    distance = xy @ np.array([-u[1], u[0]])
    mask = np.max(abs(distance), axis=1) < 0.01
    return projected(np.stack([(xy @ u)[mask], triangles[mask, :, 1]], axis=2))


def inspect(plan, path):
    parts = list(meshes(path))

    def select(roles):
        p = np.vstack(
            [
                pos
                for layer, role, pos in parts
                if (role in roles and layer != "yard")
                or (
                    "roof" in roles
                    and layer == "roof"
                    and role in {"roof_window", "glass", "frame"}
                )
            ]
        )
        p[:, 2] *= -1
        return p.reshape(-1, 3, 3)

    roof = select({"roof"})
    walls = select({"wall", "ground_storey", "upper_storey", "gable_field"})
    shape = sh.Polygon([pos(w["start"]) for w in plan["walls"]])
    sky = shape.difference(projected(roof[:, :, [0, 2]])).area
    heights = {w["wing_id"]: w["eave_height_m"] for w in plan["wings"]}
    count = len(plan["openings"])
    partition = 0.0
    joints = 0
    missing = 0
    for wing, h in heights.items():
        if h >= heights["main"]:
            continue
        side = [w for w in plan["walls"] if w["wing_id"] == wing]
        a, b = pos(side[0]["start"]), pos(side[-1]["end"])
        length = np.linalg.norm(b - a)
        if abs(a[1] - b[1]) >= 0.001:
            raise ValueError("Неподдерживаемая ориентация стыка")
        # The roof of the extension ends at this seam.
        low = roof[roof[:, :, 2].max(axis=1) > a[1] + 0.6]
        vertices = low.reshape(-1, 3)
        ends = vertices[np.abs(vertices[:, 2] - a[1]) < 0.001]
        if len(ends) < 3:
            raise ValueError("Нет сечения кровли пристройки")
        ux = (b - a) / length
        edge = np.column_stack(((ends[:, [0, 2]] - a) @ ux, ends[:, 1]))
        profile = sh.MultiPoint(np.vstack((edge, [[0, 0], [length, 0]]))).convex_hull
        zone = sh.box(0.02, 0, length - 0.02, heights["main"] - 0.2).difference(
            profile.buffer(0.02)
        )
        if zone.area <= 0:
            raise ValueError("Нет проверяемой полосы")
        skin = in_plane(walls, a, b)
        partition += sh.box(0.30, 0.2, length - 0.30, h - 0.30).intersection(skin).area
        joints += 1
        missing += zone.difference(skin).area
    return [count, joints, *[round(x, 5) for x in (sky, partition, missing)]]


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["slot", "openings", "joints", "sky_m2", "partition_m2", "missing_m2"])
    for k, item in data.items():
        out.writerow([k, *inspect(item["plan"], Path(sys.argv[2]) / f"{k}-mesh.glb")])
