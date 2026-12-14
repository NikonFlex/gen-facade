"""Тесты сериализации/разбора стен и бенчмарка GPT vs QLoRA-LLM на шаге 4 (gf#585)."""

from __future__ import annotations

import inspect
import json
import sys
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from genfacade import config, parts, pipeline
from genfacade.datasets.synthetic import build
from genfacade.metrics import calibrate
from genfacade.schema import DOOR_OPENING_KINDS, OPENINGS, FacadeSheet, Mode, OpeningKind
from genfacade.train import step4_qlora, step4_qlora_full
from genfacade.train.step4_qlora import (
    Step4BenchRow,
    build_sft_pairs,
    format_comparison_table,
    parse_wall_json,
    serialize_wall_input,
    serialize_wall_target,
)
from genfacade.train.step4_qlora_full import (
    FullHouseEvalStats,
    build_house_sft_pairs,
    decode_house_answer,
    format_fullhouse_stats,
    serialize_house_pair,
)


class _FakeTensor:
    def __init__(self, data: list[list[int]]) -> None:
        self.data = data
        self.shape = (len(data), len(data[0]) if data else 0)

    def clone(self) -> _FakeTensor:
        return _FakeTensor([list(r) for r in self.data])

    def __setitem__(self, _idx: Any, _val: Any) -> None:
        pass

    def __getitem__(self, idx: Any) -> list[int]:
        return self.data[idx]


class _FakeLoss:
    def __truediv__(self, _other: float) -> _FakeLoss:
        return self

    def backward(self) -> None:
        pass

    def item(self) -> float:
        return 0.5


class _FakeParam:
    requires_grad = True
    device = "cpu"


class _FakeLM:
    config = SimpleNamespace(use_cache=True)

    def gradient_checkpointing_enable(self) -> None:
        pass

    def parameters(self) -> Any:
        yield _FakeParam()

    def train(self) -> None:
        pass

    def eval(self) -> None:
        pass

    def __call__(self, input_ids: Any, labels: Any = None) -> Any:
        return SimpleNamespace(loss=_FakeLoss())

    def generate(self, input_ids: _FakeTensor, **_kw: Any) -> _FakeTensor:
        return _FakeTensor([input_ids.data[0] + [7, 8]])

    def save_pretrained(self, out_dir: str) -> None:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        (Path(out_dir) / "adapter.bin").write_bytes(b"ok")

    def get_memory_footprint(self) -> int:
        return 2_400_000_000


class _FakeInputs(dict[str, Any]):
    def to(self, _device: Any) -> _FakeInputs:
        return self


class _FakeTokenizer:
    pad_token: str | None = None
    eos_token = "<eos>"  # noqa: S105

    def __init__(
        self, decoded: str = '[{"c":"window","x":1.0,"y":0.9,"w":1.2,"h":1.4}]'
    ) -> None:
        self._decoded = decoded

    def apply_chat_template(self, msgs: Any, **_kw: Any) -> str:
        return "|".join(m["content"] for m in msgs)

    def encode(self, text: str, add_special_tokens: bool = False) -> list[int]:
        return [1, 2, 3, 4] if len(text) > 5 else [1, 2]

    def __call__(self, _text: str, **_kw: Any) -> _FakeInputs:
        return _FakeInputs(input_ids=_FakeTensor([[1, 2]]))

    def decode(self, _toks: Any, skip_special_tokens: bool = True) -> str:
        return self._decoded

    def save_pretrained(self, out_dir: str) -> None:
        Path(out_dir).mkdir(parents=True, exist_ok=True)


class _FakeOptim:
    def __init__(self, _params: Any, lr: float = 1e-4) -> None:
        self.param_groups = [{"lr": lr}]

    def zero_grad(self) -> None:
        pass

    def step(self) -> None:
        pass


def _fake_torch_module() -> ModuleType:
    mod = ModuleType("torch")
    mod.bfloat16 = "bf16"  # type: ignore[attr-defined]
    mod.long = "int64"  # type: ignore[attr-defined]
    mod.manual_seed = lambda _s: None  # type: ignore[attr-defined]
    mod.tensor = lambda data, **_kw: _FakeTensor(data)  # type: ignore[attr-defined]
    mod.no_grad = nullcontext  # type: ignore[attr-defined]
    mod.optim = SimpleNamespace(AdamW=_FakeOptim)  # type: ignore[attr-defined]
    mod.nn = SimpleNamespace(utils=SimpleNamespace(clip_grad_norm_=lambda _p, _m: None))  # type: ignore[attr-defined]
    mod.cuda = SimpleNamespace(  # type: ignore[attr-defined]
        is_available=lambda: False,
        reset_peak_memory_stats=lambda: None,
        max_memory_allocated=lambda: 0,
        empty_cache=lambda: None,
    )
    return mod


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


