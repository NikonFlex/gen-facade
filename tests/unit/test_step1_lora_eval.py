"""Юнит-тесты QLoRA-инференса, обучения (CPU-части) и оценки шага 1 (gf#575)."""

import json
import time
from pathlib import Path

import pytest

from genfacade import edit
from genfacade.metrics.step1_eval import EvalRow, evaluate_predictor, format_markdown_table
from genfacade.models.step1_lora import (
    ADAPTER_ENV_VAR,
    DEFAULT_BASE_MODEL,
    Step1Predictor,
    format_step1_messages,
    parse_step1_json,
    predictor_from_env,
)
from genfacade.models.step1_schema import (
    MaterialPatch,
    Step1Patch,
    Step1Response,
    WallOp,
    WallOpKind,
)
from genfacade.schema import PaletteRole, RoofKind
from genfacade.train.step1_corpus import CorpusRecord, build_records, write_jsonl
from genfacade.train.step1_lora import (
    IM_END,
    IM_START,
    LoraConfig,
    build_arg_parser,
    build_training_text,
    evaluate_suite,
    load_training_examples,
    main,
    split_prompt_and_target,
)


def test_parse_step1_json_variants() -> None:
    expected = Step1Response(
        patch=Step1Patch(style="barnhouse", roof_kind=RoofKind.GABLE, shutters=False),
        wall_ops=[WallOp(kind=WallOpKind.MAKE_BLIND, side="N")],
        unsupported=["балкон"],
        reply="Применено.",
    )
    payload = expected.model_dump_json()

    assert parse_step1_json(payload) == expected
    assert parse_step1_json(f"```json\n{payload}\n```") == expected
    assert parse_step1_json(f"Ответ модели: {{не json}} вот: {payload} готово.") == expected
    assert parse_step1_json("[1, 2, 3]") is None
    assert parse_step1_json('{"patch": {"floors": 99}}') is None
    assert parse_step1_json("просто текст без json") is None
    assert parse_step1_json("   ") is None


def test_format_step1_messages_with_and_without_state() -> None:
    no_state = format_step1_messages("Сделай шале.")
    assert len(no_state) == 2
    assert no_state[0]["role"] == "system"
    assert no_state[1] == {"role": "user", "content": "Сделай шале."}

    with_state = format_step1_messages("Сделай крышу плоской.", {"style": "classic"})
    assert "STATE:" in with_state[1]["content"]
    assert "REQUEST:" in with_state[1]["content"]
    assert "Сделай крышу плоской." in with_state[1]["content"]


def test_predictor_fallback_without_adapter(cfg, tmp_path: Path) -> None:
    pred_none = Step1Predictor(adapter_dir=None)
    assert not pred_none.has_adapter()
    resp = pred_none.predict("Сделай стиль шале и добавь ставни", {"style": "classic"}, cfg)
    assert resp.patch.style == "chalet"
    assert resp.patch.shutters is True

    pred_missing = Step1Predictor(adapter_dir=tmp_path / "missing-adapter")
    assert not pred_missing.has_adapter()
    resp2 = pred_missing.predict("Убери водосток", {"gutters": True}, cfg)
    assert resp2.patch.gutters is False


def test_predictor_retry_and_error_fallback(cfg, tmp_path: Path, monkeypatch) -> None:
    adapter_dir = tmp_path / "adapter"
    adapter_dir.mkdir()
    predictor = Step1Predictor(adapter_dir=adapter_dir, max_retries=2)
    assert predictor.has_adapter()

    good = Step1Response(patch=Step1Patch(style="modern", gutters=False), reply="Ок.")
    attempts: list[int] = []

    def fake_generate(_messages: list[dict[str, str]], attempt: int) -> str:
        attempts.append(attempt)
        if attempt == 0:
            return "битый вывод без json"
        return f"```json\n{good.model_dump_json()}\n```"

    monkeypatch.setattr(predictor, "_generate_raw", fake_generate)
    got = predictor.predict("Сделай модерн без водостока", {"style": "classic"}, cfg)
    assert got == good
    assert attempts == [0, 1]
    assert predictor.generate_raw("Тест", {"style": "classic"}) == "битый вывод без json"

    monkeypatch.setattr(predictor, "_generate_raw", lambda _m, _a: "всегда мусор")
    fb = predictor.predict("Добавь ставни", {"style": "classic"}, cfg)
    assert fb.patch.shutters is True

    def raise_runtime(_m: list[dict[str, str]], _a: int) -> str:
        raise RuntimeError("CUDA OOM")

    monkeypatch.setattr(predictor, "_generate_raw", raise_runtime)
    fb_err = predictor.predict("Сделай крышу плоской", {"style": "classic"}, cfg)
    assert fb_err.patch.roof_kind is RoofKind.FLAT


