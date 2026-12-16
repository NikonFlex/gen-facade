"""Тесты промежуточных чекпойнтов, живого прогресса, SIGTERM и resume (gf#648)."""

import json
import os
import signal
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from genfacade.train import step1_lora
from genfacade.train.step1_lora import LoraConfig


def _make_fake_torch(
    *,
    lrs: list[float] | None = None,
    empty_cache_calls: list[int] | None = None,
    reserved_mb: int = 0,
    alloc_mb: int = 1024,
) -> SimpleNamespace:
    def opt_cls(_params, lr):
        groups = [{"lr": lr}]

        def _step():
            if lrs is not None:
                lrs.append(groups[0]["lr"])

        return SimpleNamespace(param_groups=groups, zero_grad=lambda: None, step=_step)

    cuda_ns = SimpleNamespace(
        is_available=lambda: True,
        memory_allocated=lambda: alloc_mb * 1024 * 1024,
        memory_reserved=lambda: reserved_mb * 1024 * 1024,
        empty_cache=lambda: empty_cache_calls.append(1) if empty_cache_calls is not None else None,
    )
    amp_ns = SimpleNamespace(autocast=lambda *_a, **_kw: _NullCtx())
    return SimpleNamespace(
        long="long",
        bfloat16="bf16",
        tensor=lambda rows, dtype=None, device=None: rows,
        optim=SimpleNamespace(AdamW=opt_cls),
        nn=SimpleNamespace(utils=SimpleNamespace(clip_grad_norm_=lambda _p, _m: None)),
        cuda=cuda_ns,
        amp=amp_ns,
    )


class _NullCtx:
    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False


class _FakeLoss:
    def __truediv__(self, _n):
        return self

    def backward(self):
        return None

    def detach(self):
        return SimpleNamespace(cpu=lambda: 0.25)


class _FakeModel:
    def __init__(self, *, on_step=None) -> None:
        self.seen: list[int] = []
        self.saved_dirs: list[Path] = []
        self._on_step = on_step

    def parameters(self):
        return iter([SimpleNamespace(device="cpu", requires_grad=True)])

    def train(self):
        return None

    def __call__(self, input_ids, attention_mask, labels):
        self.seen.append(input_ids[0][0])
        if self._on_step is not None:
            self._on_step(len(self.seen))
        return SimpleNamespace(loss=_FakeLoss())

    def save_pretrained(self, path):
        out = Path(path)
        out.mkdir(parents=True, exist_ok=True)
        (out / "adapter_model.safetensors").write_bytes(b"weights")
        self.saved_dirs.append(out)


class _FakeTokenizer:
    def save_pretrained(self, path):
        out = Path(path)
        out.mkdir(parents=True, exist_ok=True)
        (out / "tokenizer.json").write_text("{}", encoding="utf-8")


def test_sft_loop_saves_checkpoints_and_live_progress(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "torch", _make_fake_torch())
    model = _FakeModel()
    samples = [([i], [i]) for i in range(10)]
    cfg = LoraConfig(
        epochs=1, batch_size=1, grad_accum=2, log_every=2, save_every=4, seed=42,
    )
    step1_lora._run_sft_loop(
        model,
        samples,
        cfg,
        pad_id=0,
        save_dir=tmp_path / "adapter",
        tokenizer=_FakeTokenizer(),
        out_dir=tmp_path,
    )
    ckpt_dir = tmp_path / "checkpoint"
    assert (ckpt_dir / "adapter_model.safetensors").is_file()
    assert (ckpt_dir / "tokenizer.json").is_file()
    ckpt_meta = json.loads((ckpt_dir / "checkpoint.json").read_text(encoding="utf-8"))
    assert ckpt_meta["steps"] == 8 and ckpt_meta["total"] == 10

    progress = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert progress["status"] == "completed"
    assert progress["steps"] == 10 and progress["total"] == 10
    assert progress["last_checkpoint_step"] == 8

    log_lines = (tmp_path / "train.log").read_text(encoding="utf-8").splitlines()
    assert any("2/10" in line for line in log_lines)
    assert any("checkpoint" in line and "8/10" in line for line in log_lines)


def test_sft_loop_resume_skips_exact_prefix_and_continues_lr(tmp_path: Path, monkeypatch) -> None:
    full_lrs: list[float] = []
    monkeypatch.setitem(sys.modules, "torch", _make_fake_torch(lrs=full_lrs))
    samples = [([i], [i]) for i in range(12)]

    full_model = _FakeModel()
    full_cfg = LoraConfig(epochs=1, batch_size=1, grad_accum=4, lr=1e-4, log_every=0, seed=42)
    step1_lora._run_sft_loop(full_model, samples, full_cfg, pad_id=0)

    resumed_lrs: list[float] = []
    monkeypatch.setitem(sys.modules, "torch", _make_fake_torch(lrs=resumed_lrs))
    resumed_model = _FakeModel()
    resumed_cfg = LoraConfig(
        epochs=1, batch_size=1, grad_accum=4, lr=1e-4, log_every=0, seed=42, resume_step=5,
    )
    step1_lora._run_sft_loop(
        resumed_model, samples, resumed_cfg, pad_id=0, out_dir=tmp_path,
    )
    assert resumed_model.seen == full_model.seen[5:]
    assert resumed_lrs[0] == pytest.approx(full_lrs[1])
    progress = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert progress["steps"] == 12 and progress["status"] == "completed"


