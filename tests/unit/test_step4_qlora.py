"""Тесты сериализации/разбора стен и бенчмарка GPT vs QLoRA-LLM на шаге 4 (gf#585)."""

from __future__ import annotations

import sys
from contextlib import nullcontext
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

from genfacade import config, pipeline
from genfacade.datasets.synthetic import build
from genfacade.metrics import calibrate
from genfacade.schema import OPENINGS, Mode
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
        def generate(self, bare: Any, _mode: Any) -> Any:
            return bare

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
    assert "| Qwen2.5-3B (QLoRA) | 1 |" in md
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
