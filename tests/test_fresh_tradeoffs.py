"""D10. Один и три варианта при неизвестных приоритетах."""
from itertools import combinations

import numpy as np

from tools.hybrid.fresh.tradeoffs import frontier, priorities, select


def test_frontier():
    assert frontier([(1, 2), (1, 2), (2, 1), (2, 2)]) == [(1, 2), (2, 1)]


def test_priority_grid():
    assert len(priorities(5, 4)) == 70
    assert len(priorities(4, 7)) == 120


def test_selection():
    losses = np.array([[0, 4, 7], [5, 0, 5], [7, 4, 0], [3, 3, 3]])
    for n in (1, 2, 3):
        chosen = select(losses, n)
        brute = min(losses[list(p)].min(0).max() for p in combinations(range(4), n))
        assert losses[list(chosen)].min(0).max() == brute


def test_grid_matches_full_search():
    from itertools import product

    from tools.hybrid.fresh.factorial import build
    from tools.hybrid.fresh.spacing import strips
    from tools.hybrid.fresh.tradeoffs import additions, half, pooled, vector

    h = build(2, 7)
    sides = strips(h)
    expected = {}
    for (a, g, m), (b, r, n) in product(*(half(s, 100) for s in sides)):
        expected[a, b] = max(m, n), -min(g, r)
    expected.update(additions(sides))
    points = {}
    for axes, scores in sorted(expected.items(), reverse=True):
        points[vector(h, axes, scores)] = axes
    actual, _, count = pooled(h, sides, 100)
    assert count == len(expected)
    assert frontier(points) == frontier(actual)
    assert all(points[k] == actual[k] for k in frontier(actual))


def test_default_kept():
    from tools.hybrid.fresh.tradeoffs import evaluate

    result = evaluate([[2, 5], [4, 2], [6, 1], [1, 8]])
    assert result['default3']['ids'][0] == result['equal1']['ids'][0]
    assert len(set(result['default3']['ids'])) == 3
