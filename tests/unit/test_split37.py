"""Разнообразие контуров и размеров, контроль повторов gf#859."""

from itertools import product

import pytest

from genfacade.schema import Split
from tools.hybrid.fresh.arch37 import split


def _rows():
    return [
        dict(id=str(i), plan=i, coarse=i, shape=i, outline=p, floors=f)
        for i, (p, f, _) in enumerate(product(("bar", "wing", "court", "t", "bay", "annex"),
                                               (1, 2), range(4)))
    ]


def test_balance_beats_size_and_ignores_order():
    rows = _rows()
    stats = split.assign(rows)
    assert stats["component"]["val"] == 12
    assert stats["component"]["train"] == 36
    for i in range(0, 48, 4):
        assert sum(r["split"] is Split.VAL for r in rows[i:i + 4]) == 1
    reverse = _rows()[::-1]
    assert split.assign(reverse) == stats
    assert reverse[::-1] == rows


def test_transitive_family_may_span_strata_and_keys():
    rows = _rows()
    rows[4]["plan"] = rows[0]["plan"]
    rows[8]["coarse"] = rows[4]["coarse"]
    rows[12]["shape"] = rows[8]["shape"]
    stats = split.assign(rows)
    assert stats["component"]["max_group"] == 4
    assert len({rows[i]["split"] for i in (0, 4, 8, 12)}) == 1
    assert stats["coarse"]["val_seen"] == 0
    with pytest.raises(ValueError):
        split.assign([rows[i] for i in (0, 4, 8, 12)])


def test_coarse_leak_and_singleton():
    rows = _rows()[:5]
    stats = split.assign(rows)
    assert stats["component"]["val"] == 1
    left = next(r for r in rows if r["split"] is Split.TRAIN)
    right = next(r for r in rows if r["split"] is Split.VAL)
    right["coarse"] = left["coarse"]
    with pytest.raises(ValueError):
        split.verify(rows)


def test_near_respects_scale_reflection_vertex_count_and_boundary():
    a = [(0, 0), (10, 0), (10, 4), (0, 4)]
    b = [(2, 20), (10, 20), (10, 0), (2, 0)]
    assert split._distance(a, b[1:] + b[:1]) == 0
    assert split._distance(a, b[:-1]) is None
    b[0] = (1, 20)
    b[3] = (1, 0)
    assert split._distance(a, b) == pytest.approx(0.05)
    assert split._near({"a": a}, {"b": b}, split._distance)["near"] == 1


def test_edit_counts_substitution_insertion_and_deletion():
    assert split._edit((1, 2, 3), (0, 1, 2, 4)) == 0.5
    assert split._edit((1, 2, 3), (2, 3)) == pytest.approx(1/3)
    assert split._edit((1, 2), (1, 2)) == 0
