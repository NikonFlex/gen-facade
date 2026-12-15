"""Проверка изоляции Qwen от текстовых эвристик."""

import pytest

from genfacade import native_edit
from genfacade.models.step1_schema import Step1Response


def test_exam_is_frozen():
    from genfacade.train import native_corpus

    rows = native_corpus.exam()
    assert len(rows) == 500
    assert native_corpus.digest(rows) == native_corpus.EXAM_SHA
    with pytest.raises(ValueError):
        native_corpus.disjoint(rows, rows)


def test_native_frame_and_plan_lock(house, cfg):
    data = dict(side="N", floor=1, number=1, target="window")
    wider = Step1Response.model_validate({"action": dict(data, op="wider")})
    with pytest.raises(ValueError, match="план"):
        native_edit.execute(house, wider, cfg, None)
    paint = Step1Response.model_validate({"action": dict(data, op="paint", color="#174a86")})
    result = native_edit.execute(house, paint, cfg, None)
    assert result.changed and result.sheet != house
    assert not native_edit.execute(result.sheet, paint, cfg, None).changed


def test_training_counts_and_failures():
    from genfacade.train import native_data

    assert sum(native_data.QUOTAS.values()) == 10_000
    with pytest.raises(ValueError):
        native_data.prepare(501)
