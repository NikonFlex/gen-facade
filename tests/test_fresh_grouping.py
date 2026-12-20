"""F22. Пространственная группировка окон и совпадающие сводные показатели."""
import copy
import itertools

import pytest

from tools.hybrid.fresh import grouping as g


def test_combinations_and_no_adjacent_edges():
    assert set(g.CHOICES) == {(0, 2), (0, 3), (0, 4), (1, 3), (1, 4), (2, 4)}
    for layout in g.CHOICES:
        groups = g.groups(layout)
        assert sorted(map(len, groups)) == [1, 1, 2, 2]
        assert list(itertools.chain(*groups)) == list(range(6))
    with pytest.raises(ValueError):
        g.groups((1, 2))


@pytest.mark.parametrize('height,room', list(itertools.product(('outer', 'inner', 'equal'),
                                                           ('outer', 'inner'))))
def test_same_wall_different_connections(height, room):
    row = g.windows(height)
    a, b = [g.measure(row, grouping) for grouping in g.PAIRS.values()]
    assert a['metrics'] == b['metrics']
    assert a['fields'] != b['fields']
    assert sorted(right-left for left, _, right, _ in a['fields']) == sorted(
        right-left for left, _, right, _ in b['fields'])
    score = g.winners(row, room)
    assert score['room'] == [list(g.PAIRS[room])]
    if height == 'equal':
        assert len(score['height']) == 6
    else:
        assert score['height'] == [list(g.PAIRS[height])]
    assert g.verify(row, room)['parts'] > 0


def test_area_and_axes_sensitive_to_drift():
    row = g.windows('inner')
    shifted = copy.deepcopy(row)
    shifted[1][0] += 50
    a, b = [g.measure(shifted, grouping) for grouping in g.PAIRS.values()]
    assert a['metrics']['area'] - b['metrics']['area'] == 100*(g.TOP - g.LOW)
    with pytest.raises(ValueError, match='площади'):
        g.verify(shifted, 'outer')


@pytest.mark.parametrize('index,value', [(0, 0), (1, 3500), (2, 10), (3, 3000)])
def test_bad_panel(index, value):
    row = g.windows('equal')
    row[0][index] = value
    with pytest.raises(ValueError):
        g.measure(row, g.PAIRS['outer'])


@pytest.mark.parametrize('height,room', [('outer', 'inner'), ('inner', 'outer')])
def test_penalty_intervals(height, room):
    row = g.windows(height)
    ranking = g.tradeoff(row, room)
    assert ranking[0]['best'] == [list(g.PAIRS[height])]
    assert ranking[-1]['best'] == [list(g.PAIRS[room])]
    assert all(len(entry['best']) > 1 for entry in ranking if entry['from'] == entry['to'])
    for penalty in range(0, 2001, 25):
        segment = next(r for r in ranking if r['from'] <= penalty <= r['to'])
        assert segment['best'] == g.winners(row, room, penalty)['combined']


def test_only_two_centered_layouts():
    for height in g.SEQUENCE:
        row = g.windows(height)
        options = list(g.costs(row, 'inner'))
        assert {tuple(o['layout']) for o in options if o['shift'] == 0} == set(g.PAIRS.values())
        assert len({o['metrics']['area'] for o in options}) == 1
        assert len({o['metrics']['perimeter'] for o in options}) == 1
        for opt in options:
            expected = g.measure(row, tuple(opt['layout']))
            assert opt['fields'] == expected['fields']
            assert opt['metrics'] == expected['metrics']
