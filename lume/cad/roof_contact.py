"""Подрезка верхней кромки стены внутри толщины кровли."""

from dataclasses import replace
from functools import lru_cache

from shapely import MultiPoint, Polygon, get_coordinates, intersection, intersects_xy

from lume.cad import roof
from lume.contracts.detailing import DecorElementKind

# Толщина торца измеряется по вертикали. Полка над верхом стены входит в эту толщину.
COVER_M = 0.015


def _levels(triangles):
    slopes = [
        (normal, Polygon(tri).buffer(1e-7))
        for normal, faces in roof.groups(triangles)
        for tri in faces
        if normal[2]
    ]

    @lru_cache(maxsize=4096)
    def height(x, y):
        # В месте примыкания низкой пристройки её скат не режет стену высокого крыла.
        return max(
            (
                (k - nx * x - ny * y) / nz
                for (nx, ny, nz, k), area in slopes
                if intersects_xy(area, x, y)
            ),
            default=float("inf"),
        )

    return height


def _seat(vertex, height):
    x, y, z = vertex
    soffit = height(x, y) - roof.DEPTH_M
    if z <= soffit:
        return vertex
    # Монотонная подрезка сохраняет порядок близких вершин у пятки фронтона.
    rise = z - soffit
    return x, y, soffit + rise / (1 + rise / (roof.DEPTH_M - COVER_M))


def _drop(part, vertices, heights, panels):
    gaps = [heights(x, y) - z for x, y, z in vertices]
    gap = min(gaps)
    if part.category in (DecorElementKind.EAVE_CORNICE, "fascia", "gutter"):
        # Минимум над горизонтальной доской бывает на ендове между её концами.
        z_top = max(z for _, _, z in vertices)
        span = MultiPoint([(x, y) for x, y, z in vertices if z == z_top]).convex_hull
        points = get_coordinates(intersection(panels, span))
        middle = min((heights(x, y) - z_top for x, y in points), default=gap)
        # Не выделяем отдельную подрезку из-за округления исходных высот до мм.
        if middle < gap - 0.001:
            gap = middle
    return COVER_M - gap


def _trim(part, heights, panels):
    if part.layer == "wall" or part.category in (
        DecorElementKind.TIMBER_BEAM_V,
        DecorElementKind.TIMBER_BEAM_H,
        DecorElementKind.TIMBER_BRACE,
        "drain",
    ):
        return {p: _seat(p, heights) for face in part.faces for p in face}
    if part.category in (
        DecorElementKind.GABLE_BARGEBOARD,
        DecorElementKind.EAVE_CORNICE,
        "fascia",
        "gutter",
        "funnel",
    ):
        vertices = {p for face in part.faces for p in face}
        drop = _drop(part, vertices, heights, panels)
        if drop > 0:
            return {p: (p[0], p[1], p[2] - drop) for p in vertices}
    return {}


def fitted(parts, data):
    triangles = data.roof_triangles
    items = data.details.decor_placements if data.details else ()
    # Парапет 127 стоит на кровле. Его положение задано отдельно от карниза.
    parapets = {f"decor:{item.decor_id}" for item in items if item.catalog_item_id == 127}
    heights = _levels(triangles)
    panels = [Polygon(tri) for tri in triangles]
    for part in parts:
        fitted_points = {} if part.name in parapets else _trim(part, heights, panels)
        if fitted_points:
            faces = tuple(tuple(fitted_points[p] for p in face) for face in part.faces)
            yield replace(part, faces=faces)
        else:
            yield part
