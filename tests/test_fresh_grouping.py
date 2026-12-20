"""F22. Пространственная группировка окон и совпадающие сводные показатели."""
import copy
import itertools

import pytest

from tools.hybrid.fresh import grouping


def test_combinations_and_no_adjacent_edges():
    assert set(grouping.CHOICES) == {(0, 2), (0, 3), (0, 4), (1, 3), (1, 4), (2, 4)}
    for layout in grouping.CHOICES:
        groups = grouping.groups(layout)
        assert sorted(map(len, groups)) == [1, 1, 2, 2]
        assert list(itertools.chain(*groups)) == list(range(6))
    with pytest.raises(ValueError):
        grouping.groups((1, 2))


@pytest.mark.parametrize('height,room', list(itertools.product(('outer', 'inner', 'equal'),
                                                           ('outer', 'inner'))))
def test_same_wall_different_connections(height, room):
    row = grouping.windows(height)
    a, b = [grouping.measure(row, layout) for layout in grouping.PAIRS.values()]
    assert a['metrics'] == b['metrics']
    assert a['fields'] != b['fields']
    assert sorted(right-left for left, _, right, _ in a['fields']) == sorted(
        right-left for left, _, right, _ in b['fields'])
    score = grouping.winners(row, room)
    assert score['room'] == [list(grouping.PAIRS[room])]
    if height == 'equal':
        assert len(score['height']) == 6
    else:
        assert score['height'] == [list(grouping.PAIRS[height])]
    assert grouping.verify(row, room)['parts'] > 0


def test_area_and_axes_sensitive_to_drift():
    row = grouping.windows('inner')
    shifted = copy.deepcopy(row)
    shifted[1][0] += 50
    a, b = [grouping.measure(shifted, layout) for layout in grouping.PAIRS.values()]
    assert a['metrics']['area'] - b['metrics']['area'] == 100*(grouping.TOP - grouping.LOW)
    with pytest.raises(ValueError, match='площади'):
        grouping.verify(shifted, 'outer')


@pytest.mark.parametrize('index,value', [(0, 0), (1, 3500), (2, 10), (3, 3000)])
def test_bad_panel(index, value):
    row = grouping.windows('equal')
    row[0][index] = value
    with pytest.raises(ValueError):
        grouping.measure(row, grouping.PAIRS['outer'])


@pytest.mark.parametrize('height,room', [('outer', 'inner'), ('inner', 'outer')])
def test_penalty_intervals(height, room):
    row = grouping.windows(height)
    ranking = grouping.tradeoff(row, room)
    assert ranking[0]['best'] == [list(grouping.PAIRS[height])]
    assert ranking[-1]['best'] == [list(grouping.PAIRS[room])]
    assert all(len(entry['best']) > 1 for entry in ranking if entry['from'] == entry['to'])
    for penalty in range(0, 2001, 25):
        segment = next(r for r in ranking if r['from'] <= penalty <= r['to'])
        assert segment['best'] == grouping.winners(row, room, penalty)['combined']


def test_only_two_centered_layouts():
    for height in grouping.SEQUENCE:
        row = grouping.windows(height)
        options = list(grouping.costs(row, 'inner'))
        assert {tuple(o["layout"]) for o in options if o["shift"] == 0} == set(
            grouping.PAIRS.values()
        )
        assert len({o['metrics']['area'] for o in options}) == 1
        assert len({o['metrics']['perimeter'] for o in options}) == 1
        for opt in options:
            expected = grouping.measure(row, tuple(opt['layout']))
            assert opt['fields'] == expected['fields']
            assert opt['metrics'] == expected['metrics']
