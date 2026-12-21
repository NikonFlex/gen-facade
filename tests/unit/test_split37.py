"""Разнообразие контуров и размеров, контроль повторов gf#859."""

from itertools import product

import pytest

from genfacade.schema import Split
from tools.hybrid.fresh.arch37 import split


def _rows():
    return [
        dict(id=str(i), plan=i, coarse=i, shape=i, outline=p, floors=f)
        for i, (p, f, _) in enumerate(
            product(("bar", "wing", "court", "t", "bay", "annex"), (1, 2), range(4))
        )
    ]


def test_balance_beats_size_and_ignores_order():
    rows = _rows()
    stats = split.assign(rows)
    assert stats["component"]["val"] == 12
    assert stats["component"]["train"] == 36
    for i in range(0, 48, 4):
        assert sum(r["split"] is Split.VAL for r in rows[i : i + 4]) == 1
    reverse = _rows()[::-1]
    assert split.assign(reverse) == stats
    assert reverse[::-1] == rows


def test_transitive_family_may_span_strata_and_keys():
    rows = _rows()
    rows[4]["plan"] = rows[0]["plan"]
    rows[8]["coarse"] = rows[4]["coarse"]
    rows[12]["shape"] = rows[8]["shape"]
    stats = split.assign(rows)
    assert stats["component"]["max_group"] == 4
    assert len({rows[i]["split"] for i in (0, 4, 8, 12)}) == 1
    assert stats["coarse"]["val_seen"] == 0
    with pytest.raises(ValueError):
        split.assign([rows[i] for i in (0, 4, 8, 12)])


def test_coarse_leak_and_singleton():
    rows = _rows()[:5]
    stats = split.assign(rows)
    assert stats["component"]["val"] == 1
    left = next(r for r in rows if r["split"] is Split.TRAIN)
    right = next(r for r in rows if r["split"] is Split.VAL)
    right["coarse"] = left["coarse"]
    with pytest.raises(ValueError):
        split.verify(rows)


def test_near_respects_scale_reflection_vertex_count_and_boundary():
    a = [(0, 0), (10, 0), (10, 4), (0, 4)]
    b = [(2, 20), (10, 20), (10, 0), (2, 0)]
    assert split._distance(a, b[1:] + b[:1]) == 0
    assert split._distance(a, b[:-1]) is None
    b[0] = (1, 20)
    b[3] = (1, 0)
    assert split._distance(a, b) == pytest.approx(0.05)
    assert split._near({"a": a}, {"b": b}, split._distance)["near"] == 1


def test_edit_counts_substitution_insertion_and_deletion():
    assert split._edit((1, 2, 3), (0, 1, 2, 4)) == 0.5
    assert split._edit((1, 2, 3), (2, 3)) == pytest.approx(1 / 3)
    assert split._edit((1, 2), (1, 2)) == 0


def test_component_sizes_and_coverage():
    rows = _rows()
    rows[1]["coarse"] = rows[0]["coarse"]
    rows[2]["plan"] = rows[1]["plan"]
    stats = split.assign(rows)
    assert stats["component_sizes"]["bar"] == [3, 1, 1, 1, 1, 1]
    assert stats["counts"][Split.VAL]["bar"] == [1, 1]


def test_normalized_prompt_does_not_conflate_different_answers(tmp_path):
    import json

    folder = tmp_path / "step1"
    folder.mkdir()
    for part, prompt in ((Split.TRAIN, "Дом   у моря"), (Split.VAL, "дом у моря")):
        row = dict(
            id=part,
            messages=[
                {"role": "system", "content": "sys"},
                {"role": "user", "content": prompt},
                {"role": "assistant", "content": part},
            ],
        )
        (folder / f"{part}.jsonl").write_text(json.dumps(row))
    stats = split._texts(tmp_path, {p: p for p in split.PARTS})
    assert stats["prompt"]["val_seen"] == stats["near"]["near"] == 1
    assert stats["input"]["val_seen"] == stats["answer"]["val_seen"] == 0


def test_step4_separates_masks_and_splits_at_answer(tmp_path, monkeypatch):
    import numpy

    from genfacade import config
    from genfacade.schema import Mode
    from genfacade.train import fit, tokens

    parts = {
        p: fit.Sequences(
            [numpy.array([0, 1, i]), numpy.array([i, 1, 0])],
            [1, 1],
            [p, p],
            [Mode.BLIND, Mode.WITH_OPENINGS],
        )
        for i, p in enumerate(split.PARTS, 2)
    }
    loaded = fit.Corpus(parts, ["x", tokens.Mark.ANSWER, "y", "z"], 3)
    monkeypatch.setattr(fit, "load", lambda *_: loaded)
    cfg = config.load()
    expected = {p: p for p in split.PARTS}
    stats = split._prefixes(tmp_path, expected, cfg)
    assert stats[Mode.BLIND]["input"]["val_seen"] == 1
    assert stats[Mode.BLIND]["answer"]["val_seen"] == 0
    assert stats[Mode.WITH_OPENINGS]["input"]["val_seen"] == 0
    assert stats[Mode.WITH_OPENINGS]["answer"]["val_seen"] == 1
    assert stats[Mode.WITH_OPENINGS]["near"]["median"] == 0.5
    parts[Split.VAL].answer_at[0] = 0
    with pytest.raises(ValueError):
        split._prefixes(tmp_path, expected, cfg)


def test_final_tie_keeps_both_storeys_after_filter():
    rows = _rows()[:8]
    points = {}
    for row, depth in zip(rows, (80, 80, 80, 20, 80, 80, 80, 40), strict=True):
        row["scheme"] = str(row["floors"])
        points[row["id"]] = [(0, 0), (100, 0), (100, depth), (0, depth)]
    stats = split.balanced(rows, points)
    assert stats["counts"][Split.VAL]["bar"] == [1, 1]
    assert {r["id"] for r in rows if r["split"] is Split.VAL} == {"3", "7"}
