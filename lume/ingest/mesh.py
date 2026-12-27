"""Метрический OBJ. Проекция вертикальных граней, вырезы в их локальных плоскостях."""

from itertools import pairwise

import numpy
from shapely import LineString, Polygon, box, get_parts, union_all
from shapely.ops import polygonize

from lume.contracts import Transform4x4
from lume.ingest.models import XY, Aperture, MetricPlan, PlanOptions, finite, main_wing, segments


def _faces(raw: bytes) -> list[numpy.ndarray]:
    vertices = []
    faces = []
    for line in raw.decode().splitlines():
        fields = line.partition("#")[0].split()
        if fields[:1] == ["v"]:
            vertices.append(tuple(map(finite, fields[1:4])))
        if fields[:1] == ["f"]:
            indices = [int(word.split("/")[0]) for word in fields[1:]]
            if 0 in indices:
                raise ValueError("Нулевой индекс OBJ")
            faces.append(numpy.array([vertices[i - 1 if i > 0 else i] for i in indices]))
    return faces


def _alignment(faces: list[numpy.ndarray]) -> numpy.ndarray:
    normals = numpy.array([numpy.cross(f, numpy.roll(f, -1, axis=0)).sum(axis=0) for f in faces])
    # Из Y и Z выбираем ось наибольшей площади параллельных оснований.
    areas = numpy.linalg.norm(normals, axis=1)
    scores = [areas[numpy.isclose(abs(normals[:, i]), areas)].max(initial=0) for i in (2, 1)]
    up = numpy.eye(3)[(2, 1)[int(numpy.argmax(scores))]]
    vertical = normals[numpy.isclose(normals @ up, 0)]
    normal = vertical[numpy.argmax(numpy.linalg.norm(vertical, axis=1))]
    along = numpy.cross(up, normal)
    along /= numpy.linalg.norm(along)
    rotation = numpy.stack((along, numpy.cross(up, along), up))
    matrix = numpy.eye(4)
    matrix[:3, :3] = rotation
    matrix[:3, 3] = -(numpy.concatenate(faces) @ rotation.T).min(axis=0)
    return matrix


def _walls(faces: list[numpy.ndarray], matrix: numpy.ndarray):
    panels = []
    lines = []
    for face in faces:
        aligned = face @ matrix[:3, :3].T + matrix[:3, 3]
        xy = aligned[:, :2]
        if numpy.ptp(aligned[:, 2]) > 0 and numpy.linalg.matrix_rank(xy - xy[0], tol=1e-9) == 1:
            panels.append(aligned)
            axis = int(numpy.argmax(numpy.ptp(xy, axis=0)))
            limits = [xy[:, axis].argmin(), xy[:, axis].argmax()]
            lines.append(LineString(xy[limits]))
    shell = union_all(list(polygonize(union_all(lines))))
    if not isinstance(shell, Polygon):
        raise ValueError("Не замкнут контур OBJ")
    return panels, list(shell.simplify(1e-9).exterior.coords)


def _cutouts(panels: list[numpy.ndarray], a: XY, b: XY):
    axis = numpy.subtract(b, a)
    length = numpy.linalg.norm(axis)
    axis /= length
    surfaces = []
    for panel in panels:
        delta = panel[:, :2] - a
        if numpy.allclose(delta @ [-axis[1], axis[0]], 0, atol=1e-9):
            surfaces.append(Polygon(numpy.column_stack((delta @ axis, panel[:, 2]))))
    surface = union_all(surfaces)
    extent = box(0, 0, length, surface.bounds[3])
    return [p.bounds for p in get_parts(extent.difference(surface)) if p.area > 1e-9]


def mesh_plan(raw: bytes, options: PlanOptions) -> tuple[MetricPlan, Transform4x4]:
    faces = _faces(raw)
    matrix = _alignment(faces)
    panels, ring = _walls(faces, matrix)
    height = max(float(f[:, 2].max()) for f in panels)
    openings = []
    for i, (a, b) in enumerate(pairwise(ring)):
        for start, sill, end, top in _cutouts(panels, a, b):
            openings.append(
                Aperture(
                    opening_id=f"cut{len(openings)}",
                    wall_id=f"w{i}",
                    offset_m=start,
                    width_m=end - start,
                    sill_m=sill,
                    height_m=top - sill,
                )
            )
    data = MetricPlan(
        walls=segments(ring[:-1]),
        wings=(main_wing(options, height),),
        openings=tuple(openings),
        door_opening_ids=frozenset(o.opening_id for o in openings if o.sill_m < 1e-9),
    )
    return data, Transform4x4(matrix=matrix.tolist())
