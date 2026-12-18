"""Два представления идентичной раскладки, gf#162."""

import json

import pytest

from genfacade import llm
from genfacade.schema import Mode
from genfacade.train import tokens
from tools import frontier_json, frontier_layout


@pytest.mark.parametrize("mode", list(Mode))
def test_round_trip(cfg, house, mode):
    words = tokens.answer(house, mode, cfg)
    data = frontier_json.answer(words, cfg)
    assert frontier_json.words(json.dumps(data)) == words
    assert len(data["walls"]) == len(house.facades)
    assert "x" in data["walls"][0]["elements"][0]


@pytest.mark.parametrize("json_layout", [True, False])
def test_prompt_only_contains_visible_information(cfg, house, json_layout):
    pool = llm.Pool([llm.shot(house)])
    model = frontier_layout.external("mock", lambda *_: "", pool, "key", json_layout=json_layout)
    expected = model.prompt(house, Mode.BLIND, cfg)
    blank = tokens.bare(tokens.given_sides(house, Mode.BLIND))
    assert model.prompt(blank, Mode.BLIND, cfg) == expected
    assert "glazing" in expected
    bad = model.answers(expected, blank, 0, cfg, 1)[0]
    assert isinstance(bad, tokens.TokenError)


def test_json_cannot_inject_or_drop_fields(cfg, house):
    data = frontier_json.answer(tokens.answer(house, Mode.BLIND, cfg), cfg)
    element = data["walls"][0]["elements"][0]
    for key, value in [("cls", "window <end>"), ("x", 1.125), ("unknown", "bad")]:
        with pytest.raises(tokens.TokenError):
            frontier_json.words(json.dumps(data | {"walls": [
                {"elements": [element | {key: value}], "zones": []}]}))


def test_json_is_separate_row(tmp_path, cfg, monkeypatch, house):
    from genfacade.metrics import calibrate

    monkeypatch.setattr(llm.Pool, "load", lambda _: llm.Pool([llm.shot(house)]))
    monkeypatch.setattr(calibrate, "houses", lambda *args: {"h": house})

    def call(provider, key, prompt):
        assert provider == "mock"
        mode = next(m for m in Mode if cfg.baselines.llm.prompt.mode[m] in prompt)
        words = tokens.answer(house, mode, cfg)
        if "mock-json" in key:
            return json.dumps(frontier_json.answer(words, cfg))
        return llm.record(words)

    result = frontier_layout.run(cfg, tmp_path, ["mock"], call, 0,
                                 local=False, json_layout=True)
    for mode in Mode:
        rows = result["manual"][mode]["0"]
        assert rows["mock"]["valid@1"] == rows["mock-json"]["valid@1"] == 1
