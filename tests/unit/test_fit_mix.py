"""Быстрый регрессионный тест fit.mixed без обучения и диска."""

from __future__ import annotations

import numpy
import pytest

from genfacade.config import Config
from genfacade.schema import Mode, Source, Split


def test_mixed_preserves_column_alignment_and_val(
    monkeypatch: pytest.MonkeyPatch, cfg: Config
) -> None:
    """fit.mixed сохраняет соответствие колонок и не трогает val/test при фиксированном seed."""
    pytest.importorskip("torch")
    from genfacade.train import fit

    own = fit.Sequences([numpy.full(3, 10)], [1], ["own"], [Mode.BLIND])
    val = fit.Sequences([numpy.full(4, 20)], [2], ["val"], [Mode.WITH_OPENINGS])
    tst = fit.Sequences([numpy.full(3, 30)], [1], ["tst"], [Mode.BLIND])
    add = fit.Sequences(
        [numpy.full(5 + i, 100 + i) for i in range(4)],
        [2, 3, 4, 5],
        ["a0", "a1", "a2", "a3"],
        [Mode.BLIND, Mode.WITH_OPENINGS, Mode.BLIND, Mode.WITH_OPENINGS],
    )
    empty = fit.Sequences([], [], [], [])
    primary = fit.Corpus({Split.TRAIN: own, Split.VAL: val, Split.TEST: tst}, ["<answer>"], 4)
    extra = fit.Corpus({Split.TRAIN: add, Split.VAL: empty, Split.TEST: empty}, ["<answer>"], 8)
    monkeypatch.setattr(
        fit, "load", lambda src, _cfg: primary if src is Source.SYNTHETIC else extra
    )
    fit_cfg = cfg.train.fit.model_copy(update={"seed": 42, "mix": {Source.MKD: 2}})
    train = cfg.train.model_copy(update={"fit": fit_cfg})

    res = fit.mixed(Source.SYNTHETIC, cfg.model_copy(update={"train": train}))
    tr = res.parts[Split.TRAIN]
    assert [int(a[0]) for a in tr.ids] == [10, 100, 103]
    assert [len(a) for a in tr.ids] == [3, 5, 8]
    assert tr.answer_at == [1, 2, 5]
    assert tr.sample == ["own", "a0", "a3"]
    assert tr.mode == [Mode.BLIND, Mode.BLIND, Mode.WITH_OPENINGS]
    assert res.parts[Split.VAL] == val
    assert res.parts[Split.TEST] == tst
    assert res.longest == 8
