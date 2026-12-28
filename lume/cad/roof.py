"""Скаты по уравнению плоскости. Ось глубины направлена в дом."""

from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
from itertools import pairwise

import numpy
from shapely import LineString, Polygon, box, union_all

from lume.cad import roof_dormers
from lume.cad.layers import Layer, texture
from lume.cad.model import eave_z
from lume.cad.palette import METAL, ROOF, shade, srgb
from lume.contracts.enums import MaterialKind

OVERHANG_M = 0.65
DEPTH_M = 0.12


def plane(triangle):
    a, b, c = numpy.array(triangle, dtype=float)
    n = numpy.cross(b - a, c - a)
    n /= numpy.linalg.norm(n)
    n *= numpy.copysign(1.0, n[2])
    return tuple(map(float, numpy.round([*n, n @ a], 8)))


def groups(triangles):
    planes = defaultdict(list)
    for tri in triangles:
        planes[plane(tri)].append(tri)
    return list(planes.items())


def surface(details, normal):
    color = srgb(details.roof_color) if details else ROOF
    return shade(color, 0.91 + 0.16 * normal[0] - 0.13 * normal[1] + 0.09 * normal[2])


@lru_cache(maxsize=4)
def _assembly(triangles, walls, details, mode):
    # У всех ортогональных проекций и трёхмерного экспорта одни и те же врезки.
    return roof_dormers.assembly((walls, details, mode), groups(triangles))


def assembly(data):
    return _assembly(data.roof_triangles, data.plan.walls, data.details, data.lighting_mode)


def positioned(view, data):
    dx, dy = view.direction()
    material = data.details.roof_material if data.details else MaterialKind.STANDING_SEAM
    clip = box(-OVERHANG_M, -50, view.record.width_m + OVERHANG_M, 200)
    panels, features = assembly(data)
    for i, (normal, faces) in enumerate(panels):
        if normal[0] * dy - normal[1] * dx <= 1e-8:
            continue
        raw = union_all([Polygon([view.project(p) for p in tri]) for tri in faces], grid_size=1e-8)
        shape = raw.intersection(clip)
        if shape.area <= 1e-8:
            continue
        pts = [p for tri in faces for p in tri]
        depth = sum(x * dy - y * dx for x, y, _ in pts) / len(pts)
        part = Layer(
            f"roof:main:{i}",
            "roof",
            shape,
            surface(data.details, normal),
            material=material,
            grid=texture(material),
            attrs={"data-roof-face": str(i), "data-roof": "1"},
        )
        yield depth, part
    yield from _project(view, features, clip)


def _project(view, features, clip):
    dx, dy = view.direction()
    for idx, (axis, layer, faces) in enumerate(features):
        dot = axis.dx * dx + axis.dy * dy
        if dot < -1e-6:
            continue
        shape = roof_dormers.projection(faces, view.project).intersection(clip)
        if shape.area > 1e-8:
            mx, my = axis.xy(axis.length / 2)
            pts = [p for tri in faces for p in tri]
            base = (
                mx * dy - my * dx + 0.01
                if dot > 1e-6
                else sum(x * dy - y * dx for x, y, _ in pts) / len(pts)
            )
            yield base + 1e-5 * idx, replace(layer, shape=shape)


def _below(p):
    return p[0], p[1], p[2] - DEPTH_M


def edging(triangles, panels):
    """Торец по свободным рёбрам скатов, в том числе над щипцами."""
    border = set()
    for triangle in triangles:
        for a, b in pairwise((*triangle, triangle[0])):
            border.symmetric_difference_update([(min(a, b), max(a, b))])
    faces = [tuple(map(_below, reversed(f))) for _, panel in panels for f in panel]
    for a, b in sorted(border):
        c, d = _below(b), _below(a)
        faces.extend(((a, b, c), (a, c, d)))
    return tuple(faces)


def seams(triangles):
    edges = defaultdict(dict)
    for normal, faces in groups(triangles):
        for tri in faces:
            for a, b in pairwise((*tri, tri[0])):
                edges[tuple(sorted((a, b)))][normal] = next(p for p in tri if p not in (a, b))
    for edge, normals in edges.items():
        if len(normals) > 1:
            a, b = edge
            # За ендовой соседний скат выше продолжения первого.
            first, other = list(normals)[:2]
            higher = numpy.dot(first[:3], normals[other]) > first[3] + 1e-6
            kind = "valley" if higher else ("ridge" if a[2] == b[2] else "hip")
            yield a, b, kind


def outlines(view, data):
    clip = box(-OVERHANG_M, -50, view.record.width_m + OVERHANG_M, 200)
    for i, (a, b, kind) in enumerate(seams(data.roof_triangles)):
        line = LineString([view.project(a), view.project(b)]).intersection(clip)
        if not line.is_empty and line.length > 0.001:
            yield Layer(
                f"roof:{kind}:{i}", kind, line.buffer(0.045), METAL, attrs={f"data-{kind}": "1"}
            )


def gable(view, data):
    """Пересечение скатов вертикальной плоскостью внешней грани стены."""
    h = eave_z(view.record.wall_id, view.record.height_m, data.plan)
    return section(view, data.roof_triangles, h)


def section(view, triangles, h):
    w = view.record.width_m
    cut = LineString([view.point(0, 0)[:2], view.point(w, 0)[:2]])
    fields = []
    for (nx, ny, nz, k), faces in groups(triangles):
        for tri in faces:
            edge = Polygon([p[:2] for p in tri]).intersection(cut)
            if edge.length > 1e-7 and nz:
                a, b = (view.project((x, y, (k - nx * x - ny * y) / nz)) for x, y in edge.coords)
                fields.append(Polygon([a, b, (b[0], h), (a[0], h)]).buffer(0))
    return union_all(fields, grid_size=1e-6).intersection(box(0, h, w, h + 100))
