"""Независимый перебор последовательностей с любым порядком областей."""
from itertools import product
from random import Random

import pytest

from tools.hybrid.fresh import edits


def fixture(aims, limits):
    rows = [(0, 'S'), (0, 'S'), (0, 'N'), (1, 'W')]
    return [edits.Item(str(i), floor, side, cap, target) for i, ((floor, side), cap, target)
            in enumerate(zip(rows, limits, aims, strict=True))]


def actions(items, depth, fit):
    groups = [[{0}, {1}, {2}, {3}], [{0, 1}], [{0, 1, 2}], [{0, 1, 2, 3}]]
    for layer in groups[:depth]:
        for group in layer:
            cap = 900 if fit else min(items[i].cap for i in group)
            for low in range(0, cap, 300):
                for top in range(low+300, cap+1, 300):
                    yield group, (low, top)


def brute(items, tol, depth, fit):
    def hits(state):
        return sum(max(abs(b-low), abs(t-top)) <= tol
                   for (b, t), (low, top) in zip(state, targets, strict=True))
    def actual(i, pair):
        low, top = pair
        if top <= items[i].cap:
            return pair
        top = items[i].cap
        return (low if low+300 <= top else top-300), top

    targets = [x.target for x in items]
    found = {((0, 600),)*4}
    scores = [hits(next(iter(found)))]
    for _ in range(4):
        found |= {tuple(actual(i, value) if i in group else p
                        for i, p in enumerate(state))
                  for group, value in actions(items, depth, fit) for state in found}
        scores.append(max(map(hits, found)))
    return scores


@pytest.mark.parametrize('fit', (False, True))
def test_brute_all_orders(fit):
    rng = Random(783)  # noqa: S311 — воспроизводимые примеры, не секреты
    for tol, depth, _ in product((0, 150), range(1, 5), range(4)):
        aims = [rng.choice([(150, 750), (0, 600), (0, 900), (300, 900), (600, 900)])
                for _ in range(4)]
        items = fixture(aims, [rng.choice((600, 900)) for _ in aims])
        curve = edits.solve(items, (0, 600), edits.Grid(tol, 300, fit), depth)
        assert [edits.best(curve, k)[0] for k in range(5)] == brute(items, tol, depth, fit)


def test_overwrite_and_impossible_intermediate():
    targets = [(100, 800)]*3 + [(0, 600)]
    for limit in (600, 900):
        items = fixture(targets, [900]*3+[limit])
        curve = edits.solve(items, (0, 600), edits.Grid(0, 1), 4)
        assert edits.best(curve, 1)[0] == 4
    targets[2], targets[3] = targets[3], targets[2]
    items = fixture(targets, [900]*4)
    for limit, hits in [(600, 3), (900, 3)]:
        items[2] = items[2]._replace(cap=limit)
        assert edits.best(edits.solve(items, (0, 600), edits.Grid(0, 1), 4), 1)[0] == hits


def test_three_rows_one_low_cap():
    items = fixture([(0, 900)]*4, [900, 900, 600, 900])
    curve = edits.solve(items, (0, 600), edits.Grid(0, 1), 4)
    assert edits.best(curve, 1)[0] == 2
    assert edits.best(curve, 2)[0] == 3


def test_intersection_is_not_a_target_and_ignore_still_binds():
    items = fixture([(0, 700), (100, 800), None, (100, 800)], [900]*4)
    curve = edits.solve(items, (0, 600), edits.Grid(50, 1), 4)
    assert edits.best(curve, 1)[0] == 3
    assert edits.best(curve, 1)[1][0].pair == (50, 750)
    items[2] = items[2]._replace(cap=700)
    assert edits.best(edits.solve(items, (0, 600), edits.Grid(50, 1), 4), 1)[0] == 2


def test_invalid_initial_is_not_a_free_solution():
    items = fixture([(0, 900)]*4, [900, 900, 600, 900])
    with pytest.raises(ValueError):
        edits.solve(items, (0, 900), edits.Grid(50, 50), 4)


def test_initial_off_grid_only_by_inheritance():
    items = fixture([(0, 900)]*3 + [(5, 605)], [900]*4)
    solved = edits.solve(items, (5, 605), edits.Grid(0, 50), 4)
    assert edits.best(solved, 1)[0] == 4
    items[2], items[3] = items[2]._replace(target=(5, 605)), items[3]._replace(target=(0, 900))
    changed = [x._replace(side=str(i)) for i, x in enumerate(items)]
    solved = edits.solve(changed, (5, 605), edits.Grid(0, 50), 4)
    assert edits.best(solved, 2)[0] == 3
    assert edits.best(solved, 3)[0] == 4


def test_projected_start_and_crossing_height():
    items = fixture([(0, 900)]*3 + [(0, 600)], [900]*3+[600])
    assert edits.best(edits.solve(items, (0, 900), edits.Grid(0, 1, True), 4), 0)[0] == 4
    three = items[2]._replace(cap=600, target=(300, 600))
    items = [*items[:2], three, items[3]._replace(target=(600, 900), cap=900)]
    items = [v._replace(target=(600, 900)) if i < 2 else v for i, v in enumerate(items)]
    for fit, hits in ((False, 2), (True, 4)):
        curve = edits.solve(items, (0, 600), edits.Grid(0, 1, fit), 4)
        assert edits.best(curve, 1)[0] == hits
    with pytest.raises(ValueError):
        edits.solve([three._replace(cap=299.5)], (0, 600), edits.Grid(0, 1, True), 4)
