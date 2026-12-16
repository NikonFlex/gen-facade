"""Тесты точечного дообучения нативного Qwen-редактора (gf#648)."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from genfacade.train import native_data
from genfacade.train.native_corpus import EXAM_SHA, exam
from genfacade.train.step1_records import ModeKind, normalize_prompt
from tools import native_studio


def test_create_styles_exist_in_styles_toml():
    """Все стили в _CREATE_STYLES реально есть в styles.toml."""
    from genfacade import config

    valid = set(config.load().styles.styles)
    assert all(style in valid for _, style in native_data._CREATE_STYLES)


@pytest.mark.slow
def test_prepare_polish_covers_synonyms_mixed_safety_and_shed_roofs():
    """Полировочный корпус даёт синонимы поверхностей, смешанные инъекции и односкатные крыши."""
    rows = native_data.prepare_polish(160)
    assert len(rows) == 160

    exam_prompts = {normalize_prompt(r.prompt) for r in exam()}
    assert all(normalize_prompt(r.prompt) not in exam_prompts for r in rows)

    double_prompts = [r.prompt.lower() for r in rows if r.id.startswith("double-")]
    assert any("фасад" in p for p in double_prompts)
    assert any("кровл" in p for p in double_prompts)

    safety_rows = [r for r in rows if r.id.startswith("safety-")]
    assert safety_rows
    mixed_safety = [
        r for r in safety_rows
        if r.state is not None
        and r.response.unsupported == ["prompt_injection"]
        and r.response.patch.is_empty()
        and r.response.action is None
    ]
    assert len(mixed_safety) >= len(safety_rows) // 2

    first_rows = [r for r in rows if r.id.startswith("first-") and r.mode is ModeKind.CREATE]
    assert any(r.response.patch.roof_kind == "shed" for r in first_rows)


def test_prepare_train_dir_polish_requires_full_parent(tmp_path: Path):
    """Дообучение поверх edit_run требует завершённого родителя на 10000 записей и адаптер."""
    parent = tmp_path / "edit-100"
    (parent / "adapter").mkdir(parents=True)
    (parent / "adapter" / "adapter_model.safetensors").write_bytes(b"ok")
    (parent / "training.json").write_text(json.dumps({"count": 500, "exam": EXAM_SHA}))

    with pytest.raises(ValueError, match="10000"):
        native_studio._prepare_polish_dir(tmp_path / "edit-200", parent, count=160)

    (parent / "training.json").write_text(json.dumps({"count": 10000, "exam": EXAM_SHA}))
    with patch.object(
        native_data, "save_polish", side_effect=lambda folder, _count: folder.mkdir(parents=True)
    ) as mocked:
        adapter = native_studio._prepare_polish_dir(tmp_path / "edit-200", parent, count=160)
    assert adapter == parent / "adapter"
    mocked.assert_called_once_with(tmp_path / "edit-200", 160)
