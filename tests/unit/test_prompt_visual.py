"""Тесты расчёта корреляции Спирмена и таблицы визуального соответствия промпту (gf#400)."""

from genfacade.metrics.prompt_visual import (
    PromptVisualRow,
    format_prompt_visual_table,
    spearman_corr,
)


def test_spearman_corr_monotonic_and_ties() -> None:
    assert spearman_corr([1.0, 2.0, 3.0, 4.0], [10.0, 20.0, 30.0, 40.0]) == 1.0
    assert spearman_corr([1.0, 2.0, 3.0, 4.0], [40.0, 30.0, 20.0, 10.0]) == -1.0
    assert spearman_corr([1.0, 1.0, 2.0, 3.0], [1.0, 1.0, 2.0, 3.0]) == 1.0
    assert spearman_corr([1.0, 1.0, 1.0], [1.0, 2.0, 3.0]) is None
    assert spearman_corr([1.0, 2.0], [1.0, 2.0]) is None


def test_format_prompt_visual_table() -> None:
    rows = [
        PromptVisualRow("stub", 30, 0.45, 0.24, 0.52),
        PromptVisualRow("qlora", 30, 0.78, 0.29, 0.81),
    ]
    md = format_prompt_visual_table(rows, 0.642, 0.415)
    assert "| stub | 30 | 0.450 | 0.240 | 0.520 |" in md
    assert "| qlora | 30 | 0.780 | 0.290 | 0.810 |" in md
    assert "vs VQAScore = 0.642" in md
    assert "vs CLIP-T = 0.415" in md
