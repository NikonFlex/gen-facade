"""Стена с перепадом уровней. Срезы, рамы и стёкла считаются отдельно."""
import pytest

from tools.hybrid.fresh.storefront import bands, observed, visible
from tools.hybrid.fresh.storefront_pdf import align, gaps, layout


def test_transoms_and_double_door():
    wall = {'door': (0, 0, 2000, 2100), 'a': (0, 2200, 950, 2600),
            'b': (1050, 2200, 2000, 2600)}
    assert visible(wall, 2100) == []
    assert bands(wall) == [(0, 2100, ['door']), (2100, 2200, []), (2200, 2600, ['a', 'b'])]
    assert observed(wall, [0, 500], 1900)['unique'] == 3
    assert observed(wall, [0, 500], 1300)['unique'] == 1
    assert observed(wall, [0, 500], 1300)['raw'] == 2


def test_posts_do_not_split_block_on_thin_ink():
    import numpy
    pic = numpy.full((10, 200), 255)
    pic[:, :8] = pic[:, 63:70] = pic[:, 73:77] = pic[:, 190:] = 0
    pic[:3, 108:120] = 0
    assert gaps(pic, 1, 4) == [(8, 63), (77, 190)]


def test_double_door_panels_share_one_opening():
    row = [(100*i, 0, 100*i+80, 1600) for i in range(8)]
    transoms = [(a, 1800, b, 2400) for a, _, b, _ in row[2:]]
    boxes = layout(row + transoms)
    assert len(boxes) == 13
    assert boxes['L2'] == (300, 0, 480, 1600)
    assert boxes['T2'][2] == 380 and boxes['T3'][0] == 400
    with pytest.raises(ValueError):
        layout(row + transoms[:-1])


def test_relative_errors_keep_local_discrepancies():
    assert align([5, 15, 25], [0, 10, 20]) == [0, 0, 0]
    assert align([5, 15, 28], [0, 10, 20]) == [-1, -1, 2]
    with pytest.raises(ValueError):
        align([5, 15], [0])


def test_anonymous_assignment_and_level_constraint():
    from tools.hybrid.fresh.storefront_match import Policy, solutions

    plan = [[(0, 1000)], [(0, 1000)]]
    panes = [(100, 0, 900, 1100), (100, 1500, 900, 1800)]
    assert len(solutions(plan, panes, 15, Policy.FREE)) == 2
    assert len(solutions(plan, panes, 15, Policy.ORDERED)) == 1
    assert not solutions(plan, panes[:1], 15, Policy.ORDERED)
    assert not solutions(plan[:1], panes, 15, Policy.ORDERED)


def test_anonymous_double_and_door_split():
    from tools.hybrid.fresh.storefront_match import Policy, solutions

    plan = [[(0, 2000)], [(0, 900), (1100, 2000)]]
    front = [(50, 0, 850, 2000), (1150, 0, 1950, 2000),
             (50, 2200, 850, 2550), (1150, 2200, 1950, 2550)]
    groups = solutions(plan, front, 15, Policy.ORDERED)
    assert groups == [((0, 1), (2,), (3,))]
    assert not solutions(plan, front*2, 15, Policy.ORDERED)
    assert not solutions(plan, [*front, (500, 3000, 1500, 3300)], 15, Policy.ORDERED)
    assert len(solutions(plan, front, 15, Policy.FREE)) == 2


def test_repeated_hits_require_explicit_permission():
    from tools.hybrid.fresh.storefront_match import Policy, solutions

    high = [(0, 1000), (1500, 2500)]
    plan = [[(0, 1000)], high]
    front = [(50, 0, 950, 2000), (1550, 1200, 2450, 2000)]
    assert not solutions(plan, front, 30, Policy.ORDERED)
    assert solutions(plan, front, 30, Policy.REPEATED) == [((0,), (0,), (1,))]
    assert not solutions([high[:1]*2], front[:1], 30, Policy.REPEATED)


def test_pane_bounds_and_one_to_one_after_registration():
    from tools.hybrid.fresh.storefront_scores import rate

    targets = [(0, 0, 900, 2000), (0, 2200, 900, 2800)]
    panes = [(100, 0, 800, 2000)]*2
    assert rate(panes, targets)['tp75'] == 1
    assert rate(panes, targets)['x75'] == 2
    assert rate(panes, targets)['f75'] == .5


def test_post_groups_not_ink_count():
    import numpy

    from tools.hybrid.fresh.storefront_posts import lines

    cut = numpy.full((100, 200), 255)
    cut[:, [1, 23, 45, 196]] = 0
    cut[:40, 100:120] = 0
    assert lines(cut, 1, 160) == 1
    cut[:, [120, 139]] = 0
    assert lines(cut, 1, 160) == 2
    assert lines(numpy.full_like(cut, 255), 1, 160) == 0


def test_same_centre_does_not_confirm_same_ends():
    from tools.hybrid.fresh.storefront_repeat import discrepancy, register

    assert register([(1, 3), (4, 6)], [(0, 10)], True) == [(0, 4), (6, 10)]
    assert register([(1, 3), (4, 6)], [(0, 10)], False) == [(2.5, 4.5), (5.5, 7.5)]
    assert discrepancy([(0, 10), (2, 8), (2, 5)], [(0,), (0,), (1,)]) == [2]


def test_narrow_post_cannot_carry_added_line():
    import numpy

    from tools.hybrid.fresh.storefront_posts import controls

    with pytest.raises(ValueError):
        controls(numpy.full((100, 40), 255), 1, 160)
