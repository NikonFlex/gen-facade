"""Полигон ската и проём на бумаге A3 в масштабе 1:100."""
from xml.etree import ElementTree

import pytest

from tools.hybrid.fresh import proof


def test_roof_front_and_end_from_same_points():
    roof = [[(0, 3, 0), (10, 3, 0), (7, 5, -3), (3, 5, -3),
             (0, 3, -6), (10, 3, -6)]]
    assert set(proof.outline(roof, 'N', (10, 6))) == {(0, 30), (100, 30), (70, 50), (30, 50)}
    assert set(proof.outline(roof, 'E', (10, 6))) == {(0, 30), (60, 30), (30, 50)}


def test_projected_glazing_and_control_in_millimetres():
    mark = dict(kind='window', block=[600, 500, 1500, 2600])
    node = ElementTree.fromstring(proof.glyph('W01', mark))
    assert node.attrib['id'] == 'W01'
    outer, fixed = node.findall('rect')
    def coords(r):
        return [float(r.attrib[k]) for k in ('x', 'y', 'width', 'height')]
    assert coords(outer) == [6, -26, 9, 21]
    assert coords(fixed) == [6, -21, 9, 12]
    mark['kind'] = 'glazed_door'
    mark['block'][1] = 0
    assert len(ElementTree.fromstring(proof.glyph('D', mark)).findall('rect')) == 1


@pytest.mark.parametrize('bad', [[0, 0, 0, 10], [0, -50, 900, 2000], [8, 460, 700, 300]])
def test_degenerate_or_negative_blocks_fail(bad):
    with pytest.raises(ValueError):
        proof.glyph('W', dict(kind='window', block=bad))


def test_reject_shift_missing_or_duplicate_in_print():
    from tools.hybrid.fresh.proof_check import error

    target = [[3, 5, 12, 26], [90, 5, 99, 26]]
    assert error(target[::-1], target) == 0
    assert error([], []) == 0
    for copy in [target[:1], target[1:]*2, [[3, 5, 12, 26], [91, 5, 100, 26]]]:
        with pytest.raises(ValueError):
            error(copy, target)
