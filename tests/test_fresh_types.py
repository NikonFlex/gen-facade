from itertools import permutations, product

import pytest

from tools.hybrid.fresh import type_scores as t


def test_extrema_mean_and_two_definitions_match_exhaustive_requests():
    # Two equal heights, but only two neighbouring pairs agree within 25 mm in Z.
    actual = [(0, 1000), (25, 1025), (50, 1040), (0, 500), (10, 510)]
    groups = [[0, 1, 2], [3, 4]]
    for metric in ('height', 'both'):
        def ok(i, j, metric=metric):
            a, b = actual[i]
            x, y = actual[j]
            if metric == 'height':
                return abs(b-a-y+x) <= 25
            return abs(a-x) <= 25 and abs(b-y) <= 25

        def outcomes(items):
            return [sum(ok(i, j) for group, i in zip(items, req, strict=True)
                        for j in group if j != i) for req in product(*items)]

        scores = outcomes(groups)
        got = t.counts(actual, groups, metric, 25)
        assert [got['low'], got['high']] == [min(scores), max(scores)]
        assert got['expected'] == pytest.approx(sum(scores)/len(scores))
        all_scores = [s for p in permutations(range(5)) for s in outcomes([p[:3], p[3:]])]
        assert got['random'] == pytest.approx(sum(all_scores)/len(all_scores))


def test_type_is_extra_information_not_read_by_plan_controls():
    rows = [dict(style=k, width=900, wall=1, level=i) for i, k in enumerate([1, 1, 2])]
    assert t.partition(rows, 'style') == [[0, 1], [2]]
    assert t.partition(rows, 'style_width_level') == [[0], [1], [2]]
    assert t.partition(rows, 'row') == [[0], [1], [2]]
    for row in rows:
        row['style'] = None
    assert t.partition(rows, 'style') == [[0], [1], [2]]
    assert t.partition(rows, 'width') == [[0, 1, 2]]
    rows[0]['compound'] = True
    assert t.partition(rows, 'width') == [[0], [1, 2]]


def test_random_includes_natural_singletons_and_checks_partition():
    result = t.counts([(0, 100), (0, 100), (500, 3000)], [[0, 1], [2]], 'both', 1)
    assert result['random'] == pytest.approx(1/3)
    assert t.counts([(0, 100)], [[0]], 'both', 1)['rate'] is None
    assert t.counts([], [], 'both', 1)['rate'] is None
    with pytest.raises(ValueError):
        t.counts([(1, 3), (2, 4)], [[0], [0]], 'both', 1)


def test_forced_cases_never_participate_in_random_pairs():
    inputs = [dict(style=k, compound=k is None) for k in (0, 0, None)]
    first = next(t.compare(inputs, [(0, 100), (0, 100), (500, 3000)], 'style'))
    assert first['random'] == 1
    assert (first['queries'], first['transferred'], first['forced']) == (2, 1, 1)


def test_pair_visibility_excludes_touch_and_plane_at_edge():
    from tools.hybrid.fresh import type_pairs as p

    assert p.visibility((20, 1200), (1200, 1700)) == 'never'
    assert p.visibility((20, 1200), (800, 1700)) == 'other'
    assert p.visibility((20, 1201), (800, 1700)) == 'plane'


def test_conditional_permutation_preserves_width_level_and_compound():
    from tools.hybrid.fresh import type_pairs as p

    rows = [dict(style=k, level=int(i >= 3), width=900 if i < 4 else 500, compound=i == 5)
            for i, k in enumerate([0, 0, 1, 0, 3, None])]
    actual = [(0, 1000), (0, 1000), (0, 500), (10, 800), (0, 500), (0, 500)]
    result = p.conditioned(rows, actual, 'style_level')
    assert result['transferred'] == 1
    assert result['random'] == pytest.approx(1/3)
    assert result['expected'] == 1
    assert result['queries'] == 5
    with pytest.raises(ValueError):
        p.conditioned([{**r, 'width': i} for i, r in enumerate(rows)], actual, 'style')


def test_room_bottom_uses_all_downward_triangles():
    import numpy as np

    from tools.hybrid.fresh import type_datum as d

    vertices = np.array([[0, 0, 1], [1, 0, 1], [1, 1, 1], [0, 1, 1]], dtype=float)
    faces = np.array([[0, 2, 1], [0, 3, 2]])
    assert d.bottom(vertices, faces) == 1
    assert d.bottom(vertices, faces[:, ::-1]) is None
    vertices[3, 2] += 0.1
    assert d.bottom(vertices, faces) is None


def test_change_reference_preserves_height_and_signed_differences():
    from tools.hybrid.fresh import type_datum as d

    one = dict(box=[1, 2, 3, 4], level_z=1, wall_z=0, room_z=.5, room=1)
    two = dict(one, room=2, box=[1, 2.5, 3, 4.5], room_z=1)
    delta = d.offsets(one, two, {1: .5, 2: 1})
    assert delta['level_z'] == [500, 500]
    assert delta['room_z'] == delta['mesh'] == [0, 0]
    assert d.offsets(one, two, {1: .5}) is None


def test_swapping_identical_width_inputs_or_changed_label_is_detected():
    from tools.hybrid.fresh import od_types as o

    labels = dict(rows=[dict(level=1), dict(level=1)])
    inputs = [dict(style=1), dict(style=2)]
    result = dict(inputs=inputs, plane=[0, 1], binding=o.binding(labels, inputs))
    o.verify(labels, result)
    with pytest.raises(ValueError):
        o.verify(labels, dict(result, inputs=list(reversed(inputs))))
    with pytest.raises(ValueError):
        o.verify(dict(rows=[dict(level=2), dict(level=1)]), result)
