"""Контроль геометрии, разделения входа и оценки gf#783."""
import pytest

from tools.hybrid.core import Box, Row, count, vertical


def sample(widths):
    return Row(0, 1, 0, 10, 0, 3, tuple((1 + i * 4, w) for i, w in enumerate(widths)), (), ())


def test_vertical():
    row = sample([0.6, 1.8])
    variants = vertical(row, (0.2, 0.9))
    for boxes in variants.values():
        assert [(b.x, b.w) for b in boxes] == list(row.gaps)
    for name, pos in [('top', 1), ('center', 0.5), ('bottom', 0)]:
        a, b = variants[name]
        assert a.h != b.h
        assert a.y + pos * a.h == pytest.approx(b.y + pos * b.h)
    assert variants['genplan'][0].y == pytest.approx(0.6)
    assert variants['genplan'][0].h == pytest.approx(2.1)
    for name in ['mean_top', 'mean_bottom']:
        assert sum(b.y + b.h / 2 for b in variants[name]) == pytest.approx(3.3)


def test_same_height():
    variants = vertical(sample([2.1, 2.1]), (0.2, 0.9))
    for k in ('top', 'bottom', 'center'):
        assert variants[k][0].y == pytest.approx(variants['genplan'][0].y)


def test_match():
    a = Box(0, 0, 3, 1)
    b = Box(1, 0, 3, 1)
    assert count([a, a], [b]) == (1, 1, 0)
    assert count([], [a]) == (0, 0, 1)
    assert count([a, b], [a, Box(-1, 0, 3, 1)]) == (2, 0, 0)


def test_denominators():
    from tools.hybrid.e1 import assess

    row = sample([0.6, 1.8])
    boxes = vertical(row, (0.2, 0.9))['top']
    assert assess(row, boxes, boxes)['counts'] == (2, 0, 0)
    changed = [boxes[0]._replace(y=-1), boxes[1]]
    rejected = assess(row, changed, boxes)
    assert rejected['counts'] == (0, 0, 2)
    assert rejected['raw'] == (1, 1, 1)
    assert not rejected['errors']
    assert not assess(row, boxes, [boxes[0], boxes[0]])['errors']


def test_axes():
    from tools.hybrid.e2 import axes

    assert axes(9, 1, 'grid') == [1.5, 4.5, 7.5]
    assert len(axes(9, 1, 'dense')) == 4
    assert len(axes(9, 1, 'sparse')) == 2
    assert axes(9, 1, 'stagger') != axes(9, 2, 'stagger')
    assert axes(9, 1, 'pairs')[0] > 1.5


def test_oracle():
    from tools.hybrid.e2 import best

    scores = {'grid': dict(tp=3, fp=12, fn=0, passed=True),
              'later': dict(tp=2, fp=0, fn=1, passed=False)}
    assert best(scores, False) == 'later'
    assert best(scores, True) == 'grid'
    assert best({'a': scores['later']}, True) is None


def test_controlled_centers():
    variants = vertical(sample([0.6, 1.8]), (0.2, 0.9))
    for k in ('mean_free', 'constant', 'center', 'mean_top', 'mean_bottom'):
        assert sum(b.y + b.h / 2 for b in variants[k]) == pytest.approx(3.3)
    assert len({b.h for b in variants['constant']}) == 1


def test_paired():
    from tools.hybrid.paired import compare

    a = [[1, 0, 0], [0, 0, 9]]
    b = [[0, 0, 1], [1, 0, 8]]
    result = compare(a, b, True)
    assert result['delta'] == 0
    assert result['wins_ties_losses'] == [1, 0, 1]
    assert result['interval'][0] < 0 < result['interval'][1]


def test_synthetic():
    from random import Random

    from tools.hybrid.synthetic import cases

    rows = list(cases(Random(51), 64, False))  # noqa: S311 — контроль генератора
    assert rows == list(cases(Random(51), 64, False))  # noqa: S311 — контроль генератора
    for row, truth in rows:
        assert not row.gaps
        for b in truth:
            assert b.x >= 0 and b.x + b.w <= row.right
            assert b.y >= 0 and b.y + b.h <= row.height
            assert all(b.x >= d.x + d.w or b.x + b.w <= d.x for d in row.blocked)


def test_features():
    from tools.hybrid.synthetic import features

    row = sample([])._replace(blocked=(Box(1, 0, 1, 3),))
    boxes = [Box(3, 1, 1, 1), Box(7, 1, 1, 1)]
    mirrored = row._replace(blocked=(Box(8, 0, 1, 3),))
    other = [b._replace(x=10 - b.x - b.w) for b in boxes]
    assert features(row, boxes) == pytest.approx(features(mirrored, other))
    assert features(row, boxes) != features(row, [])


