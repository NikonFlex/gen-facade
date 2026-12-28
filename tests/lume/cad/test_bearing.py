"""Проверка площади контакта основания с сеткой рельефа в проекции XY."""

import numpy
import pytest
import shapely


def test_seams_inside_footprint():
    # Четыре совпадающих угла не выявят углубление в центре основания.
    a, b, c, d = ((0, 0, 0), (1, 0, 0), (1, 1, 1), (0, 1, 1))
    pad = [(a, b, c), (a, c, d)]
    pit = [(a, b, (0.5, 0.5, 0.4)), (b, c, (0.5, 0.5, 0.4)), (a, c, d)]
    assert unsupported_area(pad, pit) == pytest.approx(0.5)
    assert unsupported_area(pad, [(a, b, d), (b, c, d)]) == pytest.approx(0)
    assert unsupported_area(numpy.asarray(pad) + (0, 0, 0.01), pad) == pytest.approx(1)


def _planes(faces):
    for tri in numpy.asarray(faces).reshape((-1, 3, 3)):
        plan = shapely.Polygon(tri[:, :2])
        if plan.area > 1e-10:
            matrix = numpy.column_stack((tri[:, :2], numpy.ones(3)))
            yield plan, numpy.linalg.solve(matrix, tri[:, 2])


def unsupported_area(faces, terrain):
    """Площадь проекции без контакта при допуске 0,1 мм после записи float32."""
    field = list(_planes(terrain))
    footprint, contacts = [], []
    for face, plane in _planes(faces):
        footprint.append(face)
        for mask, grade in field:
            piece = face.intersection(mask)
            if piece.area < 1e-10:
                continue
            # Разность отметок линейна на пересечении двух треугольников.
            coords = shapely.get_coordinates(piece)
            dz = numpy.column_stack((coords, numpy.ones(len(coords)))) @ (plane - grade)
            if max(abs(dz)) <= 1e-4:
                contacts.append(piece)
    return (shapely.union_all(footprint) - shapely.union_all(contacts)).area
