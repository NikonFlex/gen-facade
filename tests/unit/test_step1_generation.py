"""Проверки корпуса и фабрик gf#630."""

from collections import Counter

import pytest

from genfacade.models import ontology
from genfacade.models.step1_schema import Step1Patch, Step1Response, WallOpKind
from genfacade.schema import FacadeSheet, HouseSpec, SideFacade
from genfacade.train.step1_corpus import build_records


def test_factories():
    from factories import (
        FacadeSheetFactory,
        HouseSpecFactory,
        SideFacadeFactory,
        Step1ResponseFactory,
    )

    spec = HouseSpecFactory.build(style="classic")
    facade = SideFacadeFactory.build()
    sheet = FacadeSheetFactory.build(spec=spec, facades=[facade])
    assert sheet.spec.style == "classic"
    assert sheet.facades == [facade]
    response = Step1ResponseFactory.build(unsupported=["балкон"])
    assert response.patch.is_empty() and not response.wall_ops
    assert not Step1ResponseFactory.build().unsupported
    for model, obj in ((HouseSpec, spec), (SideFacade, facade),
                       (FacadeSheet, FacadeSheetFactory.build()), (Step1Response, response)):
        assert model.model_validate(obj.model_dump()) == obj


def test_inflection():
    from genfacade.train.step1_phrases import agree

    assert agree("мансардный", "крыша", "accs") == "мансардную крышу"
    assert agree("плоский", "крыша", "ablt") == "плоской крышей"
    assert agree("северный", "фасад", "ablt") == "северным фасадом"
    assert agree("круглый", "окно", "nomn") == "круглое окно"


@pytest.mark.slow
def test_seed_balance_and_schema_coverage(cfg):
    rows = build_records(600, seed=630, prefix="train", cfg=cfg)
    assert rows == build_records(600, seed=630, prefix="train", cfg=cfg)
    assert Counter(r.lang for r in rows) == {"ru": 450, "en": 150}
    assert Counter(r.mode for r in rows) == {
        "create": 252, "edit": 240, "unsupported": 36, "mixed": 42, "safety": 30,
    }
    answers = [Step1Response.model_validate(r.response.model_dump()) for r in rows]
    fields = {k for a in answers for k, v in a.patch.model_dump(exclude_none=True).items()
              if v != {}}
    assert fields == set(Step1Patch.model_fields)
    assert {op.kind for a in answers for op in a.wall_ops} == set(WallOpKind)
    assert {item[0] for item in ontology.UNSUPPORTED_FEATURES} <= {
        label for a in answers for label in a.unsupported
    }
