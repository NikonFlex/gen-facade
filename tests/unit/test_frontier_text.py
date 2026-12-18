"""Шаг 1 в сравнении моделей. Сеть и загрузка весов заменены ответами."""

import json
from contextlib import nullcontext

import pytest

from genfacade.models import step1_lora
from tools import frontier_text

GOOD = '{"patch":{"floors":2}}'


def test_predict_uses_current_contract_without_gold():
    calls = []

    def answer(provider, key, prompt):
        calls.append((provider, key, prompt))
        return GOOD if len(calls) == 2 else '{"wrong":1}'

    result = frontier_text.predict("candidate", answer, "case", "дом", {"floors": 1})
    assert result.patch.floors == 2
    assert [key for _, key, _ in calls] == ["case-1", "case-2"]
    assert calls[0][2] == calls[1][2]
    assert step1_lora.SYSTEM_PROMPT in calls[0][2]
    assert 'STATE:\n{"floors":1}' in calls[0][2]


def test_rejection_has_no_rule_fallback():
    with pytest.raises(RuntimeError):
        frontier_text.predict("candidate", lambda *_: "{", "case", "два этажа", None)
    with pytest.raises(FileNotFoundError):
        frontier_text.predict("local", lambda *_: GOOD, "case", "два этажа", None)


@pytest.fixture
def datasets(monkeypatch):
    path = frontier_text.DATASETS["manual"]
    monkeypatch.setattr(frontier_text, "DATASETS", dict(manual=path, test=path))


def test_repair_and_failure_stay_in_denominator(cfg, datasets, tmp_path):
    keys = []

    def answer(provider, key, prompt):
        keys.append(key)
        if key.startswith("text-test-"):
            raise RuntimeError("offline")
        return GOOD[:-1] if key.endswith("-2") else '{"patch":{"floors":20}}'

    rows = frontier_text.run(cfg, tmp_path, ["candidate"], answer, 1, local=False)
    assert len(set(keys)) == len(keys) == 4
    manual = rows["manual"]["candidate"]
    assert manual["n"] == 1
    assert manual["first"]["raw_json"] == 1
    assert manual["first"]["json_valid"] == 0
    assert manual["final"]["raw_schema"] == 0
    assert manual["final"]["json_valid"] == 1
    assert manual["final"]["safety_refusal"] is None
    assert rows["test"]["candidate"]["final"]["json_valid"] == 0
    trace = json.loads((tmp_path / "manual" / "candidate.jsonl").read_text())
    assert len(trace["attempts"]) == 2
    assert trace["attempts"][1]["raw"] == GOOD[:-1]
    assert trace["attempts"][0]["raw_schema"] is False
    assert rows["manual"]["rule"]["n"] == 1


def test_local_and_base_direct_generation(cfg, datasets, tmp_path, monkeypatch):
    class Base:
        def disable_adapter(self):
            return nullcontext()

    predictor = step1_lora.Step1Predictor(adapter_dir=tmp_path)
    monkeypatch.setattr(step1_lora, "predictor_from_env", lambda: predictor)
    monkeypatch.setattr(predictor, "_ensure_loaded", lambda: (Base(), None))
    monkeypatch.setattr(predictor, "_generate_raw", lambda messages, idx: GOOD)
    rows = frontier_text.run(cfg, tmp_path, [], lambda *_: pytest.fail(), 1)
    for name in ("local", "base"):
        assert rows["manual"][name]["first"]["raw_schema"] == 1
        assert rows["manual"][name]["final"]["json_valid"] == 1


def test_budget_for_chains_and_limits(cfg, datasets, tmp_path):
    keys = []

    def answer(provider, key, prompt):
        keys.append(key)
        return "{"

    assert frontier_text.budget(1) == 4
    assert frontier_text.budget(1, multi_turn=True) == 10
    rows = frontier_text.run(cfg, tmp_path, ["candidate"], answer, 1, local=False, multi_turn=True)
    assert len(set(keys)) == len(keys) == 10
    assert rows["multi_turn"]["candidate"]["valid_turns"] == 0
    assert rows["multi_turn"]["candidate"]["successful_chains"] == 0


def test_preflight_has_no_rule_fallback(monkeypatch, tmp_path):
    with pytest.raises(FileNotFoundError):
        frontier_text.preflight()
    predictor = step1_lora.Step1Predictor(adapter_dir=tmp_path)
    monkeypatch.setattr(step1_lora, "predictor_from_env", lambda: predictor)
    monkeypatch.setattr(predictor, "_generate_raw", lambda *_: "{")
    with pytest.raises(RuntimeError):
        frontier_text.preflight()
    monkeypatch.setattr(predictor, "_generate_raw", lambda *_: GOOD)
    frontier_text.preflight()


def test_extra_action_is_not_exact_even_if_other_fields_match(cfg, datasets, tmp_path):
    valid = '{"patch":{"floors":1,"style":"scandinavian"}}'
    invalid = '{"patch":{"floors":1,"style":"scandinavian","shutters":true}}'

    def answer(provider, key, prompt):
        return valid if provider == "exact" else invalid

    rows = frontier_text.run(cfg, tmp_path, ["exact", "extra"], answer, 1, local=False)
    assert rows["manual"]["exact"]["final"]["exact_patch_ops"] == 1
    assert rows["manual"]["extra"]["final"]["exact_patch_ops"] == 0