def test_step4_benchmark_main_with_fakes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_hf(monkeypatch, '[{"c":"window","x":1.0,"y":0.9,"w":1.2,"h":1.4}]')

    class _FakeGpt:
        def prompt(self, bare, mode, cfg):
            assert all(not f.elements and not f.zones for f in bare.facades)
            return mode

        def answer(self, prompt, bare, seed, cfg):
            assert prompt is Mode.WITH_OPENINGS
            return SimpleNamespace(sheet=bare)

    fake_ckpt = tmp_path / "model.pt"
    fake_ckpt.write_bytes(b"0" * 1024)
    orig_load = config.load

    def _patched_load() -> config.Config:
        c = orig_load()
        return c.model_copy(
            update={
                "models": c.models.model_copy(
                    update={"layout": c.models.layout.model_copy(update={"checkpoint": fake_ckpt})}
                )
            }
        )

    monkeypatch.setattr(config, "load", _patched_load)
    monkeypatch.setattr(pipeline, "trained_model", lambda _cfg: _FakeGpt())

    out_dir = tmp_path / "bench"
    rc = step4_qlora.main([
        "--out",
        str(out_dir),
        "--train-houses",
        "1",
        "--test-houses",
        "1",
        "--epochs",
        "1",
    ])
    assert rc == 0
    md = (out_dir / "step4_arch_comparison.md").read_text(encoding="utf-8")
    assert "| GPT-10.8M (наш) | 1 |" in md
    assert "| Qwen3-4B-Instruct-2507 (zero-shot) | 1 |" in md
    assert "| Qwen3-4B-Instruct-2507 (QLoRA) | 1 |" in md
    assert "| 2400.0 |" in md
    assert "1850.0" not in md and "Qwen2.5-3B" not in md
    assert (out_dir / "loss.json").exists()


def _install_fake_hf(monkeypatch: pytest.MonkeyPatch, decoded: str) -> None:
    fake_tf = ModuleType("transformers")
    fake_tf.AutoTokenizer = SimpleNamespace(from_pretrained=lambda _m: _FakeTokenizer(decoded))  # type: ignore[attr-defined]
    fake_tf.AutoModelForCausalLM = SimpleNamespace(from_pretrained=lambda _m, **_kw: _FakeLM())  # type: ignore[attr-defined]
    fake_tf.BitsAndBytesConfig = lambda **_kw: SimpleNamespace(**_kw)  # type: ignore[attr-defined]
    fake_peft = ModuleType("peft")
    fake_peft.prepare_model_for_kbit_training = lambda m: m  # type: ignore[attr-defined]
    fake_peft.LoraConfig = lambda **_kw: SimpleNamespace(**_kw)  # type: ignore[attr-defined]
    fake_peft.get_peft_model = lambda m, _c: m  # type: ignore[attr-defined]
    fake_peft.PeftModel = SimpleNamespace(from_pretrained=lambda m, _p: m)  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "torch", _fake_torch_module())
    monkeypatch.setitem(sys.modules, "transformers", fake_tf)
    monkeypatch.setitem(sys.modules, "peft", fake_peft)


def test_fullhouse_roundtrip_and_format() -> None:
    cfg = config.load()
    sheet = build.sample(0, cfg).sheet
    cond, ans = serialize_house_pair(sheet, Mode.WITH_OPENINGS, cfg)
    assert cond.startswith("<house>") and ans.startswith("<answer>")
    assert "<wall>" in ans and ans.endswith("<end>")

    bare = step4_qlora_full._bare_copy(sheet)
    decoded = decode_house_answer(ans, bare, Mode.WITH_OPENINGS, cfg)
    assert decoded is not None and len(decoded.facades) == len(sheet.facades)
    assert decode_house_answer("", bare, Mode.WITH_OPENINGS, cfg) is None
    assert decode_house_answer("bad_token <end>", bare, Mode.WITH_OPENINGS, cfg) is None

    assert len(build_house_sft_pairs(2, cfg, include_real=False, start_seed=0)) == 2
    row = FullHouseEvalStats("with_openings", 64, 60, 55, 1.3, 18000.0, 3.1)
    assert "| with_openings | 64 | 60/64 | 55/64 |" in format_fullhouse_stats([row])


