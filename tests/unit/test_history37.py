"""Контуры и диагностические агрегаты gf#859."""

import pytest

from genfacade.schema import ContourKind, Split
from tools.hybrid.fresh.arch37 import history


def _row(width, depth, split):
    outline = [(0, 0), (width, 0), (width, depth), (0, depth)]
    return dict(
        history.geometry(outline),
        split=split,
        kind=ContourKind.RECT,
        floors=1,
        roof="gable",
        texts=0,
    )


def test_seen_houses_and_shared_families_have_different_denominators():
    rows = [_row(10, 5, Split.TRAIN), _row(5, 10, Split.VAL), _row(20, 10, Split.VAL)]
    report = history.summarize(rows)
    assert report["dimensions"] == 3
    assert report["keys"]["plan"]["val_seen"] == 1
    assert report["keys"]["shape"]["val_seen"] == 2
    assert report["keys"]["shape"]["shared"] == 1
    assert report["keys"]["oriented"]["shared"] == 0
    assert report["with_text"] == 0


def test_gallery_is_unsplit_and_diagonal_is_not_a_rectangle():
    row = _row(10, 5, None)
    row.update(history.geometry([(0, 0), (10, 0), (10, 4), (9, 5), (0, 5)]), kind="cut", texts=None)
    report = history.summarize([row])
    assert report["forms"] == {"diagonal": 1}
    assert report["keys"]["plan"]["shared"] is None
    assert report["with_text"] is None


def test_refuse_non_synthetic_before_collecting_metrics():
    with pytest.raises(ValueError, match="synthetic"):
        history.measure_sample({"source": "manual"})


def test_square_bounding_box_is_not_always_a_square_house():
    row = _row(10, 10, Split.TRAIN)
    other = dict(
        row,
        **history.geometry([(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]),
        kind=ContourKind.L,
        split=Split.VAL,
    )
    assert history.summarize([row, other])["squares"] == {"train": 1}