def test_predictor_from_env_caching(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv(ADAPTER_ENV_VAR, raising=False)
    p1 = predictor_from_env()
    p2 = predictor_from_env()
    assert p1 is p2
    assert not p1.has_adapter()

    adapter_dir = tmp_path / "lora_env"
    adapter_dir.mkdir()
    monkeypatch.setenv(ADAPTER_ENV_VAR, str(adapter_dir))
    p3 = predictor_from_env()
    p4 = predictor_from_env()
    assert p3 is p4
    assert p3.has_adapter()
    assert p3.adapter_dir == adapter_dir


def test_evaluate_predictor_oracle_and_broken(cfg) -> None:
    records = build_records(40, seed=77, prefix="eval", cfg=cfg)

    with pytest.raises(ValueError, match="пуст"):
        evaluate_predictor("empty", [], lambda r: (r.response, 0.0))

    perfect = evaluate_predictor(
        "oracle",
        records,
        lambda rec: (rec.response.model_dump_json(), 1.5),
    )
    assert perfect.n == 40
    assert perfect.json_valid == 1.0
    assert perfect.prompt_fidelity == 1.0
    assert perfect.edit_preservation == 1.0
    assert perfect.unsupported_f1 == 1.0
    assert perfect.color_harmony == 1.0
    assert perfect.latency_ms == 1.5

    broken = evaluate_predictor("broken", records, lambda _rec: ("<<<мусор>>>", 2.0))
    assert broken.json_valid == 0.0
    assert broken.prompt_fidelity == 0.0
    assert broken.edit_preservation == 0.0
    assert broken.unsupported_f1 == 0.0
    assert broken.color_harmony == 0.0


def test_evaluate_predictor_edge_cases() -> None:
    edit_rec = CorpusRecord(
        id="e-1",
        mode="edit",
        lang="ru",
        state={"style": "classic", "floors": 2, "gutters": True, "shutters": False},
        prompt="Включи ставни.",
        response=Step1Response(patch=Step1Patch(shutters=True), reply="Ок."),
    )
    unsup_rec = CorpusRecord(
        id="u-1",
        mode="unsupported",
        lang="ru",
        state={"style": "classic"},
        prompt="Добавь балкон.",
        response=Step1Response(unsupported=["балкон"], reply="Нельзя."),
    )

    def sloppy(rec: CorpusRecord) -> tuple[Step1Response, float]:
        if rec.id == "e-1":
            return (
                Step1Response(
                    patch=Step1Patch(
                        shutters=True,
                        gutters=False,
                        materials={
                            PaletteRole.MAIN: MaterialPatch(color="#ff00ff"),
                            PaletteRole.ROOF: MaterialPatch(color="#fe01fe"),
                        },
                    ),
                    reply="Ок.",
                ),
                3.0,
            )
        return (
            Step1Response(
                patch=Step1Patch(style="modern"),
                unsupported=["выносной балкон"],
                reply="Нет.",
            ),
            3.0,
        )

    row = evaluate_predictor("sloppy", [edit_rec, unsup_rec], sloppy)
    assert row.json_valid == 1.0
    assert row.prompt_fidelity == 0.5
    assert row.edit_preservation < 1.0
    assert row.unsupported_f1 == 1.0
    assert row.color_harmony == 0.5

    create_only = CorpusRecord(
        id="c-1",
        mode="create",
        lang="ru",
        state=None,
        prompt="Классический дом.",
        response=Step1Response(patch=Step1Patch(style="classic"), reply="Ок."),
    )
    clean_row = evaluate_predictor("clean", [create_only], lambda r: (r.response, 0.5))
    assert clean_row.edit_preservation == 1.0
    assert clean_row.unsupported_f1 == 1.0


def test_evaluate_stub_on_corpus_and_markdown_table(cfg) -> None:
    records = build_records(40, seed=123, prefix="stub", cfg=cfg)

    def run_stub(rec: CorpusRecord) -> tuple[Step1Response, float]:
        started = time.perf_counter()
        resp = edit.stub_edit(rec.prompt, rec.state or {}, cfg)
        return resp, (time.perf_counter() - started) * 1000.0

    row = evaluate_predictor("stub", records, run_stub)
    assert isinstance(row, EvalRow)
    assert row.json_valid == 1.0
    assert row.prompt_fidelity > 0.0
    assert row.edit_preservation > 0.5
    assert row.unsupported_f1 > 0.0
    assert row.color_harmony > 0.5
    assert row.latency_ms >= 0.0

    table = format_markdown_table([row])
    lines = table.splitlines()
    assert len(lines) == 3
    assert lines[0].startswith("| Модель | N | JSON valid |")
    assert "| stub | 40 | 1.000 |" in lines[2]


def test_lora_config_and_training_text_helpers(cfg, tmp_path: Path) -> None:
    default_cfg = LoraConfig()
    assert default_cfg.base_model == DEFAULT_BASE_MODEL
    assert default_cfg.base_model == "Qwen/Qwen3-4B-Instruct-2507"
    assert default_cfg.r == 16
    assert default_cfg.lora_alpha == 32
    assert default_cfg.epochs == 3
    assert len(default_cfg.target_modules) == 7

    records = build_records(6, seed=99, prefix="tr", cfg=cfg)
    example = records[0].to_chat_example()
    text = build_training_text(example)
    assert f"{IM_START}system\n" in text
    assert f"{IM_START}user\n" in text
    assert f"{IM_START}assistant\n" in text
    assert IM_END in text

    prompt_part, target_part = split_prompt_and_target(example)
    assert prompt_part.endswith(f"{IM_START}assistant\n")
    assert target_part.endswith(f"{IM_END}\n")
    assert prompt_part + target_part == text

    jsonl_path = tmp_path / "train.jsonl"
    write_jsonl(records, jsonl_path)
    loaded = load_training_examples(jsonl_path)
    assert len(loaded) == 6
    assert loaded[0]["id"] == records[0].id

    empty_path = tmp_path / "empty.jsonl"
    empty_path.write_text("\n  \n", encoding="utf-8")
    with pytest.raises(ValueError, match="пуст"):
        load_training_examples(empty_path)
    with pytest.raises(ValueError, match="messages"):
        build_training_text({"messages": []})
    with pytest.raises(ValueError, match="role"):
        build_training_text({"messages": [{"role": "user"}]})
    with pytest.raises(ValueError, match="assistant"):
        split_prompt_and_target({"messages": [{"role": "user", "content": "hi"}]})


def test_train_cli_and_evaluate_suite_mocked(cfg, tmp_path: Path, monkeypatch) -> None:
    records = build_records(8, seed=55, prefix="cli", cfg=cfg)
    train_path = tmp_path / "train.jsonl"
    test_path = tmp_path / "test.jsonl"
    out_dir = tmp_path / "out"
    write_jsonl(records, train_path)
    write_jsonl(records, test_path)

    parser = build_arg_parser()
    parsed = parser.parse_args([
        "--train", str(train_path),
        "--out", str(out_dir),
        "--epochs", "4",
        "--test", str(test_path),
    ])
    assert parsed.epochs == 4
    assert parsed.eval_test == test_path

    adapter_dir = out_dir / "adapter"
    adapter_dir.mkdir(parents=True)
    gold_by_prompt = {r.prompt: r.response.model_dump_json() for r in records}

    def fake_gen_raw(self: Step1Predictor, prompt: str, state=None, attempt: int = 0) -> str:
        del state, attempt
        if self.has_adapter():
            return gold_by_prompt[prompt]
        return json.dumps({"patch": {}, "wall_ops": [], "unsupported": [], "reply": ""})

    monkeypatch.setattr(Step1Predictor, "generate_raw", fake_gen_raw)
    markdown = evaluate_suite(test_path, adapter_dir, DEFAULT_BASE_MODEL, out_dir)
    assert "| stub |" in markdown
    assert "| zero_shot |" in markdown
    assert "| qlora |" in markdown
    assert (out_dir / "summary.md").is_file()

    called: dict[str, object] = {}

    def fake_train_lora(tp: Path, od: Path, lcfg: LoraConfig) -> Path:
        called["train"] = (tp, od, lcfg.epochs)
        return adapter_dir

    monkeypatch.setattr("genfacade.train.step1_lora.train_lora", fake_train_lora)
    code = main([
        "--train", str(train_path),
        "--out", str(out_dir),
        "--epochs", "3",
        "--eval-test", str(test_path),
    ])
    assert code == 0
    assert called["train"] == (train_path, out_dir, 3)
