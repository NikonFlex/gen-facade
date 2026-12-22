import numpy
import pytest

from tools.hybrid.gf813 import rhythm


def test_axes_and_gaps_are_independent():
    base = numpy.array([[0, 100], [300, 400], [600, 700]], float)
    assert rhythm.change(base, base + 10) == pytest.approx([0, 0])
    moved = base.copy()
    moved[1] += 10
    assert rhythm.change(base, moved) == pytest.approx([20, 20])
    wider = base.copy()
    wider[0] += [-10, 10]
    assert rhythm.change(base, wider) == pytest.approx([0, 10])
    assert rhythm.change(moved, base) == pytest.approx([-20, -20])
    with pytest.raises(ValueError):
        rhythm.change(base[:2], base[:2])


def test_inward_motions_are_decoded_with_opposite_signs():
    assert rhythm.decode(numpy.array([10, -10, -5, -5])).tolist() == [[10, 10], [-5, 5]]
    with pytest.raises(ValueError):
        rhythm.decode(numpy.array([10, numpy.nan]))
