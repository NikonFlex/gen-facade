"""Проверка распознавания команд по частям слова в Studio."""

from pathlib import Path

import numpy

from genfacade.models import edit_intent


def test_color_and_covering_are_distinct(tmp_path: Path) -> None:
    file = tmp_path / "editor.npz"
    numpy.savez_compressed(
        file, classes=["roof.kind", "roof.color"], terms=["матер", "цвет"],
        weights=[[5., 0.], [0., 5.]],
    )
    model = edit_intent.load(file)
    assert model.predict("Цвет крыши")[0] == "roof.color"
    assert model.predict("Смени материал крыши")[0] == "roof.kind"
    assert model.predict("Окна") == ("other", 0.0)
