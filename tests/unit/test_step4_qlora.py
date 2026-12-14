"""Тесты сериализации/разбора стен шага 4 для сравнения GPT vs QLoRA-LLM (gf#585)."""

from genfacade import config
from genfacade.datasets.synthetic import build
from genfacade.schema import OPENINGS, Mode
from genfacade.train.step4_qlora import (
    Step4BenchRow,
    build_sft_pairs,
    format_comparison_table,
    parse_wall_json,
    serialize_wall_input,
    serialize_wall_target,
)


def test_step4_wall_roundtrip_and_table() -> None:
    cfg = config.load()
    sheet = build.sample(0, cfg).sheet
    f0 = sheet.facades[0]
    inp = serialize_wall_input(f0, sheet.spec, Mode.WITH_OPENINGS)
    tgt = serialize_wall_target(f0)
    assert '"floors"' in inp and '"mode":"with_openings"' in inp
    parsed = parse_wall_json(tgt)
    assert parsed is not None
    expected = [e for e in f0.elements if e.cls in OPENINGS]
    assert len(parsed) == len(expected)

    assert parse_wall_json("not json") is None
    assert parse_wall_json('[{"c":"bad","x":1,"y":1,"w":1,"h":1}]') is None

    pairs = build_sft_pairs(2, cfg, start_seed=0)
    assert len(pairs) >= 8

    md = format_comparison_table([
        Step4BenchRow("GPT-10.8M (наш)", 20, 1.0, 0.95, 0.4, 85.0, 0.15, 44.0),
        Step4BenchRow("Qwen2.5-3B (QLoRA)", 20, 0.92, 0.65, 1.1, 4200.0, 2.8, 1977.0),
    ])
    assert "| GPT-10.8M (наш) |" in md and "| Qwen2.5-3B (QLoRA) |" in md