def test_sft_loop_sigterm_saves_checkpoint_and_raises(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "torch", _make_fake_torch())
    prev_handler = signal.getsignal(signal.SIGTERM)

    def trigger_stop(step_count: int) -> None:
        if step_count == 3:
            os.kill(os.getpid(), signal.SIGTERM)

    model = _FakeModel(on_step=trigger_stop)
    samples = [([i], [i]) for i in range(10)]
    cfg = LoraConfig(epochs=1, batch_size=1, grad_accum=2, log_every=1, save_every=100, seed=42)

    with pytest.raises(KeyboardInterrupt):
        step1_lora._run_sft_loop(
            model,
            samples,
            cfg,
            pad_id=0,
            save_dir=tmp_path / "adapter",
            tokenizer=_FakeTokenizer(),
            out_dir=tmp_path,
        )
    assert signal.getsignal(signal.SIGTERM) is prev_handler
    ckpt_json = tmp_path / "checkpoint" / "checkpoint.json"
    ckpt_meta = json.loads(ckpt_json.read_text(encoding="utf-8"))
    assert ckpt_meta["steps"] == 3
    assert (tmp_path / "checkpoint" / "adapter_model.safetensors").is_file()
    assert not (tmp_path / "adapter" / "adapter_model.safetensors").is_file()

    progress = json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))
    assert progress["status"] == "interrupted" and progress["steps"] == 3


def test_sft_loop_cuda_empty_cache_on_high_reserved(monkeypatch) -> None:
    calls: list[int] = []
    monkeypatch.setitem(
        sys.modules,
        "torch",
        _make_fake_torch(empty_cache_calls=calls, reserved_mb=9000, alloc_mb=4000),
    )
    model = _FakeModel()
    samples = [([i], [i]) for i in range(4)]
    cfg = LoraConfig(
        epochs=1, batch_size=1, grad_accum=2, log_every=0, seed=42, empty_cache_mb=8192,
    )
    step1_lora._run_sft_loop(model, samples, cfg, pad_id=0, use_cuda=True)
    assert len(calls) >= 1


def test_native_studio_resolve_resume_and_train(tmp_path: Path, monkeypatch) -> None:
    from tools import native_studio

    src = tmp_path / "edit-49497238519"
    rescued = src / "adapter-rescued"
    rescued.mkdir(parents=True)
    (src / "train.jsonl").write_text('{"id":"a"}\n', encoding="utf-8")
    (src / "exam.jsonl").write_text('{"id":"e"}\n', encoding="utf-8")
    (rescued / "adapter_model.safetensors").write_bytes(b"lora")
    (rescued / "rescue_info.json").write_text(json.dumps({"steps": None}), encoding="utf-8")

    with pytest.raises(ValueError, match="шаг"):
        native_studio.resolve_resume(src, 10000, None)

    ckpt_dir, step = native_studio.resolve_resume(src, 10000, 7909)
    assert ckpt_dir == rescued and step == 7909

    # checkpoint/ с checkpoint.json имеет приоритет над adapter-rescued/
    ckpt = src / "checkpoint"
    ckpt.mkdir()
    (ckpt / "adapter_model.safetensors").write_bytes(b"lora2")
    (ckpt / "checkpoint.json").write_text(json.dumps({"steps": 8500}), encoding="utf-8")
    ckpt_dir2, step2 = native_studio.resolve_resume(src, 10000, None)
    assert ckpt_dir2 == ckpt and step2 == 8500

    # Завершённый запуск нельзя возобновлять
    done_src = tmp_path / "edit-done"
    done_src.mkdir()
    (done_src / "training.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="заверш"):
        native_studio.resolve_resume(done_src, 10000, 500)

    # Проверка train() с resume_from
    captured: dict[str, object] = {}

    def fake_train_lora(train_path: Path, out_dir: Path, conf: LoraConfig) -> Path:
        captured["train_path"] = train_path
        captured["conf"] = conf
        adapter = out_dir / "adapter"
        adapter.mkdir(parents=True, exist_ok=True)
        (adapter / "adapter_model.safetensors").write_bytes(b"final")
        return adapter

    fake_torch = SimpleNamespace(
        cuda=SimpleNamespace(
            is_available=lambda: True,
            reset_peak_memory_stats=lambda: None,
            max_memory_allocated=lambda: 123,
            max_memory_reserved=lambda: 456,
            get_device_name=lambda: "RTX 3060",
        )
    )
    monkeypatch.setitem(sys.modules, "torch", fake_torch)
    monkeypatch.setattr(native_studio, "lengths", lambda _p, _t: 512)
    monkeypatch.setattr(native_studio, "read_jsonl", lambda _p: [])
    monkeypatch.setattr(native_studio, "digest", lambda _r: native_studio.EXAM_SHA)
    monkeypatch.setattr(native_studio, "train_lora", fake_train_lora)

    dst = tmp_path / "edit-999999"
    native_studio.train(dst, 10000, resume_from=src, resume_step=7909)

    conf = captured["conf"]
    assert isinstance(conf, LoraConfig)
    assert conf.initial_adapter == ckpt
    assert conf.resume_step == 7909
    assert conf.save_every == 500
    assert conf.empty_cache_mb == 8192
    assert (dst / "train.jsonl").read_text(encoding="utf-8") == '{"id":"a"}\n'
    assert json.loads((dst / "training.json").read_text(encoding="utf-8")) == {
        "count": 10000,
        "exam": native_studio.EXAM_SHA,
    }
    resume_meta = json.loads((dst / "resume.json").read_text(encoding="utf-8"))
    assert resume_meta["from"] == "edit-49497238519" and resume_meta["step"] == 7909
