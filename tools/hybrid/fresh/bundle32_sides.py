"""Project studio wall segments to clockwise Python sides, retaining exterior x."""

import math

from genfacade.schema import EPS, Opening, OpeningKind, Side, signed_area

KINDS = {"window": OpeningKind.WINDOW, "entry": OpeningKind.ENTRANCE, "exit": OpeningKind.DOOR}


def segment(wall, start, end):
    """The host of an attached wing contributes two disjoint segments."""
    x, y = wall["start"]
    a, b = wall["end"]
    length = math.hypot(a - x, b - y)
    dx, dy = (a - x) / length, (b - y) / length
    left = (start[0] - x) * dx + (start[1] - y) * dy
    right = (end[0] - x) * dx + (end[1] - y) * dy
    if left < -EPS or right > length + EPS or right <= left:
        return None
    if any(abs((u - x) * dy - (v - y) * dx) > EPS for u, v in (start, end)):
        return None
    return wall, left, right, (dy, -dx)


def side_for(index, match, level, height):
    wall, left, right, normal = match
    openings = []
    for obj in wall["openings"]:
        if math.floor(obj["b"] / height) + 1 != level or not left <= obj["u"] <= right:
            continue
        x = obj["u"] - obj["width"] / 2 - left
        if x < -EPS or x + obj["width"] > right - left + EPS:
            raise ValueError("Проём выходит за сторону")
        openings.append(Opening(kind=KINDS[obj["kind"]], x_m=x, width_m=obj["width"]))
    entrance = any(o.kind is OpeningKind.ENTRANCE for o in openings)
    return Side(
        index=index,
        length_m=right - left,
        orientation=normal,
        openings=openings,
        has_entrance=entrance,
    )


def storey_sides(house, storey):
    level = storey["floor"]
    pts = storey["pts"]
    # Start at the end of the entry wall, then walk clockwise (y up).
    outline = [pts[1], pts[0], *reversed(pts[2:])]
    if signed_area(outline) >= -EPS:
        raise ValueError("Изменён обход контура")
    walls, sides = [], []
    for i, end in enumerate(outline):
        start = outline[(i + 1) % len(outline)]
        matches = [segment(w, start, end) for w in house["walls"] if w.get("floor", level) == level]
        (match,) = filter(None, matches)
        walls.append(match[0]["index"])
        sides.append(side_for(i, match, level, house["c"]["level"]))
    if level == 1 and not sides[0].has_entrance:
        raise ValueError("Первая сторона должна содержать вход")
    return {
        "floor": level,
        "outline": outline,
        "walls": walls,
        "sides": [s.model_dump(mode="json") for s in sides],
    }


def annotations(house):
    levels = [storey_sides(house, s) for s in house["storeys"]]
    total = sum(len(s["openings"]) for level in levels for s in level["sides"])
    if total != sum(len(w["openings"]) for w in house["walls"]):
        raise ValueError("Не все проёмы перенесены в разметку")
    return levels