def test_rank():
    import numpy

    from tools.hybrid.learn import select

    # Второй ответ даёт дополнительное совпадение ценой семи лишних окон.
    estimates = numpy.array([[[1., 2.], [2., 2.]], [[0., 0.], [0., 0.]]])
    sizes = numpy.array([[1, 9], [0, 0]])
    assert select(estimates, sizes).tolist() == [0, 0]


def test_house_selection():
    import numpy

    from tools.hybrid.transfer import house_choice

    scores = numpy.array([[[1., 1.], [1., 1.]], [[0., 2.], [2., 2.]]])
    assert house_choice(scores, numpy.array([[1, 3], [0, 2]])) == 1
    assert house_choice(scores * 0, numpy.zeros((2, 2))) == 0


def test_glazing():
    from tools.hybrid.core import error
    from tools.hybrid.glazing import glazed

    controls = list(glazed(100))
    assert all(not error(row, truth) for row, truth in controls)
    assert any(row.blocked for row, _ in controls)
    assert any(len(truth) > 2 for _, truth in controls)


def test_joint():
    from itertools import product

    import numpy

    from tools.hybrid.joint import pick

    tp = numpy.array([[0.3, 0.4, 0.6], [0.2, 0.7, 0.6], [0.2, 0.3, 0.5]])
    n = numpy.array([[1, 2, 4], [1, 3, 4], [1, 2, 3]])
    diff = numpy.broadcast_to(1 - numpy.eye(3), (3, 3, 3))
    for penalty in [0., 0.05, 0.2]:
        score, ids = pick(tp, n, 5., penalty * diff)
        expected = max(2 * (sum(tp[i, j] for i, j in enumerate(combo))
                            - penalty * sum(j != anchor for j in combo))
                       / (5 + sum(n[i, j] for i, j in enumerate(combo)))
                       for combo in product(range(3), repeat=3) for anchor in range(3))
        assert score == pytest.approx(expected)
        assert len(ids) == 3


def test_forbidden_is_not_door():
    from tools.hybrid.synthetic import features

    original = sample([])
    with_zone = original._replace(zones=(Box(0, 0, 1, 3),))
    assert features(with_zone, []) == features(original, [])
    from tools.hybrid.core import error

    assert error(with_zone, [Box(0, 0, 1, 1)]) == 'blocked'


def test_gallery():
    from tools.hybrid.gallery import card

    assert card(dict(tp=0, fp=0, fn=2, passed=True))['f1'] == 0
    assert card(dict(tp=2, fp=1, fn=0, passed=False)) == dict(f1=0.8, n=3, passed=False)


def test_saturation_sign(monkeypatch):
    from types import SimpleNamespace

    import numpy

    from tools.hybrid import joint

    x = numpy.zeros((1, 2, 14))
    x[0, :, 5] = [3.6, 8.]
    monkeypatch.setattr(joint, "matrix", lambda *_: x)
    monkeypatch.setattr(joint, "predict", lambda *_: numpy.ones((1, 2, 2)))
    monkeypatch.setattr(joint, "rows", lambda *_: [sample([])])
    monkeypatch.setattr(joint, "same_penalty", lambda *_: numpy.zeros((1, 2, 2)))
    sheet = SimpleNamespace(facades=[SimpleNamespace(side=SimpleNamespace(index=0))])
    picks, _ = joint.assignments(sheet, {})
    assert picks['sat_0.0'].tolist() == [0]


def test_trim_choice():
    from tools.hybrid.trim import pick_wall

    assert pick_wall([(4, 2), (3, 3), (4, 3), (5, 5)], 0) == 2
    assert pick_wall([(4, 2), (4, 2)], 1) == 1
    assert pick_wall([(0, 0), (1, 1)], 0) == 0


def test_external():
    from tools.hybrid.external import status

    item = dict(external='True', level='41', z1='3710', z2='4490')
    assert status(item, 41, 3000) == 'conflict'
    assert status(dict(item, external='-'), 41, 3000) == 'unknown'
    assert status(dict(item, z1=710, z2=2590), 41, 3000) == 'used'


def test_permuted():
    from itertools import permutations

    from tools.hybrid.semantic import expected_error

    values = [abs(2 - 3 * (a - b)) for a, b, _, _ in permutations([0, 0, 0, 1])]
    assert expected_error(2, 3, 4, 1) == pytest.approx(sum(values) / len(values))
    assert expected_error(-4, 1, 3, 0) == 4


def test_matched_weights():
    from tools.hybrid.semantic import matched, read

    ref = next(r for r in read('matched-results.tsv') if r['scenario'] == 'main')
    for method in ('wet', 'wet_median'):
        assert matched(method)['original'] == pytest.approx(float(ref[method]), abs=0.001)