def test_fullhouse_main_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = config.load()
    sample_sheet = build.sample(0, cfg).sheet
    _, valid_ans = serialize_house_pair(sample_sheet, Mode.WITH_OPENINGS, cfg)
    _install_fake_hf(monkeypatch, valid_ans)
    monkeypatch.setattr(
        calibrate, "houses", lambda _src, _split, _lim, _cfg: {"house_0": sample_sheet}
    )

    out_dir = tmp_path / "full_out"
    rc = step4_qlora_full.main([
        "--out", str(out_dir), "--train-houses", "2", "--val-houses", "1",
        "--epochs", "1", "--grad-accum", "2", "--retries", "2",
    ])
    assert rc == 0
    assert (out_dir / "loss.json").exists()
    assert (out_dir / "step4_fullhouse_summary.md").exists()
    assert (out_dir / "qlora-sheets" / "with_openings" / "model" / "house_0.json").exists()


def test_step4_qlora_blind_uses_given_sides(house, cfg, monkeypatch: pytest.MonkeyPatch) -> None:
    """В глухом режиме окна плана не остаются в сторонах — иначе валидатор требует их."""
    _install_fake_hf(monkeypatch, "[]")
    captured: list[FacadeSheet] = []
    monkeypatch.setattr(step4_qlora, "snap", lambda sheet, _cfg: captured.append(sheet) or sheet)
    monkeypatch.setattr(step4_qlora, "validate", lambda _sheet, _cfg: [])
    monkeypatch.setattr(step4_qlora, "errors", lambda violations: violations)
    step4_qlora._eval_llm_step4(
        "m", [house, house], cfg, base_model="m", adapter_dir=None
    )
    blind = captured[1]
    assert all(o.kind in DOOR_OPENING_KINDS
               for f in blind.facades for o in f.side.openings)


