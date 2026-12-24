"""Тесты IntentEncoder (gf#861 v0.3): архитектура, API, изоляция eval, обучение и качество."""

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
import torch

from tools.hybrid.gf861.v3 import intent, intent_data

EVAL_PATH = Path("outputs/gf861-v3/intent/blind.json")
DIAGNOSTIC_PATH = EVAL_PATH.with_name("eval_ru40.json")
MODEL_PATH = Path("outputs/gf861-v3/models/intent.pt")
STATS_PATH = Path("outputs/gf861-v3/intent/final.json")
EXPECTED_LABELS = [
    "light",
    "private",
    "modern",
    "classic",
    "banColumns",
    "modernMaterials",
    "classicMaterials",
]


def test_labels_and_seeds_are_disjoint() -> None:
    assert intent.LABEL_NAMES == EXPECTED_LABELS
    assert len({intent_data.DATA_SEED, intent_data.VAL_SEED, intent.TRAIN_SEED}) == 3


def test_model_param_count_in_target_band() -> None:
    model = intent.IntentEncoder()
    params = intent.count_parameters(model)
    assert 200_000 <= params <= 800_000, f"params={params}"


def test_trainer_does_not_reference_eval_file() -> None:
    for path in (Path(intent.__file__), Path(intent_data.__file__)):
        source = path.read_text(encoding="utf-8")
        assert "eval_ru40" not in source
        assert "blind.json" not in source


@pytest.mark.parametrize("held", [EVAL_PATH, DIAGNOSTIC_PATH])
def test_dataset_disjoint_from_frozen_eval(held: Path) -> None:
    eval_doc = json.loads(held.read_text(encoding="utf-8"))
    assert len(eval_doc["items"]) == 40
    eval_texts = {intent_data.normalize_text(x["text"]) for x in eval_doc["items"]}
    train_rows, val_rows = intent_data.build_splits()
    assert len(train_rows) >= 1200
    assert len(val_rows) >= 200
    train_texts = {intent_data.normalize_text(r.text) for r in train_rows}
    val_texts = {intent_data.normalize_text(r.text) for r in val_rows}
    assert train_texts.isdisjoint(val_texts)
    assert train_texts.isdisjoint(eval_texts)
    assert val_texts.isdisjoint(eval_texts)


def test_featurization_and_forward_shapes() -> None:
    model = intent.IntentEncoder()
    feats = intent_data.encode_batch(["Светлая гостиная", "Quiet bedrooms"])
    logits = model(feats["ngrams"], feats["chars"])
    assert logits.shape == (2, 7)
    assert torch.isfinite(logits).all()


def test_save_load_roundtrip_and_strict_text_api(tmp_path: Path) -> None:
    model = intent.IntentEncoder()
    ckpt = tmp_path / "mini.pt"
    intent.save_checkpoint(model, ckpt, {"seed": intent.TRAIN_SEED})
    predictor = intent.load_intent(ckpt)
    out = predictor("Большие окна в гостиной")
    assert isinstance(out, list)
    assert len(out) == 7
    assert all(isinstance(v, float) and v in (0.0, 1.0) for v in out)
    assert predictor("Большие окна в гостиной") == out
    bad_value: Any = 123
    with pytest.raises(TypeError, match="text must be str"):
        predictor(bad_value)


def test_trained_checkpoint_accuracy_and_artifacts() -> None:
    if not MODEL_PATH.exists():
        pytest.skip("intent.pt not trained yet")
    stats = json.loads(STATS_PATH.read_text(encoding="utf-8"))
    eval_sha = hashlib.sha256(EVAL_PATH.read_bytes()).hexdigest()
    assert stats["eval_sha256"] == eval_sha
    assert 200_000 <= stats["param_count"] <= 800_000
    assert stats["checkpoint_bytes"] == MODEL_PATH.stat().st_size

    predictor = intent.load_intent(MODEL_PATH)
    eval_doc = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
    exact = 0
    for item in eval_doc["items"]:
        pred = predictor(item["text"])
        assert isinstance(pred, list) and len(pred) == 7
        assert all(isinstance(v, float) and v in (0.0, 1.0) for v in pred)
        if pred == [float(v) for v in item["target"]]:
            exact += 1
    assert exact >= 32, f"blind exact match too low: {exact}/40"
    assert exact / 40 == stats["eval"]["exact_match"]
