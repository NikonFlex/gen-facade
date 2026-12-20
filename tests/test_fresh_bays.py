"""D12. Сверка ускоренной оценки с двудольным сопоставлением F3."""
import numpy as np

from tools.hybrid.fresh.bays import OPTIONS, choose, corpus, layouts, targets
from tools.hybrid.fresh.measure import evaluate, f1


def test_identical_inputs():
    a, b = [corpus(k, 128, 13) for k in ('varied', 'dense')]
    assert [x for x, _ in a] == [x for x, _ in b]
    assert [bool(y) for _, y in a] == [bool(y) for _, y in b]
    assert a != b


def test_matching():
    for kind in ('varied', 'dense'):
        pairs = corpus(kind, 25, 16)
        scores = targets(pairs)
        for (length, truth), values in zip(pairs, scores, strict=True):
            for boxes, value in zip(layouts(0., length), values, strict=True):
                expected = sum(f1(*evaluate(boxes, truth, key), len(truth))
                               for key in ('x50', 'x75'))/2
                assert abs(value-expected) < 1e-6


def test_roof_fallback():
    row = dict(length=10., edge=.1, peak=3., doors=[])
    pref = np.zeros(len(OPTIONS))
    pref[OPTIONS.index((3, 1.2))] = 2
    pref[OPTIONS.index((1, .9))] = 1
    post = choose(row, [pref], False)
    pre = choose(row, [pref], True)
    assert len(post['raw']) == 3 and len(post['boxes']) == 1
    assert len(pre['raw']) == 1 and pre['boxes'][0]['width'] == .9
    row['edge'] = row['peak'] = .1
    assert not choose(row, [pref], True)['boxes']


def test_blind_and_matching():
    import pytest

    from tools.hybrid.fresh.bay_scores import compare, proposals

    row = dict(length=6., edge=3., peak=3., windows=[], doors=[])
    choices = list(proposals([row], []))
    truth = choices[0][1][0]['boxes']
    assert len(truth) == 2
    with pytest.raises(ValueError):
        list(proposals([dict(row, windows=truth)], []))
    result = next(compare('x', choices, [truth], False))
    assert result['x75'] == result['mask75'] == 1
    assert result['fp75'] == result['fn75'] == 0
