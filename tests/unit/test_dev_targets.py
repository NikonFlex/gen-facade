"""Рабочие ответы проверяются декодером без доступа к тестовым домам."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from genfacade import parts, validate
from genfacade.datasets import manual
from genfacade.schema import OPENINGS, Mode, Split
from genfacade.snap import snap
from genfacade.train import tokens
from tools import manual_training, pilot_corrections


def _home(name, cfg):
    with Path("docs/data/dev82-v1.csv").open() as source:
        split = next(Split(r["split"]) for r in csv.DictReader(source) if r["id"] == name)
    path = Path("markup/stroim") / f"{name}.toml"
    sample, _ = manual.house(manual.read(path), cfg.data.manual)
    sample = sample.model_copy(update={"split": split})
    if name in pilot_corrections.RECIPES:
        _, sample, _ = pilot_corrections.build(sample, path, cfg)
    return manual_training.link(sample)[0]


def _classes(wall):
    return Counter(e.cls for e in wall.elements if e.cls in OPENINGS)


@pytest.mark.parametrize("name", ["st-22175", "st-34082", "st-42623", "st-108242", "st-54687"])
def test_projected(name, cfg):
    from tools import dev_targets

    original = _home(name, cfg)
    before = original.model_dump_json()
    result = dev_targets.project(original, cfg)
    assert result.clean
    assert before == original.model_dump_json()
    assert result.sample.plan == original.plan
    assert result.sample.sheet == original.sheet or result.seams
    assert result == dev_targets.project(original, cfg)
    for record, unit in parts.records(name, result.sample.sheet):
        for mode in Mode:
            answer = result.answers[record, mode]
            if name == "st-54687":
                assert answer == tokens.answer(unit, mode, cfg)
            walls = tokens.bare(tokens.given_sides(unit, mode))
            after = snap(tokens.decode(answer, walls, cfg), cfg.checks)
            assert not validate.errors(validate.validate(after, cfg.checks))
            assert list(map(_classes, unit.facades)) == list(map(_classes, after.facades))


def test_unresolved_and_scope(cfg):
    from tools import dev_targets

    home = _home("st-34833", cfg)
    result = dev_targets.project(home, cfg)
    assert not result.clean
    assert all(result.answers[home.id, mode] == tokens.answer(home.sheet, mode, cfg)
               for mode in Mode)
    with pytest.raises(ValueError):
        dev_targets.project(home.model_copy(update={"split": Split.TEST}), cfg)
    for invalid in [[home, home], [home], []]:
        with pytest.raises(ValueError):
            dev_targets.check_inputs(invalid)


@pytest.mark.slow
def test_dev_release(tmp_path, cfg):
    import json

    import numpy

    from genfacade.datasets import store
    from genfacade.schema import Source
    from genfacade.train import corpus
    from tools import dev_targets

    samples = list(dev_targets.from_markup(cfg))
    out = tmp_path / "targets"
    dev_targets.export(samples, out, cfg)
    report = json.loads((out / "_roundtrip.json").read_text())
    assert len(report) == len(samples) == 82
    assert sum(r["clean"] for r in report) >= 78
    assert (out / "_results.csv").read_bytes() == (
        dev_targets.GROUPS.with_name("dev82-v2.csv")).read_bytes()
    with numpy.load(out / Source.MANUAL / corpus.ARRAYS, allow_pickle=False) as arrays:
        words = arrays["vocabulary"].tolist()
        assert words == tokens.vocabulary(cfg)
        assert len(arrays["ends"]) == 164
        start = 0
        for i, end in enumerate(arrays["ends"]):
            key = arrays["sample"][i]
            sample = store.read(out, Source.MANUAL, parts.house_of(key))
            unit = parts.unit_of(key, sample.sheet)
            mode = corpus.MODES[arrays["mode"][i]]
            sequence = [words[j] for j in arrays["ids"][start:end]]
            start = end
            at = sequence.index(tokens.Mark.ANSWER)
            assert sequence[:at] == tokens.condition(unit, mode, cfg)
            _, errors = dev_targets.readback(unit, mode, sequence[at:], cfg)
            row = next(r for r in report if r["id"] == sample.id)
            assert not row["clean"] or not errors
