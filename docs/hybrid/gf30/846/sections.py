"""Planar sections of synthetic masses, in metres. No structural inference."""

import json
import sys
from itertools import product
from math import isclose

from shapely import Polygon, box, get_parts, union_all
from shapely.affinity import translate
from shapely.geometry import mapping


def check(condition):
    if not condition:
        raise AssertionError


def split(lower, upper):
    if any(not p.is_valid or p.is_empty for p in (lower, upper)):
        raise ValueError("invalid floor")
    shared = lower.intersection(upper)
    if shared.area == 0:
        raise ValueError("no overlap")
    return shared, lower.difference(upper), upper.difference(lower)


def attach(host, wing):
    if any(p.is_empty or not p.is_valid for p in (host, wing)):
        raise ValueError("invalid footprint")
    if host.intersection(wing).area or host.boundary.intersection(wing.boundary).length == 0:
        raise ValueError("invalid joint")
    return host.union(wing)


def check_heights():
    # Coordinates on the host wall are (distance along the edge, elevation).
    main = box(0, 0, 9, 6)
    raised_wing = box(2, 1.5, 6, 4.5)
    exposed = main.difference(raised_wing)
    check(exposed.area == 42)
    check(exposed.covers(box(3, 0.2, 5, 1.3)))
    check(not exposed.covers(box(3, 1, 5, 2)))
    check(exposed.covers(box(3, 4.6, 5, 5.8)))


def check_cases():
    base = box(0, 0, 12, 9)
    wing = box(12, 2, 15, 6)
    void = box(4, 3, 8, 6)
    court = base.difference(void)
    notch = base.difference(box(4, 6, 8, 9))
    bay = Polygon([(12, 2), (14, 3), (14, 5), (12, 6)])
    cases = [
        (base, base, [108, 0, 0]),
        (base, box(1, 1, 11, 8), [70, 38, 0]),
        (base, translate(base, 2), [90, 18, 18]),
        (base, attach(base, bay), [108, 0, 6]),
        (attach(base, wing), base, [108, 12, 0]),
        (notch, base, [96, 0, 12]),
        (court, court, [96, 0, 0]),
        (base, court, [96, 12, 0]),
    ]
    for low, high, expected in cases:
        check([p.area for p in split(low, high)] == expected)
    check(len(court.interiors) == 1 and not notch.interiors)
    check(court.intersection(void).area == 0)
    check(base.boundary.intersection(wing.boundary).length == 4)
    return cases


def check_rejections():
    base = box(0, 0, 12, 9)
    crossed = Polygon([(0, 0), (3, 4), (0, 4), (3, 0)])
    for operation, first, second, reason in [
        (attach, base, Polygon(), "invalid footprint"),
        (attach, Polygon(), base, "invalid footprint"),
        (attach, base, crossed, "invalid footprint"),
        (attach, crossed, base, "invalid footprint"),
        (split, base, crossed, "invalid floor"),
        (split, base, box(12, 0, 14, 2), "no overlap"),
        (split, base, box(13, 0, 15, 2), "no overlap"),
        (attach, base, box(12, 9, 14, 10), "invalid joint"),
        (attach, base, box(11, 2, 14, 6), "invalid joint"),
    ]:
        try:
            operation(first, second)
        except ValueError as exc:
            check(str(exc) == reason)
        else:
            raise AssertionError((first, second))


def surfaces(zones):
    for zone in zones:
        for part in get_parts(zone):
            if part.area:
                yield {"rings": mapping(part)["coordinates"], "area": part.area}


def run(plans):
    check_heights()
    check_rejections()
    parts = []
    for low, high, _ in check_cases():
        parts.extend(surfaces(split(low, high)))
    report = dict(pairs=0, step=0, overhang=0, both=0)
    for lower, upper in product(plans, repeat=2):
        shared, step, overhang = split(lower, upper)
        check(isclose(shared.area + step.area, lower.area))
        check(isclose(shared.area + overhang.area, upper.area))
        report["pairs"] += 1
        report["step"] += int(step.area > 0)
        report["overhang"] += int(overhang.area > 0)
        report["both"] += int(step.area > 0 and overhang.area > 0)
        parts.extend(surfaces((shared, step, overhang)))
    return {"report": report, "parts": parts}


def verify_mesh(rings, faces):
    target = Polygon(rings[0], rings[1:])
    triangles = [Polygon(face) for face in faces]
    if not all(t.area > 0 and t.exterior.is_ccw for t in triangles):
        raise ValueError("orientation")
    cover = union_all(triangles)
    tolerance = 1e-8
    if target.symmetric_difference(cover).area > tolerance:
        raise ValueError("coverage")
    if abs(sum(t.area for t in triangles) - cover.area) > tolerance:
        raise ValueError("overlap")


def check_mesh_rejections():
    a, b, c, d = (0, 0), (1, 0), (1, 1), (0, 1)
    first, second = [a, b, c], [a, c, d]
    for faces, reason in [
        ([first[::-1], second], "orientation"),
        ([first, second, [a, a, b]], "orientation"),
        ([first, first], "coverage"),
        ([first, second, first], "overlap"),
    ]:
        try:
            verify_mesh([[a, b, c, d]], faces)
        except ValueError as exc:
            check(str(exc) == reason)
        else:
            raise AssertionError(faces)


if __name__ == "__main__":
    check_mesh_rejections()
    data = json.load(sys.stdin)
    if sys.argv[1:] == ["--mesh"]:
        for item in data:
            verify_mesh(item["rings"], item["faces"])
    else:
        json.dump(run(list(map(Polygon, data))), sys.stdout)
