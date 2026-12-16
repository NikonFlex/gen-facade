"""Обучение QLoRA-адаптера шага 1 (`Qwen/Qwen3-4B-Instruct-2507`) и CLI оценки (gf#575).

CPU-часть (`LoraConfig`, `build_training_text`, `split_prompt_and_target`, `load_training_examples`)
работает без `torch`/`transformers`/`peft`. GPU-обучение (`train_lora`) импортирует зависимости
лениво, использует 4-bit NF4 квантование (`bitsandbytes`) + PEFT LoRA, маскирует loss на части
промпта и сохраняет адаптер в `<out>/adapter`, историю потерь в `<out>/loss.json`, а при передаче
`--eval-test` сразу снимает таблицу `stub` / `zero_shot` / `qlora` в `<out>/summary.md`.
"""

import argparse
import contextlib
import gc
import json
import math
import os
import random
import shutil
import signal
import threading
import time
from collections.abc import Generator, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from genfacade import config, edit
from genfacade.datasets.synthetic import build
from genfacade.metrics.step1_eval import (
    EvalRow,
    MultiTurnChain,
    default_multi_turn_chains,
    evaluate_multi_turn,
    evaluate_predictor,
    format_markdown_table,
)
from genfacade.models.step1_lora import DEFAULT_BASE_MODEL, Step1Predictor
from genfacade.schema import FacadeSheet
from genfacade.train.step1_corpus import CorpusRecord, read_jsonl

IM_START = "<|im_start|>"
IM_END = "<|im_end|>"


class TrainStatus(StrEnum):
    """Статус цикла обучения QLoRA для `progress.json`."""

    RUNNING = "running"
    INTERRUPTED = "interrupted"
    COMPLETED = "completed"


@dataclass(frozen=True)
class LoraConfig:
    """Гиперпараметры QLoRA-обучения шага 1 на RTX 3060 12 ГБ."""

    base_model: str = DEFAULT_BASE_MODEL
    initial_adapter: Path | None = None
    r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    epochs: int = 3
    batch_size: int = 1
    grad_accum: int = 16
    lr: float = 2e-4
    max_seq_len: int = 1024
    log_every: int = 400
    save_every: int = 0
    resume_step: int = 0
    empty_cache_mb: int = 8192
    seed: int = 42
    target_modules: tuple[str, ...] = (
        "q_proj",
        "k_proj",
        "v_proj",
        "o_proj",
        "gate_proj",
        "up_proj",
        "down_proj",
    )


def build_training_text(example: dict[str, object]) -> str:
    """Форматировать `messages` из JSONL в чистый ChatML-текст (работает без `transformers`)."""
    messages = _extract_messages(example)
    chunks = [f"{IM_START}{msg['role']}\n{msg['content']}{IM_END}" for msg in messages]
    return "\n".join(chunks) + "\n"


def split_prompt_and_target(example: dict[str, object]) -> tuple[str, str]:
    """Разделить пример на префикс промпта (до ответа ассистента) и целевой текст ответа."""
    messages = _extract_messages(example)
    if messages[-1]["role"] != "assistant":
        raise ValueError("Последнее сообщение примера должно иметь role='assistant'")
    prefix_chunks = [f"{IM_START}{msg['role']}\n{msg['content']}{IM_END}" for msg in messages[:-1]]
    prompt_text = "\n".join(prefix_chunks) + f"\n{IM_START}assistant\n"
    target_text = f"{messages[-1]['content']}{IM_END}\n"
    return prompt_text, target_text


