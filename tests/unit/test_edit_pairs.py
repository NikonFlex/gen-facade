"""Датасет составных правок шага 1."""

import pytest

from genfacade.train import edit_training


def test_verified_pairs():
    rows = edit_training.pairs()
    assert len({r.prompt for r in rows}) >= 1000
    assert any(len(r.response.patch.materials) == 2 for r in rows)
    assert any(len(r.response.patch.materials) == 1 for r in rows)
    with pytest.raises(ValueError):
        edit_training.verify(rows[0], {})
