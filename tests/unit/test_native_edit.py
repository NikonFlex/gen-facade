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


def test_score_detects_extra_change(cfg):
    from genfacade.train import native_corpus, native_score

    row = native_corpus.exam()[100]
    assert native_score.grade(row, row.response, cfg).exact
    bad = row.response.model_copy(update={"patch": row.response.patch.model_copy(
        update={"door_color": "#012345"})})
    result = native_score.grade(row, bad, cfg)
    assert result.target and not result.clean and not result.exact
    assert not native_score.grade(row, None, cfg).exact


def test_promotion_requires_full_evaluation():
    from genfacade.train.native_score import accepted

    totals = dict(first=100, single=100, double=100, address=50, complex=50, dialog=50,
                  relative=25, safety=25)
    scores = {key: dict(total=n, exact=n, clean=n, target=n) for key, n in totals.items()}
    assert accepted(scores, scores)
    assert not accepted(scores, {})
    assert not accepted(scores, dict(scores, first=dict(scores["first"], exact=99)))
    assert not accepted(scores, dict(scores, safety=dict(scores["safety"], exact=24)))
    assert not accepted(scores, dict(scores, address=dict(scores["address"], total=1)))
