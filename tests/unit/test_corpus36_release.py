"""Приёмка двух частей корпуса gf#858."""

import pytest

from tools.hybrid.fresh.corpus36 import split


def records():
    return [
        dict(
            id=f"h{i}",
            shape=str(i // 2),
            plan=str(i),
            coarse=str(i // 4),
            outline="wing" if i < 6 else "bar",
            floors=1 + i % 2,
        )
        for i in range(12)
    ]


def test_families_independent_of_order():
    rows = records()
    split.assign(rows)
    for part in ("train", "val"):
        assert len({(r["outline"], r["floors"]) for r in rows if r["split"] == part}) == 4
    other = records()[::-1]
    split.assign(other)
    assert rows == other[::-1]
    rows[0]["split"] = "val" if rows[1]["split"] == "train" else "train"
    with pytest.raises(ValueError):
        split.verify(rows)


def test_refuse_single_family():
    with pytest.raises(ValueError):
        split.assign(records()[:2])