def load_training_examples(path: Path) -> list[dict[str, object]]:
    """Прочитать обучающие chat-примеры из UTF-8 JSONL."""
    examples: list[dict[str, object]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line:
            examples.append(json.loads(line))
    if not examples:
        raise ValueError(f"Обучающий файл пуст: {path}")
    return examples


def _extract_messages(example: dict[str, object]) -> list[dict[str, str]]:
    raw = example.get("messages")
    if not isinstance(raw, list) or not raw:
        raise ValueError("В примере отсутствует непустой список messages")
    result: list[dict[str, str]] = []
    for item in raw:
        if not isinstance(item, dict) or "role" not in item or "content" not in item:
            raise ValueError("Каждое сообщение должно содержать поля role и content")
        result.append({"role": str(item["role"]), "content": str(item["content"])})
    return result


def train_lora(
    train_path: Path,
    out_dir: Path,
    cfg: LoraConfig | None = None,
) -> Path:
    """Обучить 4-bit NF4 QLoRA-адаптер на `train.jsonl` и сохранить в `out_dir / 'adapter'`."""
    import peft  # noqa: PLC0415
    import torch  # noqa: PLC0415
    import transformers  # noqa: PLC0415

    conf = cfg or LoraConfig()
    examples = load_training_examples(train_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    tokenizer = transformers.AutoTokenizer.from_pretrained(conf.base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    use_cuda = bool(getattr(torch, "cuda", None) and torch.cuda.is_available())
    if use_cuda:
        torch.backends.cuda.matmul.allow_tf32 = True
        torch.backends.cudnn.allow_tf32 = True

    bnb_cfg = transformers.BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = transformers.AutoModelForCausalLM.from_pretrained(
        conf.base_model,
        quantization_config=bnb_cfg,
        device_map={"": 0} if use_cuda else "auto",
    )
    model = peft.prepare_model_for_kbit_training(
        model, gradient_checkpointing_kwargs={"use_reentrant": False},
    )
    if getattr(model, "config", None) is not None:
        model.config.use_cache = False
    peft_cfg = peft.LoraConfig(
        r=conf.r,
        lora_alpha=conf.lora_alpha,
        lora_dropout=conf.lora_dropout,
        target_modules=list(conf.target_modules),
        bias="none",
        task_type="CAUSAL_LM",
    )
    if conf.initial_adapter is None:
        model = peft.get_peft_model(model, peft_cfg)
    else:
        model = peft.PeftModel.from_pretrained(model, str(conf.initial_adapter), is_trainable=True)
        model.enable_input_require_grads()
        model.print_trainable_parameters()
    encoded = [_encode_sample(ex, tokenizer, conf.max_seq_len) for ex in examples]
    adapter_dir = out_dir / "adapter"
    history = _run_sft_loop(
        model, encoded, conf, tokenizer.pad_token_id,
        use_cuda=use_cuda, save_dir=adapter_dir, tokenizer=tokenizer, out_dir=out_dir,
    )
    if not history:
        _save_checkpoint(model, tokenizer, adapter_dir, out_dir, history)
    del model
    gc.collect()
    if use_cuda:
        torch.cuda.empty_cache()
    return adapter_dir


def _write_json_atomic(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        fh.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(tmp, path)


def _append_log_line(out_dir: Path | None, line: str) -> None:
    if out_dir is None:
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "train.log").open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _save_intermediate(
    model: Any,
    tokenizer: Any,
    out_dir: Path,
    meta: dict[str, object],
) -> None:
    tmp = out_dir / "checkpoint.tmp"
    prev = out_dir / "checkpoint.prev"
    target = out_dir / "checkpoint"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(tmp)
    if tokenizer is not None:
        tokenizer.save_pretrained(tmp)
    _write_json_atomic(tmp / "checkpoint.json", meta)
    shutil.rmtree(prev, ignore_errors=True)
    if target.exists():
        target.rename(prev)
    tmp.rename(target)
    shutil.rmtree(prev, ignore_errors=True)


def _cuda_vram_mb(torch_mod: Any, use_cuda: bool) -> tuple[int, int]:
    if not use_cuda:
        return 0, 0
    alloc = int(torch_mod.cuda.memory_allocated()) // (1024 * 1024)
    res_fn = getattr(torch_mod.cuda, "memory_reserved", None)
    reserved = int(res_fn()) // (1024 * 1024) if callable(res_fn) else 0
    return alloc, reserved


def _maybe_empty_cache(torch_mod: Any, use_cuda: bool, limit_mb: int) -> None:
    if not use_cuda or limit_mb <= 0:
        return
    res_fn = getattr(torch_mod.cuda, "memory_reserved", None)
    if callable(res_fn) and int(res_fn()) >= limit_mb * 1024 * 1024:
        torch_mod.cuda.empty_cache()


@contextlib.contextmanager
def _stop_signal_guard(enabled: bool) -> Generator[list[bool]]:
    flag = [False]
    if not enabled or threading.current_thread() is not threading.main_thread():
        yield flag
        return
    prev = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}

    def _handle(_signum: int, _frame: Any) -> None:
        flag[0] = True

    for sig in prev:
        signal.signal(sig, _handle)
    try:
        yield flag
    finally:
        for sig, handler in prev.items():
            signal.signal(sig, handler)


@dataclass
class _LoopTracker:
    out_dir: Path | None
    tokenizer: Any
    total_samples: int
    epochs: int
    started: float
    last_ckpt_step: int = 0

    def write_progress(
        self,
        status: TrainStatus,
        epoch: int,
        sample_idx: int,
        steps_done: int,
        loss_sum: float,
        vram: tuple[int, int],
    ) -> None:
        if self.out_dir is None:
            return
        elapsed = time.perf_counter() - self.started
        sec_per = elapsed / max(steps_done, 1)
        remaining = max(0, self.total_samples - sample_idx)
        payload: dict[str, object] = {
            "status": str(status),
            "epoch": epoch,
            "epochs": self.epochs,
            "steps": sample_idx,
            "total": self.total_samples,
            "loss": round(loss_sum / max(steps_done, 1), 4),
            "elapsed_sec": round(elapsed, 1),
            "sec_per_sample": round(sec_per, 2),
            "eta_sec": round(remaining * sec_per),
            "vram_alloc_mb": vram[0],
            "vram_reserved_mb": vram[1],
            "last_checkpoint_step": self.last_ckpt_step,
            "updated_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        _write_json_atomic(self.out_dir / "progress.json", payload)

    def log_step(
        self,
        epoch: int,
        sample_idx: int,
        steps_done: int,
        loss_sum: float,
        vram: tuple[int, int],
    ) -> None:
        elapsed = time.perf_counter() - self.started
        vram_s = f" vram={vram[0]}/{vram[1]}MB" if vram[0] or vram[1] else ""
        line = (
            f"[step1] epoch {epoch}/{self.epochs} · {sample_idx}/{self.total_samples}"
            f" · loss={loss_sum / steps_done:.4f} · {elapsed:.0f}s{vram_s}"
        )
        print(line, flush=True)
        _append_log_line(self.out_dir, line)
        self.write_progress(
            TrainStatus.RUNNING, epoch, sample_idx, steps_done, loss_sum, vram,
        )

    def save_ckpt(self, model: Any, epoch: int, sample_idx: int, loss_avg: float) -> None:
        if self.out_dir is None:
            return
        meta: dict[str, object] = {
            "epoch": epoch,
            "steps": sample_idx,
            "total": self.total_samples,
            "loss": round(loss_avg, 4),
            "saved_utc": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        _save_intermediate(model, self.tokenizer, self.out_dir, meta)
        self.last_ckpt_step = sample_idx
        line = (
            f"[step1] checkpoint saved at {sample_idx}/{self.total_samples}"
            f" (loss={meta['loss']})"
        )
        print(line, flush=True)
        _append_log_line(self.out_dir, line)


def _save_checkpoint(
    model: Any,
    tokenizer: Any,
    adapter_dir: Path,
    out_dir: Path,
    history: list[dict[str, object]],
) -> None:
    model.save_pretrained(adapter_dir)
    if tokenizer is not None:
        tokenizer.save_pretrained(adapter_dir)
    (out_dir / "loss.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _encode_sample(
    example: dict[str, object],
    tokenizer: Any,
    max_seq_len: int,
) -> tuple[list[int], list[int]]:
    prompt_text, target_text = split_prompt_and_target(example)
    prompt_ids: list[int] = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
    target_ids: list[int] = tokenizer(target_text, add_special_tokens=False)["input_ids"]
    input_ids = (prompt_ids + target_ids)[:max_seq_len]
    masked_len = min(len(prompt_ids), len(input_ids))
    labels = [-100] * masked_len + input_ids[masked_len:]
    return input_ids, labels


def _make_optimizer(model: Any, lr: float, use_cuda: bool) -> Any:
    """8-bit PagedAdamW на CUDA (экономит ~1.5 ГБ VRAM на RTX 3060), иначе стандартный AdamW."""
    import torch  # noqa: PLC0415

    params = [p for p in model.parameters() if p.requires_grad]
    if use_cuda:
        try:
            import bitsandbytes  # noqa: PLC0415

            return bitsandbytes.optim.PagedAdamW8bit(params, lr=lr)
        except (ImportError, AttributeError):
            pass
    return torch.optim.AdamW(params, lr=lr)


def _cosine_lr_factor(step: int, total_steps: int, warmup_frac: float = 0.05) -> float:
    """Линейный разогрев (5 %) и косинусное затухание LR до 10 % от базового."""
    if total_steps <= 1:
        return 1.0
    warmup = max(1, int(total_steps * warmup_frac))
    if step < warmup:
        return (step + 1) / warmup
    progress = min(1.0, (step - warmup) / max(1, total_steps - warmup))
    return 0.1 + 0.9 * 0.5 * (1.0 + math.cos(math.pi * progress))


def _step_optimizer(
    optimizer: Any,
    params: list[Any],
    lr: float,
    opt_step: int,
    total_opt_steps: int,
    torch_mod: Any,
) -> None:
    scale = _cosine_lr_factor(opt_step, total_opt_steps)
    for group in getattr(optimizer, "param_groups", ()):
        group["lr"] = lr * scale
    nn_utils = getattr(getattr(torch_mod, "nn", None), "utils", None)
    if nn_utils is not None and params:
        nn_utils.clip_grad_norm_(params, 1.0)
    optimizer.step()
    optimizer.zero_grad()


def _train_batch(
    model: Any,
    batch: list[tuple[list[int], list[int]]],
    pad_id: int,
    device: Any,
    cfg: LoraConfig,
    use_cuda: bool,
    torch_mod: Any,
) -> float:
    ids_t, mask_t, labels_t = _collate_batch(batch, pad_id, device)
    amp = (
        torch_mod.amp.autocast("cuda", dtype=torch_mod.bfloat16)
        if use_cuda
        else contextlib.nullcontext()
    )
    with amp:
        out = model(input_ids=ids_t, attention_mask=mask_t, labels=labels_t)
        loss = out.loss / cfg.grad_accum
    loss.backward()
    val = float(out.loss.detach().cpu())
    del out, loss, ids_t, mask_t, labels_t
    _maybe_empty_cache(torch_mod, use_cuda, cfg.empty_cache_mb)
    return val


def _run_sft_loop(
    model: Any,
    samples: list[tuple[list[int], list[int]]],
    cfg: LoraConfig,
    pad_id: int,
    *,
    use_cuda: bool = False,
    save_dir: Path | None = None,
    tokenizer: Any = None,
    out_dir: Path | None = None,
) -> list[dict[str, object]]:
    import torch  # noqa: PLC0415

    optimizer = _make_optimizer(model, cfg.lr, use_cuda)
    params = [p for p in model.parameters() if getattr(p, "requires_grad", False)]
    device = next(model.parameters()).device
    model.train()
    history: list[dict[str, object]] = []
    started = time.perf_counter()
    tracker = _LoopTracker(out_dir, tokenizer, len(samples), cfg.epochs, started)
    batches_per_epoch = max(1, math.ceil(len(samples) / cfg.batch_size))
    total_opt_steps = max(1, cfg.epochs * math.ceil(batches_per_epoch / cfg.grad_accum))
    opt_step = 0
    with _stop_signal_guard(out_dir is not None) as stop_flag:
        for epoch in range(1, cfg.epochs + 1):
            epoch_samples = list(samples)
            random.Random(cfg.seed + epoch).shuffle(epoch_samples)  # noqa: S311
            start_offset = cfg.resume_step if epoch == 1 and cfg.resume_step > 0 else 0
            if start_offset >= len(epoch_samples):
                continue
            if epoch == 1 and start_offset > 0:
                opt_step = start_offset // (cfg.batch_size * cfg.grad_accum)
            loss_sum = 0.0
            steps = 0
            sample_idx = start_offset
            optimizer.zero_grad()
            for start in range(start_offset, len(epoch_samples), cfg.batch_size):
                prev_idx = sample_idx
                batch = epoch_samples[start:start + cfg.batch_size]
                loss_sum += _train_batch(model, batch, pad_id, device, cfg, use_cuda, torch)
                steps += 1
                sample_idx = start + len(batch)
                if steps % cfg.grad_accum == 0 or sample_idx >= len(epoch_samples):
                    _step_optimizer(optimizer, params, cfg.lr, opt_step, total_opt_steps, torch)
                    opt_step += 1
                vram = _cuda_vram_mb(torch, use_cuda)
                if cfg.log_every > 0 and steps % cfg.log_every == 0:
                    tracker.log_step(epoch, sample_idx, steps, loss_sum, vram)
                crossed = cfg.save_every > 0 and (
                    sample_idx // cfg.save_every > prev_idx // cfg.save_every
                )
                if crossed:
                    tracker.save_ckpt(model, epoch, sample_idx, loss_sum / steps)
                    tracker.write_progress(
                        TrainStatus.RUNNING, epoch, sample_idx, steps, loss_sum, vram,
                    )
                if stop_flag[0]:
                    tracker.save_ckpt(model, epoch, sample_idx, loss_sum / steps)
                    tracker.write_progress(
                        TrainStatus.INTERRUPTED, epoch, sample_idx, steps, loss_sum, vram,
                    )
                    msg = f"[step1] interrupted at {sample_idx}/{len(epoch_samples)}"
                    print(msg, flush=True)
                    _append_log_line(out_dir, msg)
                    raise KeyboardInterrupt(msg)
            epoch_rec: dict[str, object] = {
                "epoch": epoch,
                "loss": round(loss_sum / max(steps, 1), 4),
            }
            history.append(epoch_rec)
            done_line = (
                f"[step1] epoch {epoch}/{cfg.epochs} done: loss={epoch_rec['loss']}"
                f" ({time.perf_counter() - started:.0f}s)"
            )
            print(done_line, flush=True)
            _append_log_line(out_dir, done_line)
            if save_dir is not None and out_dir is not None:
                _save_checkpoint(model, tokenizer, save_dir, out_dir, history)
            tracker.write_progress(
                TrainStatus.COMPLETED if epoch == cfg.epochs else TrainStatus.RUNNING,
                epoch,
                sample_idx,
                steps,
                loss_sum,
                _cuda_vram_mb(torch, use_cuda),
            )
    del optimizer
    return history


def _collate_batch(
    batch: list[tuple[list[int], list[int]]],
    pad_id: int,
    device: Any,
) -> tuple[Any, Any, Any]:
    import torch  # noqa: PLC0415

    max_len = max(len(ids) for ids, _ in batch)
    ids_rows: list[list[int]] = []
    mask_rows: list[list[int]] = []
    label_rows: list[list[int]] = []
    for ids, labels in batch:
        pad_n = max_len - len(ids)
        ids_rows.append(ids + [pad_id] * pad_n)
        mask_rows.append([1] * len(ids) + [0] * pad_n)
        label_rows.append(labels + [-100] * pad_n)
    return (
        torch.tensor(ids_rows, dtype=torch.long, device=device),
        torch.tensor(mask_rows, dtype=torch.long, device=device),
        torch.tensor(label_rows, dtype=torch.long, device=device),
    )


def evaluate_suite(
    test_path: Path,
    adapter_dir: Path,
    base_model: str,
    out_dir: Path,
) -> str:
    """Оценить `stub`, `zero_shot` и `qlora` на `test.jsonl` и сохранить `summary.md`."""
    records = read_jsonl(test_path)
    app_cfg = config.load()
    base_sheet = build.sample(0, app_cfg).sheet
    chains = default_multi_turn_chains()

    stub_row = evaluate_predictor("stub", records, lambda rec: _timed_stub(rec, app_cfg))
    stub_mt = evaluate_multi_turn(
        base_sheet,
        chains,
        lambda prompt, state: edit.stub_edit(prompt, state, app_cfg),
        app_cfg,
    )
    rows: list[EvalRow] = [
        replace(stub_row, multi_turn=stub_mt),
        _eval_predictor_raw(
            "zero_shot",
            records,
            Step1Predictor(None, base_model=base_model),
            base_sheet,
            chains,
            app_cfg,
        ),
        _eval_predictor_raw(
            "qlora",
            records,
            Step1Predictor(adapter_dir, base_model=base_model),
            base_sheet,
            chains,
            app_cfg,
        ),
    ]
    markdown = format_markdown_table(rows)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.md").write_text(markdown + "\n", encoding="utf-8")
    return markdown


def _timed_stub(rec: CorpusRecord, app_cfg: Any) -> tuple[Any, float]:
    started = time.perf_counter()
    resp = edit.stub_edit(rec.prompt, rec.state or {}, app_cfg)
    return resp, (time.perf_counter() - started) * 1000.0


def _eval_predictor_raw(
    name: str,
    records: Sequence[CorpusRecord],
    predictor: Step1Predictor,
    base_sheet: FacadeSheet,
    chains: Sequence[MultiTurnChain],
    app_cfg: config.Config,
) -> EvalRow:
    started_all = time.perf_counter()
    try:
        items = [(rec.prompt, rec.state) for rec in records]
        can_batch = (
            isinstance(predictor, Step1Predictor)
            and getattr(type(predictor), "generate_raw", None) is Step1Predictor.generate_raw
            and getattr(predictor, "_model", None) is None
        )
        cached: list[tuple[str, float]] | None = None
        if can_batch:
            try:
                cached = predictor.generate_batch(items, batch_size=8)
            except ImportError:
                cached = None
        if cached is not None:
            idx = 0

            def _run(rec: CorpusRecord) -> tuple[str, float]:
                nonlocal idx
                res = cached[idx]
                idx += 1
                return res
        else:
            done = 0

            def _run(rec: CorpusRecord) -> tuple[str, float]:
                nonlocal done
                started = time.perf_counter()
                raw = predictor.generate_raw(rec.prompt, rec.state)
                done += 1
                if done % 50 == 0 or done == len(records):
                    dt = time.perf_counter() - started_all
                    print(f"[step1-eval] {name}: {done}/{len(records)} ({dt:.0f}s)", flush=True)
                return raw, (time.perf_counter() - started) * 1000.0

        row = evaluate_predictor(name, records, _run)
        dt_eval = time.perf_counter() - started_all
        print(f"[step1-eval] {name}: {len(records)}/{len(records)} ({dt_eval:.0f}s)", flush=True)
        mt_score = evaluate_multi_turn(
            base_sheet,
            chains,
            lambda prompt, state: predictor.generate_raw(prompt, state),
            app_cfg,
        )
        dt = time.perf_counter() - started_all
        print(f"[step1-eval] {name} done in {dt:.0f}s (mt={mt_score:.3f})", flush=True)
        return replace(row, multi_turn=mt_score)
    finally:
        predictor.unload()


def build_arg_parser() -> argparse.ArgumentParser:
    """Парсер аргументов CLI обучения и оценки QLoRA шага 1."""
    parser = argparse.ArgumentParser(description="Обучение QLoRA шага 1 (Qwen3-4B-Instruct-2507)")
    parser.add_argument("--train", type=Path, default=None, help="Путь к train.jsonl")
    parser.add_argument("--eval-only", type=Path, default=None, help="Готовая папка adapter/")
    parser.add_argument("--out", type=Path, required=True, help="Папка для адаптера и отчётов")
    parser.add_argument("--base-model", default=DEFAULT_BASE_MODEL)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=16)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--max-seq-len", type=int, default=1024)
    parser.add_argument("--eval-test", "--test", dest="eval_test", type=Path, default=None)
    parser.add_argument("--eval-manual", type=Path, help="Ручная выборка для отдельной сводки")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Точка входа CLI: обучить адаптер и при `--eval-test` снять сводку 3 строк."""
    args = build_arg_parser().parse_args(argv)
    cfg = LoraConfig(
        base_model=args.base_model,
        r=args.r,
        lora_alpha=args.lora_alpha,
        epochs=args.epochs,
        batch_size=args.batch_size,
        grad_accum=args.grad_accum,
        lr=args.lr,
        max_seq_len=args.max_seq_len,
    )
    if args.eval_only is not None:
        adapter_dir = args.eval_only
        if not adapter_dir.is_dir():
            raise FileNotFoundError(f"Нет адаптера {adapter_dir}")
    else:
        if args.train is None:
            raise SystemExit("Нужен --train или --eval-only")
        adapter_dir = train_lora(args.train, args.out, cfg)
    if args.eval_test is not None:
        table = evaluate_suite(args.eval_test, adapter_dir, cfg.base_model, args.out)
        print(table)
    if args.eval_manual is not None:
        print(evaluate_suite(args.eval_manual, adapter_dir, cfg.base_model, args.out / "manual"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
