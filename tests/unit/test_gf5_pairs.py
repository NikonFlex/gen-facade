"""Две правки как дополнение к фиксированной первой."""

import pytest

from tools.hybrid.gf5.pairs import labels, pairs, select


def test_complements():
    options = pairs([4, 3, 1, 2], 2)
    assert options == [(1, 3), (1, 4), (3, 4)]
    values = labels({1: 0.1, 2: 0.3, 3: 0.7, 4: 0}, 2, options)
    assert values == pytest.approx([0.4, 0, 0.4])
    assert len(pairs(range(1, 20), 8)) == 153


def test_conflict_precedes_score_and_ties_are_stable():
    options = [(1, 2), (1, 3), (2, 3)]
    scores = [0.2, 0.2, 0.5]
    assert select(options, scores, {1: False, 2: False, 3: True}) == (1, 2)
    assert select(options, scores, {1: False, 2: True, 3: True}) == (1, 2)
    assert select(options, scores, {}) == (2, 3)