def test_fullhouse_blind_input_has_only_given_openings(
    house, cfg, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Генерация в глухом режиме получает стороны без окон плана (tokens.given_sides)."""
    assert not parts.stepped(house)
    assert any(o.kind is OpeningKind.WINDOW for f in house.facades for o in f.side.openings)
    _install_fake_hf(monkeypatch, "[]")
    monkeypatch.setattr(calibrate, "houses", lambda *_a: {"h": house})
    monkeypatch.setattr(step4_qlora_full, "_load_eval_lm", lambda *_a: (object(), object(), "cpu"))
    seen: list[tuple[Mode, FacadeSheet]] = []

    def fake_gen(runner, bare, mode, *args, **kwargs):
        seen.append((mode, bare))
        return house, True, 1

    monkeypatch.setattr(step4_qlora_full, "_generate_one_house", fake_gen)
    step4_qlora_full.export_realtest_sheets(tmp_path / "adapter", tmp_path / "out", cfg)
    blind = next(bare for mode, bare in seen if mode is Mode.BLIND)
    assert all(o.kind in DOOR_OPENING_KINDS
               for f in blind.facades for o in f.side.openings)


def test_fullhouse_writes_refusal_for_undecoded_and_invalid(
    house, cfg, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """На диске — лист только у прошедшего валидатор; у брака и неразобранного — refusal."""
    assert not parts.stepped(house)
    _install_fake_hf(monkeypatch, "[]")
    names = ["ok", "invalid", "undecoded"]
    monkeypatch.setattr(calibrate, "houses", lambda *_a: {n: house for n in names})
    monkeypatch.setattr(step4_qlora_full, "_load_eval_lm", lambda *_a: (object(), object(), "cpu"))
    calls = {"n": 0}

    def fake_gen(runner, bare, mode, *args, **kwargs):
        case = calls["n"] % len(names)
        calls["n"] += 1
        if case == 0:
            return house, True, 1
        if case == 1:
            return house, False, 2
        return None, False, 3

    monkeypatch.setattr(step4_qlora_full, "_generate_one_house", fake_gen)
    out = tmp_path / "out"
    step4_qlora_full.export_realtest_sheets(tmp_path / "adapter", out, cfg)
    for mode in Mode:
        folder = out / mode / "model"
        FacadeSheet.model_validate_json((folder / "ok.json").read_text())
        for name in ("invalid", "undecoded"):
            data = json.loads((folder / f"{name}.json").read_text())
            assert "refusal" in data, (mode, name)


def test_fullhouse_handles_stepped_house_by_parts(
    cfg, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ступенчатый дом раскладывается по частям и собирается обратно, а не теряет стены."""
    sheet = build.sample(2, cfg).sheet
    assert parts.stepped(sheet) and len(parts.sub_sheets(sheet)) > 1
    _install_fake_hf(monkeypatch, "[]")
    monkeypatch.setattr(calibrate, "houses", lambda *_a: {"h": sheet})
    monkeypatch.setattr(step4_qlora_full, "_load_eval_lm", lambda *_a: (object(), object(), "cpu"))
    split = parts.split(sheet)
    calls: list[int] = []

    def fake_gen(runner, bare, mode, *args, **kwargs):
        floors = bare.spec.floors
        calls.append(floors)
        return split[floors], True, 1

    monkeypatch.setattr(step4_qlora_full, "_generate_one_house", fake_gen)
    out = tmp_path / "out"
    step4_qlora_full.export_realtest_sheets(tmp_path / "adapter", out, cfg)
    groups = len(parts.sub_sheets(sheet))
    assert len(calls) == groups * len(Mode)
    for mode in Mode:
        made = FacadeSheet.model_validate_json(
            (out / mode / "model" / "h.json").read_text()
        )
        assert len(made.facades) == len(sheet.facades)


def _overlong_first_wall(sheet: FacadeSheet, cfg: config.Config) -> FacadeSheet:
    """Копия дома, у первой стены длина больше tokens.max_m."""
    return sheet.model_copy(update={"facades": [
        f.model_copy(update={"side": f.side.model_copy(
            update={"length_m": cfg.tokens.max_m + 1.0})})
        if i == 0 else f
        for i, f in enumerate(sheet.facades)
    ]})


def test_fullhouse_skips_overlong_wall_and_writes_refusal(
    house, cfg, tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Стена длиннее tokens.max_m не роняет прогон: дом получает отказ на диске."""
    too_long = _overlong_first_wall(house, cfg)
    _install_fake_hf(monkeypatch, "[]")
    monkeypatch.setattr(calibrate, "houses", lambda *_a: {"long": too_long})
    monkeypatch.setattr(step4_qlora_full, "_load_eval_lm", lambda *_a: (object(), object(), "cpu"))
    out = tmp_path / "out"
    step4_qlora_full.export_realtest_sheets(tmp_path / "adapter", out, cfg)
    for mode in Mode:
        data = json.loads((out / mode / "model" / "long.json").read_text())
        assert "refusal" in data


def test_fullhouse_train_pairs_split_stepped_and_skip_overlong(
    cfg, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Обучение пишет и части ступенчатого дома, а длинную стену пропускает без падения."""
    n = 6
    samples = [build.sample(i, cfg).sheet for i in range(n)]
    expected = sum(len(parts.split(s)) if parts.stepped(s) else 1 for s in samples)
    pairs = build_house_sft_pairs(n, cfg, include_real=False, start_seed=0)
    assert len(pairs) == expected and expected > n
    long_sheet = _overlong_first_wall(samples[0], cfg)
    monkeypatch.setattr(step4_qlora_full.build, "sample",
                        lambda _seed, _cfg: SimpleNamespace(sheet=long_sheet))
    assert build_house_sft_pairs(1, cfg, include_real=False) == []


def test_fullhouse_cli_config_and_token_budget(tmp_path: Path) -> None:
    """CLI принимает -c, а бюджеты не обрезают ответы manual (BPE-лимиты подняты)."""
    cli = step4_qlora_full._make_cli().parse_args(
        ["--out", str(tmp_path / "out"), "-c", str(tmp_path / "cfg")]
    )
    assert cli.config == [tmp_path / "cfg"]
    assert cli.max_len >= 4096
    assert cli.max_new_tokens >= 3072
    default = inspect.signature(step4_qlora_full.export_realtest_sheets).parameters[
        "max_new_tokens"].default
    assert default >= 3072


def test_fullhouse_gpu_job_builds_manual_and_fits_budget() -> None:
    """Джоба GPU собирает manual, передаёт -c и не берёт 10000×10 эпох из общих входов."""
    workflow = (Path(__file__).resolve().parents[2] / ".github/workflows/gpu.yml").read_text()
    step = workflow.split("name: Полнодомный QLoRA-рематч шага 4")[1].split("- name:")[0]
    assert "genfacade -c \"$cfg\" manual" in step
    assert "-c \"$cfg\"" in step
    assert "inputs.houses" not in step and "inputs.epochs" not in step
    assert "--max-len 4096" in step and "--max-new-tokens 3072" in step
