"""gf#162 — замены моделей в полном конвейере без платных вызовов."""

import json
from pathlib import Path

import pytest

from genfacade import baselines, llm, pipeline
from genfacade.models import bridge
from genfacade.models.step1_schema import Step1Patch, Step1Response
from genfacade.models.stub import ModelError
from genfacade.schema import Mode, Refusal
from genfacade.train.tokens import Answer, vocabulary
from tools import frontier_end

MANIFEST = Path("tests/fixtures/frontier_end.json")


class Layout:
    path = Path("fixture")

    def __init__(self, cfg):
        self.words = vocabulary(cfg)

    def prompt(self, bare, mode, cfg):
        return (mode, len(bare.facades))

    def answers(self, prompt, bare, seed, cfg, n):
        return [Answer([], baselines.genplan(bare, cfg))] * n


def test_demo_cost(cfg):
    assert frontier_end.budget(cfg, MANIFEST, 0) == 40
    assert frontier_end.budget(cfg, MANIFEST, 1) == 14
    assert len(frontier_end.inputs(MANIFEST, 1)) == 1


def test_repeated_id_invalid(cfg, tmp_path):
    case = json.loads(MANIFEST.read_text())[0]
    manifest = tmp_path / "duplicate.json"
    manifest.write_text(json.dumps([case, case]))
    with pytest.raises(ValueError, match="id"):
        frontier_end.budget(cfg, manifest, 0)


def test_no_checkpoint_stops_before_api(cfg, tmp_path):
    with pytest.raises(ModelError) as err:
        frontier_end.run(cfg, tmp_path, ["x"], pytest.fail, 1, manifest=MANIFEST)
    assert err.value.code is Refusal.MODEL_MISSING


def test_wrong_vocabulary_stops_before_api(cfg, tmp_path, models, monkeypatch):
    wrong = Layout(cfg)
    wrong.words = []
    monkeypatch.setattr(pipeline, "trained_model", lambda settings: wrong)
    with pytest.raises(ModelError) as err:
        frontier_end.run(cfg, tmp_path, ["x"], pytest.fail, 1, manifest=MANIFEST)
    assert err.value.code is Refusal.MODEL_MISMATCH
    assert not models


@pytest.fixture
def models(monkeypatch, cfg):
    from tools import frontier_layout, frontier_text

    calls = []

    def predict(provider, call, key, text, state, attempts):
        calls.append(provider)
        return Step1Response(patch=Step1Patch(floors=1 if provider == "local" else 2,
                                              style="modern"))

    monkeypatch.setattr(pipeline, "trained_model", lambda settings: Layout(cfg))
    monkeypatch.setattr(pipeline, "to_png", lambda *args: False)
    monkeypatch.setattr(llm.Pool, "load", lambda cfg: llm.Pool([]))
    monkeypatch.setattr(frontier_layout, "external", lambda *args: Layout(cfg))
    monkeypatch.setattr(frontier_text, "predict", predict)
    return calls


def test_four_pairs_both_modes_and_final_claims(cfg, tmp_path, models):
    result = frontier_end.run(cfg, tmp_path, ["x"], pytest.fail, 1, manifest=MANIFEST)
    assert sorted(models) == ["local", "x"]
    assert bridge.current.get() is None
    assert len(result["rows"]) == len(result["summary"]) == 4 * len(Mode)
    for row in result["rows"]:
        assert row["json_valid"] and row["svg_valid"]
        assert row["success"] == (row["step1"] == "local")
        assert len(row["claims"]) == 2
    assert len(list(tmp_path.rglob(pipeline.SHEET_JSON))) == 8
    json.dumps(result)
    folder = tmp_path / "simple" / Mode.BLIND / "local" / "local"
    (folder / pipeline.SHEET).write_text("<svg/>")
    broken = frontier_end._evaluate(folder, cfg, "Одноэтажный дом в современном стиле")
    assert not broken["svg_valid"] and not broken["success"]


def test_step1_failure_kept_in_denominator(cfg, tmp_path, models, monkeypatch):
    from tools import frontier_text

    def reject(*args, **kwargs):
        raise RuntimeError("no response")

    monkeypatch.setattr(frontier_text, "predict", reject)
    result = frontier_end.run(cfg, tmp_path, ["x"], pytest.fail, 1, manifest=MANIFEST)
    assert len(result["rows"]) == 8
    assert all(not row["success"] and row["refusal"] for row in result["rows"])
    assert all(row["n"] == 1 and row["success_rate"] == 0 for row in result["summary"])
