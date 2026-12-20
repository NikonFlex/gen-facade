"""F24. Проверки в пикселях, без зависимости от публикации или её размеров."""
import numpy
import pytest

from tools.hybrid.fresh import ramirans


def test_recover_strokes_from_pairs_and_missing_post():
    stripes = numpy.zeros((10, 160), bool)
    for x in (10, 40, 70, 100, 130):
        stripes[:8, [x-3, x+3]] = True
    assert ramirans.lines(stripes, 7, 8) == [10, 40, 70, 100, 130]
    stripes[:, 65:75] = False
    with pytest.raises(ValueError, match='регуляр'):
        ramirans.check_grid(ramirans.lines(stripes, 7, 8), 3)


def test_two_independent_grids():
    assert ramirans.compare([0, 40, 80], [1, 21, 41, 61, 81])['delta'] == [1, 1, 1]
    with pytest.raises(ValueError):
        ramirans.compare([0, 40, 80], [2, 22, 42, 62])
    with pytest.raises(ValueError):
        ramirans.compare([0, 40, 80], [11, 31, 51, 71, 91])


def test_classification_separates_uncertain_from_wall():
    rgb = numpy.full((10, 121, 3), 255, dtype=float)
    rgb[:, 40:80] = [255, 170, 45]
    rgb[:3, 80:] = [255, 170, 45]
    assert ramirans.classify(rgb, [0, 40, 80, 120], 80)['types'] == ['gap', 'panel', 'unknown']


def test_scale_assumption_and_steps():
    outcome = ramirans.dimensions(10, 4, 1.25, 90)
    assert outcome['axis_area'] == pytest.approx(62.5)
    assert outcome['implied_step'] == pytest.approx(1.5)
    assert ramirans.chains(['panel', 'gap', 'gap', 'unknown', 'gap']) == [[2, 3], [5, 5]]


def test_shift_one_wall_and_compare_without_truncating():
    assert ramirans.changes(['gap', 'panel'], ['gap', 'unknown']) == [2]
    with pytest.raises(ValueError):
        ramirans.changes(['gap', 'panel'], ['gap'])
    assert ramirans.shifted((10, 15, 3, 11, 14), -2) == (8, 13, 3, 9, 12)
