"""Сходство масок окон в относительных координатах непустых стен."""

from math import hypot

import shapely


def normalize(boxes, width, height):
    return shapely.union_all(
        [
            shapely.box(x / width, y / height, (x + w) / width, (y + h) / height)
            for x, y, w, h in boxes
        ]
    )


def walls(plan):
    heights = {wing.wing_id: wing.eave_height_m for wing in plan.wings}
    for wall in plan.walls:
        boxes = [
            (o.offset_m, o.sill_m, o.width_m, o.height_m)
            for o in plan.openings
            if not o.is_main_entrance and o.wall_id == wall.wall_id
        ]
        if boxes:
            width = hypot(wall.start.x - wall.end.x, wall.start.y - wall.end.y)
            yield normalize(boxes, width, heights[wall.wing_id])


def best(query, candidates):
    if not len(candidates):
        return None
    common = shapely.area(shapely.intersection(query, candidates))
    return float(max(common / (query.area + shapely.area(candidates) - common)))
