"""Исправления не меняют исходный корпус и не подменяют проверку геометрии."""

from pathlib import Path

import pytest

from genfacade import validate
from genfacade.datasets import manual
from genfacade.schema import Sample, Split


def original(number, cfg):
    path = Path(f"markup/stroim/st-{number}.toml")
    marks = manual.read(path)
    sample, _ = manual.house(marks, cfg.data.manual)
    return path, sample.model_copy(update={"split": Split.TRAIN})


@pytest.mark.parametrize("number", [53372, 52873, 102483, 55191, 55409, 102359])
def test_candidate(number, cfg):
    from tools import manual_review, pilot_review

    path, sample = original(number, cfg)
    before = sample.model_dump_json()
    row = manual_review.inspect_house(sample, path, None, cfg)
    result = row["candidate"]
    assert row["catalog"] is None
    assert row["original"]["review"]
    after = Sample.model_validate(result["sample"])
    assert after.plan == sample.plan and after.split is sample.split
    assert before == sample.model_dump_json()
    assert after.sheet != sample.sheet
    assert not validate.errors(validate.validate(after.sheet, cfg.checks))
    assert not result["checks"]["review"]
    excluded = 3 if number == 102483 else 0
    assert result["checks"]["openings"] + excluded == row["original"]["openings"]
    if number == 53372:
        openings = list(pilot_review._openings(manual.read(path), after.sheet))
        assert len(openings) == 12
        assert all(o["change"] is pilot_review.Delta.SAME for o in openings)
    if number == 52873:
        for i in [0, 2]:
            left, right = sample.sheet.facades[i], after.sheet.facades[i]
            pairs = zip(left.elements, right.elements, strict=True)
            changed = [(x, y) for x, y in pairs if x != y]
            assert len(changed) == 2
            assert all(0 < x.y_m - y.y_m <= 0.04 and x.model_copy(update={"y_m": y.y_m}) == y
                       for x, y in changed)
    if number == 102483:
        assert after.sheet.spec.plinth_m == 0.4
        assert after.sheet.spec.eaves_m == pytest.approx(3.22)
    pages = {102483: [1, 2, 4], 55191: [2, 4]}
    assert sorted(x["page"] for x in result["set_aside"]) == pages.get(number, [])
    assert all(len(x["box"]) == 4 and x["reason"] for x in result["set_aside"])


def test_refuse_new_markup_or_test(tmp_path, cfg):
    from tools import manual_review, pilot_corrections

    path, sample = original(53372, cfg)
    altered = tmp_path / path.name
    altered.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(ValueError, match=sample.id):
        manual_review.inspect_house(sample, altered, None, cfg)
    with pytest.raises(ValueError, match=sample.id):
        pilot_corrections.build(sample.model_copy(update={"split": Split.TEST}), path, cfg)
    sample.sheet.spec.eaves_m += 1
    with pytest.raises(ValueError, match=sample.id):
        manual_review.inspect_house(sample, path, None, cfg)


def test_complete_input(cfg):
    from tools import manual_review

    _, sample = original(53372, cfg)
    for samples in ([], [sample], [sample, sample]):
        with pytest.raises(ValueError):
            manual_review.audit(samples, None, cfg)


def test_training_links(cfg):
    from genfacade.schema import ElementClass, FixedField, Mode, Rule
    from genfacade.train import tokens
    from tools import manual_training

    _, sample = original(100804, cfg)
    before = sample.model_dump_json()
    paired, missed = manual_training.link(sample)
    assert not missed
    assert sample.model_dump_json() == before
    for side in paired.sheet.facades:
        linked = [e for e in side.elements if e.fixed]
        assert len(linked) == len(side.side.openings)
        assert all(e.fixed == [FixedField.X, FixedField.W] and e.floor == 1 for e in linked)
    walls = tokens.bare(tokens.given_sides(paired.sheet, Mode.BLIND))
    answer = tokens.decode(tokens.answer(paired.sheet, Mode.BLIND, cfg), walls, cfg)
    assert all(not e.fixed for f in answer.facades for e in f.elements
               if e.cls is ElementClass.WINDOW)
    for mode in Mode:
        assert Rule.PLAN_OPENING in manual_training.roundtrip(sample, cfg)[mode]
        assert Rule.PLAN_OPENING not in manual_training.roundtrip(paired, cfg)[mode]
    with pytest.raises(ValueError):
        manual_training.link(sample.model_copy(update={"split": Split.TEST}))


def test_unpaired_and_ambiguous(cfg):
    from tools import manual_training

    _, garage = original(34833, cfg)
    _, missed = manual_training.link(garage)
    assert len(missed) == 1 and missed[0]["side"] == 2
    _, sample = original(100804, cfg)
    side = sample.sheet.facades[1]
    obj = next(e for e in side.elements if e.floor == 1 and e.x_m == side.side.openings[0].x_m)
    side.elements.append(obj.model_copy(update={"id": "copy"}))
    paired, missed = manual_training.link(sample)
    assert missed[0]["side"] == 1
    assert all(not e.fixed for e in paired.sheet.facades[1].elements)


def test_reject_bad_correction(cfg, monkeypatch):
    from tools import manual_review, pilot_corrections

    path, sample = original(52873, cfg)
    recipe = pilot_corrections.RECIPES[sample.id]
    monkeypatch.setitem(recipe, "lower", recipe["lower"][:1])
    with pytest.raises(ValueError, match="остались ошибки"):
        manual_review.inspect_house(sample, path, None, cfg)
