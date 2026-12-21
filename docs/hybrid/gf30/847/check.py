"""Geometry experiment for gf#847. Read probe.mjs JSON from stdin."""

# ruff: noqa: S101
import json
import math
import sys
from collections import defaultdict

import py_straight_skeleton
import shapely

EPS = 1e-5


def coverage(plan, faces):
    assert all(f.is_valid and f.area > 0 for f in faces)
    union = shapely.union_all(faces)
    assert plan.symmetric_difference(union).area < EPS
    assert sum(f.area for f in faces) - union.area < EPS


def plane(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    return -dy / length, dx / length, (dy * a[0] - dx * a[1]) / length


def height(p, xyz):
    return p[0] * xyz[0] + p[1] * xyz[1] + p[2]


def skeleton(name, pts, hip=None, holes=(), count=0):
    plan = shapely.Polygon(pts, holes)
    s = py_straight_skeleton.compute_skeleton(pts, list(holes))
    nodes = [(n.position.x, n.position.y, n.time) for n in s.nodes]
    peak = max(n.time for n in s.nodes)
    faces, planes = [], []
    edges = defaultdict(list)
    for ids in s.get_faces():
        assert ids[0] == ids[-1]
        face = [nodes[i] for i in ids]
        faces.append(shapely.Polygon([v[:2] for v in face]))
        assert faces[-1].exterior.is_ccw
        p = plane(*face[:2])
        planes.append(p)
        assert all(abs(height(p, v) - v[2]) < EPS for v in face)
        for a, b in zip(ids[:-1], ids[1:], strict=True):
            edges[tuple(sorted((a, b)))].append((p, a, b))
    coverage(plan, faces)
    valleys = 0
    for (i, j), adjacent in edges.items():
        a, b = nodes[i], nodes[j]
        if len(adjacent) == 1:
            assert a[2] == b[2] == 0
            continue
        assert len(adjacent) == 2
        # A valley is locally the maximum of the two planes.
        (p, start, end), (q, other_start, other_end) = adjacent
        assert (start, end) == (other_end, other_start)
        nx, ny, _ = plane(nodes[start], nodes[end])
        if nx * (p[0] - q[0]) + ny * (p[1] - q[1]) > EPS:
            valleys += 1
            low, high = sorted([a, b], key=lambda v: v[2])
            assert high[2] - low[2] > EPS and low[2] == 0
            assert plan.boundary.distance(shapely.Point(low[:2])) < EPS
    ring_minima = [min(height(p, v) for p in planes for v in ring) for ring in (pts, *holes)]
    under = min(ring_minima)
    if holes:
        print(name, "inner minima", *(round(value, 5) for value in ring_minima[1:]))
    if hip is not None:
        coverage(plan, [shapely.Polygon(t) for t in hip])
        for tri in hip:
            for v in tri:
                assert abs(min(height(p, v) for p in planes) * 3 / peak - v[2]) < EPS
    print(
        name,
        count,
        "hip" if hip else "-",
        len(faces),
        valleys,
        f"{plan.area:.3f} {peak:.4f} {under:.3f}",
    )
    return valleys


def clear_area(tri, limit):
    kept = []
    for a, b in zip(tri, tri[1:] + tri[:1], strict=True):
        if a[2] >= limit:
            kept.append(a[:2])
        if (a[2] - limit) * (b[2] - limit) < 0:
            t = (limit - a[2]) / (b[2] - a[2])
            kept.append([a[i] + t * (b[i] - a[i]) for i in range(2)])
    return shapely.Polygon(kept).area if len(kept) >= 3 else 0


def contact(post, slab):
    x, y, z = post["local"]
    u, v, w = slab["local"]
    a, b, c = post["size"]
    width, h, d = slab["size"]
    return (
        abs(y + (b + h) / 2 - v) < EPS
        and abs(x - u) + a / 2 <= width / 2 + EPS
        and abs(z - w) + c / 2 <= d / 2 + EPS
        and all(abs(foot[1] - (y - b / 2)) < EPS for foot in post["feet"])
    )


def outlet(start, nodes, downstream, outlets):
    """Single prescribed route. Nodes store hydraulic elevations in metres."""
    visited = set()
    while start not in outlets:
        end = downstream.get(start)
        if end not in nodes or start in visited or nodes[start] - nodes[end] <= EPS:
            return False
        visited.add(start)
        start = end
    return True


def main(data):
    if not __debug__:
        raise RuntimeError("Run without -O to enable geometry assertions")
    print("Three", data["three"])
    print("plan cards core faces valleys area peak minPlane")
    counts = {k: skeleton(k, **v) for k, v in data["plans"].items()}
    assert counts == dict(bar=0, wing=1, court=2, bay=2, cut=0)
    bar = data["plans"]["bar"]["pts"]
    hole = [(4, 3), (4, 6), (8, 6), (8, 3)]
    assert skeleton("hole", bar, holes=[hole]) == 4
    for k, tris in data["profiles"].items():
        coverage(shapely.Polygon(bar), [shapely.Polygon(t) for t in tris])
        area = sum(clear_area(t, 2) for t in tris)
        print(k, "area>=2", round(area, 3))
        assert (
            abs(
                area
                - {
                    "gable": 36,
                    "broken": 108 * (1 - 2 / (3 * (0.3 + 0.6 * 0.7)) * 0.3),
                    "cross": 60,
                }[k]
            )
            < EPS
        )
    for floor, parts in enumerate(data["decks"], 1):
        posts = [p for p in parts if p["part"] == "support"]
        (slab,) = [p for p in parts if p["part"] == "slab"]
        assert all(contact(p, slab) for p in posts)
        assert len(posts) == (4 if floor == 1 else 0)
        (cover,) = [p for p in parts if p["part"] == "cover"]
        assert cover["deck"] == slab["deck"] and cover["wall"] == slab["wall"] == 2
        y = 3.2 * floor - 0.3
        for key, expected in {
            "local": (6, y, 1),
            "center": (6, y, -10),
            "size": (5, 0.16, 2),
        }.items():
            assert math.dist(cover[key], expected) < EPS, (floor, key, cover[key])
        clearance = (
            cover["center"][1] - cover["size"][1] / 2 - (slab["center"][1] + slab["size"][1] / 2)
        )
        assert abs(clearance - 2.82) < EPS
        print("floor", floor, "posts", len(posts), "cover clearance", round(clearance, 5))
        if posts:
            x, y, z = posts[0]["local"]
            assert not contact(dict(posts[0], local=[x - 0.5, y, z]), slab)
    for (u, y), edge, expected_u in zip(data["seam"], data["outer"], (1, 7), strict=True):
        assert math.dist((u, y, edge), (expected_u, 4.2, 3.2)) < EPS, (u, y, edge)
    print(
        "wing seam",
        data["seam"][0][0],
        data["seam"][1][0],
        "heights",
        round(data["seam"][0][1], 5),
        round(data["outer"][0], 5),
    )
    drops = [y - out for (_, y), out in zip(data["seam"], data["outer"], strict=True)]
    print("wing drop", *(round(d, 5) for d in drops))
    assert len(drops) == 2 and all(abs(d - 1) < EPS for d in drops)

    # Extend the actual wing with an illustrative gutter and outlet.
    levels = dict(wall=data["seam"][0][1], edge=data["outer"][0], gutter=3.1, pipe=3.05, out=0.1)
    route = dict(wall="edge", edge="gutter", gutter="pipe", pipe="out")
    assert outlet("wall", levels, route, {"out"})
    assert not outlet("wall", dict(levels, pipe=3.12), route, {"out"})
    assert not outlet("wall", levels, dict(route, pipe="edge"), {"out"})
    assert not outlet("wall", levels, route, set())
    print("wing path: descent accepted, reverse/cycle/no outlet rejected")


if __name__ == "__main__":
    main(json.load(sys.stdin))
