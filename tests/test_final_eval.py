"""Регрессии финальной оценки gf#730."""

import numpy
import pytest

from genfacade import config
from genfacade.metrics import realism, visual


def test_kid_draws_proper_subsets():
    cfg = config.load().metrics.visual
    assert visual.subset_size(348, cfg) == 100
    assert visual.subset_size(15, cfg) < 15
    assert visual.subset_size(2, cfg) == 2


def test_exclude_entire_house():
    # Каждый дом содержит близнецов, вне дома ближайшая стена другого класса.
    x = numpy.array([[0], [0], [4], [4]], float)
    y = 4 - x
    groups = numpy.repeat([0, 1], 2)
    assert realism.group_hits(x, y, groups, groups).mean() == 0
    assert realism.group_hits(x, x, groups, groups).mean() == 0.5
    with pytest.raises(ValueError):
        realism.group_hits(x, y, groups * 0, groups * 0)


def test_paired_resampling():
    from tools.final_eval.dist import fid, resamples

    weights = resamples(3, 100, 0)
    assert (weights.sum(axis=1) == 3).all()
    assert (weights > 1).any()
    x = numpy.arange(6.0).reshape(3, 2)
    assert fid(
        x @ (x + 1).T, (x * x).sum(1), ((x + 1) ** 2).sum(1), numpy.array([1, 0, 2])
    ) == pytest.approx(2)


def test_reject_modified_archive(tmp_path):
    from tools.final_eval.freeze import verify

    (tmp_path / "SHA256SUMS").write_text("")
    with pytest.raises(ValueError, match="SHA256SUMS"):
        verify(tmp_path)
