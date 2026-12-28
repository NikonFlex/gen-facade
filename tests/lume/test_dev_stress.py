"""Журнал DEV не должен скрывать пропуски, дубли или аварии."""

import pytest


def test_stress_journal():
    from docs.gf936.stress import panel, summarize

    pairs = panel(False) + panel(True)
    rows = [
        dict(seed=s, profile=p, outline=str(i), rules=1.0, phase=True, glb=True, failure=False)
        for i, (s, p) in enumerate(pairs)
    ]
    assert len({s for s, _ in pairs}) == 340
    assert summarize(rows).passed
    with pytest.raises(ValueError):
        summarize(rows[:-1])
    with pytest.raises(ValueError):
        summarize([rows[0], *rows[:-1]])
    rows[0].update(glb=False)
    with pytest.raises(ValueError):
        summarize(rows)
    rows[0].update(failure=True, outline="1")
    rows[3].update(failure=True, error="No sheet")
    del rows[3]["outline"]
    result = summarize(rows)
    assert (result.n, result.failures, result.passed) == (339, 2, False)


def test_relative_window_overlap():
    from docs.gf936.pattern import best, normalize

    base = normalize([(1, 1, 2, 1)], 4, 3)
    scaled = normalize([(3, 2, 6, 2)], 12, 6)
    shifted = normalize([(2, 1, 2, 1)], 4, 3)
    assert best(base, [shifted, scaled]) == pytest.approx(1)
    assert best(base, [shifted]) == pytest.approx(1 / 3)
    assert best(base, [base]) == pytest.approx(1)
    assert best(base, []) is None


def test_dev_clearance():
    from docs.gf936.guard import candidates

    options = ((0.6, 0.9), (1.5, 1.58), (1.93, 1.8))
    positions, sizes = candidates([0.4, 2.5, 4.7], 5, (5.105, 2), options)
    assert positions == (2.5,)
    assert sizes == ((0.6, 0.9),)
    assert candidates([2.5], 5, (2.78, 1), options)[1] == options[:2]
