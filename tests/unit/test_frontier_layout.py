"""Сравнение шага 4 без платных вызовов (gf#162)."""

import json

import pytest

from genfacade import llm, pipeline
from genfacade.metrics import calibrate, table
from genfacade.models.stub import ModelError
from genfacade.schema import Mode, Refusal, Rule, Source
from genfacade.train import tokens
from tools import frontier_layout


@pytest.fixture
def replies(cfg, house, monkeypatch):
    pool = llm.Pool([llm.shot(house)])
    monkeypatch.setattr(llm.Pool, "load", lambda _: pool)
    return {k: v for mode in Mode for k, v in
            llm.stub_replies(tokens.bare(tokens.given_sides(house, mode)), mode, cfg).items()}


def test_one_key_per_attempt_and_first_good(tmp_path, cfg, real, replies):
    calls = []

    def call(provider, key, prompt):
        calls.append((provider, key))
        condition = llm.condition_of(prompt, cfg.baselines.llm.prompt.condition)
        reply = replies[condition]
        if len(calls) % 2:
            return " ".join(line for line in tokens.lines(reply.split())
                            if not line.startswith("role:"))
        return reply

    result = frontier_layout.run(cfg, tmp_path, ["mock"], call, 0, repeats=2, local=False)
    for mode in Mode:
        row = result[Source.MANUAL][mode]["0"]["mock"]
        assert row["n"] == len(real)
        assert row["valid@1"] == row["raw_valid@1"] == 0
        assert row["valid@2"] == row["valid@3"] == row["valid"] == 1
        root = tmp_path / Source.MANUAL / "0" / "mock" / mode
        assert all(table.valid(item) for item in table.load(root / "model", cfg, set(real)))
        attempts = json.loads((root / "attempts" / "h0.json").read_text())
        assert len(attempts) == 2 and attempts[1]["raw"] and attempts[1]["snapped"]
        assert Rule.FINISH in attempts[0]["errors"] and not attempts[1]["errors"]
    assert len(set(calls)) == len(calls) == 2 * len(real) * len(Mode) * 2


def test_transport_does_not_consume_generation_retries(tmp_path, cfg, real, replies):
    calls = []

    def call(provider, key, prompt):
        calls.append(key)
        raise RuntimeError("unavailable")

    result = frontier_layout.run(cfg, tmp_path, ["mock"], call, 0, local=False)
    assert len(calls) == len(real) * len(Mode)
    row = result[Source.MANUAL][Mode.BLIND]["0"]["mock"]
    assert row["valid"] == 0
    assert row["houses"]["h0"]["refusal"]["code"] == Refusal.LLM_UNAVAILABLE


def test_missing_or_legacy_checkpoint_stops_before_api(tmp_path, cfg, monkeypatch):
    for model in [None, type("Old", (), {"words": []})()]:
        monkeypatch.setattr(pipeline, "trained_model", lambda _, m=model: m)
        with pytest.raises(ModelError) as err:
            frontier_layout.run(cfg, tmp_path, ["mock"], _forbidden, 1)
        assert err.value.code == (Refusal.MODEL_MISMATCH if model else Refusal.MODEL_MISSING)


def test_controlled_guard_comparison(tmp_path, cfg, real, replies, monkeypatch):
    class Control:
        path = cfg.models.layout.checkpoint
        words = tokens.vocabulary(cfg)

        def prompt(self, sheet, mode, cfg):
            return llm.record(tokens.condition(sheet, mode, cfg))

        def answers(self, prompt, sheet, seed, cfg, n):
            if not cfg.models.layout.constrain:
                return [tokens.TokenError("broken")]
            words = replies[prompt].split()
            return [tokens.Answer(words, tokens.decode(words, sheet, cfg))]

    monkeypatch.setattr(pipeline, "trained_model", lambda _: Control())
    result = frontier_layout.run(cfg, tmp_path, [], _forbidden, 0, attempts=1)
    rows = result[Source.MANUAL][Mode.BLIND]["0"]
    assert rows["gpt-guard"]["valid"] == 1
    assert rows["gpt-free"]["valid"] == 0
    assert rows["gpt-free"]["delta_valid_ci95"] == [-1, -1]
    assert frontier_layout.counts(cfg, 0, True)[Source.BUILDINGNET] == dict.fromkeys(real, 1)


def test_empty_source_is_not_a_score(tmp_path, cfg, monkeypatch, replies):
    monkeypatch.setattr(calibrate, "houses", lambda *args: {})
    with pytest.raises(ValueError, match="manual"):
        frontier_layout.run(cfg, tmp_path, ["mock"], _forbidden, 0, local=False)


def _forbidden(*args):
    pytest.fail("Вызовов быть не должно")


def test_common_scores_keep_refusals(tmp_path, cfg, real, replies, monkeypatch):
    from genfacade.metrics import visual

    monkeypatch.setattr(visual, "available", lambda: False)
    options = cfg.metrics.realtest.model_copy(update={"bootstrap": 2})
    metrics = cfg.metrics.model_copy(update={"realtest": options})
    cfg = cfg.model_copy(update={"metrics": metrics})

    def call(provider, key, prompt):
        condition = llm.condition_of(prompt, cfg.baselines.llm.prompt.condition)
        return "?" if "h1" in key else replies[condition]

    result = frontier_layout.run(cfg, tmp_path, ["mock"], call, 0, local=False)
    scores = frontier_layout.score(cfg, tmp_path, result)
    for mode in Mode:
        data = scores[Source.MANUAL][mode]["0"]
        assert data["rows"]["mock"]["valid"] == 0.75
        assert data["common_rows"]["mock"]["count"] == 3
        assert data["common"] == ["h0", "h2", "h3"]
        methods = frontier_layout.methods(tmp_path, Source.MANUAL, mode)
        assert set(methods) == {"mock", calibrate.REFERENCE}
        assert not (methods["mock"] / "h1.json").exists()


def test_pairwise_comparison_even_if_global_intersection_empty(cfg, tmp_path, house, real,
                                                               monkeypatch):
    from genfacade.metrics import visual

    monkeypatch.setattr(visual, "available", lambda: False)
    mode = Mode.WITH_OPENINGS
    rows = {method: {"houses": {"h0": {}, "h1": {}}}
            for method in [*frontier_layout.Control, "mock"]}
    for method, ids in zip(rows, [["h0", "h1"], [], ["h0"]], strict=True):
        folder = tmp_path / Source.MANUAL / "0" / method / mode / "model"
        calibrate.write(folder, ids, [house] * len(ids))
    data = {Source.MANUAL: {mode: {"0": rows}}}
    got = frontier_layout.score(cfg, tmp_path, data)[Source.MANUAL][mode]["0"]
    assert got["common"] == []
    pair = got["paired"]["mock"]
    assert pair["common"] == ["h0"]
    assert pair["rows"]["mock"]["count"] == pair["rows"]["gpt-guard"]["count"] == 1
