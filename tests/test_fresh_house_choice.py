import numpy
import pytest

from tools.hybrid.fresh.house_choice import catalog, order, plans, trio


def test_catalog():
    row = dict(length=10., edge=.1, peak=1.5, windows=[], doors=[], side='S')
    assert set(catalog([row]).flat) == {0}
    with pytest.raises(ValueError):
        catalog([dict(row, windows=[{}])])
    groups = catalog([dict(row, edge=3., peak=3., doors=[dict(offset=5., width=1.)])])
    assert groups.shape == (12, 2)
    assert (groups[:, 0] == groups[:, 1]).all()


def test_pairing():
    rows, versions = next(plans(1))
    assert len(rows) == 4 and len(versions) == 3
    for i, row in enumerate(rows):
        assert row['length'] == rows[i-2]['length']
        assert len({bool(g[i]) for g in versions.values()}) == 1
        assert versions['mixed'][i] == versions[['varied','dense'][i%2]][i]


def test_unique():
    ids = numpy.array([[0], [1], [1], [2]])
    scores = numpy.array([3., 2., 2., 2.])
    assert order(ids, scores, False) == [0, 1, 3]
    assert order(ids, scores, True) == [0, 3, 2]
    assert trio([0, 1, 3], [1, 3, 0], [1, 3, 0]) == [0, 1, 3]


def test_scores_and_holdout():
    from tools.hybrid.fresh.house_scores import scores, transfer_order

    triples = numpy.array([[[[3, 1, 1], [1, 1, 1]], [[0, 0, 2], [0, 0, 2]]]]*2)
    assert numpy.allclose(scores(triples), [[1/3, .5]]*2)
    mask = numpy.array([False, True])
    pred = numpy.array([[0., .9], [9., .3]])
    assert transfer_order(pred, mask, triples[:, :1]) == (0, 1)
    triples[:, 1] = 50
    pred[:, 0] = 0
    assert transfer_order(pred, mask, triples[:, :1]) == (0, 1)


def test_statistics():
    from tools.hybrid.fresh.house_scores import panel, summarize

    cases = [panel(numpy.array(v), [0, 1]) for v in ([0., 0.], [1., 1.], [0., 1.])]
    r = next(summarize({('x',): cases}, ('key',)))
    assert r['positive_hit'] == .5 and r['covered'] == 1
    assert r['exact'] == pytest.approx(2/3)


def test_geometry_and_empty():
    from tools.hybrid.fresh.house_scores import counts, scores

    rows, _ = next(plans(1))
    ids = catalog(rows)
    counts_by_side = counts(rows, ids, [[] for _ in rows], ('x50', 'x75'))
    assert numpy.all(scores(counts_by_side) == 0.)
    assert numpy.all(scores(numpy.zeros_like(counts_by_side)) == 1.)


def test_against_f3():
    from tools.hybrid.fresh.generate import free
    from tools.hybrid.fresh.house_choice import SCHEMES
    from tools.hybrid.fresh.house_scores import counts, scores
    from tools.hybrid.fresh.measure import evaluate, f1

    for rows, versions in plans(3):
        truth = versions['mixed']
        result = scores(counts(rows, catalog(rows), truth, ('x75',)))[0]
        for step, w in [(3., 1.2), (4.2, 1.8)]:
            parts = [evaluate(free(row)[f'split_{step}_{w}']['boxes'], group, 'x75')
                     for row, group in zip(rows, truth, strict=True)]
            n, tp = map(sum, zip(*parts, strict=True))
            assert result[SCHEMES.index((step, w))] == f1(n, tp, sum(map(len, truth)))


def test_control_recipes():
    from tools.hybrid.fresh.house_controls import fixed, relations

    assert list(relations('AABB', 0)) == [('different', 'same', 1),
                                           ('same', 'different', 2),
                                           ('different', 'different', 3)]
    assert list(relations('ABAB', 3))[1] == ('same', 'same', 1)
    assert len(fixed(numpy.zeros((12, 4), dtype=int))) == 1
    assert len(fixed(numpy.arange(12)[:, None])) == 3


def test_mechanism_and_hint_filter():
    from tools.hybrid.fresh.house_controls import effects

    data = numpy.ones((2, 4, 12, 3), dtype=int)
    alt = data.copy()
    alt[..., 1] = 0
    data[:, 3] = alt[:, 3] = 0
    pred = numpy.zeros((12, 4))
    records = list(effects(numpy.arange(4), pred, data, alt))
    assert len(records) == 4+2*3*2
    for (pattern, _, mode), values, a, b, rev in records:
        if pattern != 'rest':
            assert numpy.all(values == (mode == 'same'))
        assert a == b == 0 and rev == 11
