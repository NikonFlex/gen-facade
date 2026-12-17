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


@pytest.mark.parametrize("number", [22175, 22269, 34082, 34988, 36813, 54651, 54687, 54738,
                                    55357, 55417, 55437])
def test_extended_review(number, cfg):
    from tools import manual_review

    path, sample = original(number, cfg)
    row = manual_review.inspect_house(sample, path, None, cfg)
    candidate = row["candidate"]
    assert row["original"]["review"] and not candidate["checks"]["review"]
    assert candidate["checks"]["openings"] == row["original"]["openings"]
    result = Sample.model_validate(candidate["sample"])
    assert result.plan == sample.plan
    assert [f.side for f in result.sheet.facades] == [f.side for f in sample.sheet.facades]
    if number == 55417:
        assert candidate["set_aside"][0]["box"] == row["original"]["lost_zones"][0]["box"]
    if number == 34988:
        assert len(result.sheet.facades[0].zones[-1].shape) == 6


def test_profile_scope(cfg):
    from tools import synthetic_profile

    _, home = original(55437, cfg)
    before = cfg.model_dump_json()
    profile = synthetic_profile.fit([home], cfg)
    assert profile == synthetic_profile.fit([home], cfg)
    assert before == cfg.model_dump_json()
    for name, style in profile.styles.styles.items():
        prev = cfg.styles.styles[name]
        assert style.floors_weights[0] / sum(style.floors_weights) >= (
            prev.floors_weights[0] / sum(prev.floors_weights) - 1e-8)
        assert all(w > 0 for w, old in zip(style.floors_weights, prev.floors_weights, strict=True)
                   if old > 0)
    for invalid in [[], [home, home], [home.model_copy(update={"split": Split.VAL})],
                    [home.model_copy(update={"split": Split.TEST})]]:
        with pytest.raises(ValueError):
            synthetic_profile.fit(invalid, cfg)


def test_extension_scope(cfg):
    from tools import development_set

    _, home = original(53372, cfg)
    paired = development_set.prepare(home, cfg)
    assert len(paired["tasks"]) == 3 and len(paired["edits"]) == 5
    with pytest.raises(ValueError):
        development_set.prepare(home.model_copy(update={"split": Split.TEST}), cfg)
    _, garage = original(34833, cfg)
    match, = development_set.prepare(garage, cfg)["unmatched"]
    assert match["actual"] == "garage_door" and match["width_m"] > 0



def test_existing_six_panels(cfg):
    from tools import pilot_edits

    _, home = original(22175, cfg)
    edit = pilot_edits.operations(home, cfg)[-1]
    assert edit["before"] != edit["value"]
    assert pilot_edits.apply(home.sheet, edit) != home.sheet


def test_paired_generation(tmp_path, cfg, monkeypatch):
    from genfacade.datasets import store
    from genfacade.schema import Source
    from tools import synthetic_profile

    _, home = original(55437, cfg)
    out = tmp_path / "synthetic-pair"
    with pytest.raises(ValueError):
        synthetic_profile.compare([home], cfg, [3, 3], out)
    assert not out.exists()
    first = synthetic_profile.compare([home], cfg, [850004], out)
    again = synthetic_profile.compare([home], cfg, [850004], tmp_path / "again")
    assert first == again
    assert first["profile"]["count"] == first["default"]["count"] == 1
    sample = store.read(out, Source.SYNTHETIC, synthetic_profile.build.sample_id(850004))
    assert sample.split is synthetic_profile.build.split(850004, cfg.synthetic)
    with pytest.raises(ValueError):
        synthetic_profile.fit([sample], cfg)
    with pytest.raises(FileExistsError):
        synthetic_profile.compare([home], cfg, [3], out)
    monkeypatch.setattr(synthetic_profile.pilot_review, "_geometry",
                        lambda *args: [{"rule": "overlap"}])
    bad = synthetic_profile.compare([home], cfg, [3], tmp_path / "bad")
    assert 3 in bad["rejected"] and bad["profile"]["count"] == 0
