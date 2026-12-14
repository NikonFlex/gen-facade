"""Сравнение архитектур шага 4: компактный GPT (10,8M) против QLoRA-LLM (gf#585, gf#10).

Учит 4-bit QLoRA (`Qwen/Qwen3-4B-Instruct-2507`) на синтетических стенах шага 4 в компактном
JSON-формате и сравнивает лоб в лоб с чемпионом GPT (10,8M) на одних и тех же контрольных домах
по валидности JSON/токенов, доле домов без ошибок валидатора (`snap` + `validate`), ошибке числа
элементов (`Elem MAE`), времени генерации одного дома (`Latency, мс`) и пиковой VRAM.
"""

import argparse
import gc
import json
import math
import random
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from genfacade import config, pipeline
from genfacade.datasets.synthetic import build
from genfacade.models.step1_lora import DEFAULT_BASE_MODEL
from genfacade.schema import OPENINGS, Element, FacadeSheet, HouseSpec, Mode, SideFacade
from genfacade.snap import snap
from genfacade.train.tokens import TokenError, bare, given_sides
from genfacade.validate import errors, validate

STEP4_SYSTEM = (
    "You are an architectural facade layout generator. Given wall dimensions, floors, style, "
    "and mode in JSON, return ONLY a JSON array of facade openings: "
    '[{"c":"window"|"door"|"garage","x":float,"y":float,"w":float,"h":float,"f":int}].'
)

_CLS_BY_NAME = {c.value: c for c in OPENINGS}


@dataclass(frozen=True)
class Step4BenchRow:
    """Итоговая строка сравнения одной архитектуры шага 4."""

    model: str
    houses: int
    syntax_valid: float
    validator_pass: float
    elem_mae: float
    latency_ms: float
    peak_vram_gb: float
    disk_mb: float


def serialize_wall_input(facade: SideFacade, spec: HouseSpec, mode: Mode) -> str:
    """Сериализовать входные параметры одной стены шага 4 в компактный JSON."""
    payload: dict[str, object] = {
        "w": round(facade.side.length_m, 2),
        "h": round(spec.eaves_m, 2),
        "plinth": round(spec.plinth_m, 2),
        "floors": spec.floors,
        "style": spec.style,
        "mode": mode.value,
    }
    if mode == Mode.WITH_OPENINGS and facade.side.openings:
        payload["plan_openings"] = [
            {"k": o.kind.value, "x": round(o.x_m, 2), "w": round(o.width_m, 2)}
            for o in facade.side.openings
        ]
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def serialize_wall_target(facade: SideFacade) -> str:
    """Сериализовать проёмы стены (`OPENINGS`) в компактный JSON-массив."""
    items = [
        {
            "c": e.cls.value,
            "x": round(e.x_m, 2),
            "y": round(e.y_m, 2),
            "w": round(e.w_m, 2),
            "h": round(e.h_m, 2),
            "f": e.floor,
        }
        for e in facade.elements
        if e.cls in OPENINGS
    ]
    return json.dumps(items, ensure_ascii=False, separators=(",", ":"))


def parse_wall_json(raw: str) -> list[Element] | None:
    """Разобрать JSON-массив элементов стены от LLM в список `Element`."""
    lo, hi = raw.find("["), raw.rfind("]")
    if lo < 0 or hi <= lo:
        return None
    try:
        arr = json.loads(raw[lo : hi + 1])
    except ValueError:
        return None
    if not isinstance(arr, list):
        return None
    out: list[Element] = []
    for idx, item in enumerate(arr):
        if not isinstance(item, dict):
            return None
        cls = _CLS_BY_NAME.get(str(item.get("c") or ""))
        if cls is None:
            return None
        try:
            x = float(item["x"])
            y = float(item["y"])
            w = float(item["w"])
            h = float(item["h"])
            floor = int(item.get("f", 1))
        except (KeyError, TypeError, ValueError):
            return None
        if w <= 0.1 or h <= 0.1 or floor < 1:
            return None
        out.append(Element(id=f"e{idx}", cls=cls, x_m=x, y_m=y, w_m=w, h_m=h, floor=floor))
    return out


def build_sft_pairs(
    n_houses: int, cfg: config.Config, *, start_seed: int = 0
) -> list[tuple[str, str]]:
    """Собрать пары `(wall_input_json, wall_target_json)` по синтетическим домам."""
    pairs: list[tuple[str, str]] = []
    for i in range(n_houses):
        sheet = build.sample(start_seed + i, cfg).sheet
        mode = Mode.WITH_OPENINGS if i % 2 == 0 else Mode.BLIND
        for facade in sheet.facades:
            inp_j = serialize_wall_input(facade, sheet.spec, mode)
            pairs.append((inp_j, serialize_wall_target(facade)))
    return pairs


def format_comparison_table(rows: Sequence[Step4BenchRow]) -> str:
    """Собрать Markdown-таблицу сравнения архитектур шага 4 (gf#585, gf#10)."""
    head = (
        "| Модель шага 4 | Домов | Syntax valid | Validator 0-err "
        "| Elem MAE | Latency, мс/дом | Peak VRAM, ГБ | Вес, МБ |"
    )
    lines = [head, "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(
            f"| {r.model} | {r.houses} | {r.syntax_valid:.3f} | {r.validator_pass:.3f} "
            f"| {r.elem_mae:.2f} | {r.latency_ms:.1f} | {r.peak_vram_gb:.2f} | {r.disk_mb:.1f} |"
        )
    return "\n".join(lines)


def _load_4bit_lm(base_model: str) -> tuple[Any, Any]:
    import torch  # noqa: PLC0415
    from transformers import (  # noqa: PLC0415
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
    )

    tokenizer = AutoTokenizer.from_pretrained(base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    bnb = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
        bnb_4bit_use_double_quant=True,
    )
    model: Any = AutoModelForCausalLM.from_pretrained(
        base_model, quantization_config=bnb, device_map={"": 0}
    )
    return model, tokenizer


def _make_bench_row(
    label: str,
    n_houses: int,
    walls_valid: int,
    walls_total: int,
    houses_ok: int,
    mae_sum: float,
    lat_sum: float,
    peak_gb: float,
    disk_mb: float,
) -> Step4BenchRow:
    n_h = max(1, n_houses)
    return Step4BenchRow(
        model=label,
        houses=n_houses,
        syntax_valid=round(walls_valid / max(1, walls_total), 3),
        validator_pass=round(houses_ok / n_h, 3),
        elem_mae=round(mae_sum / max(1, walls_total), 2),
        latency_ms=round(lat_sum / n_h, 1),
        peak_vram_gb=peak_gb,
        disk_mb=round(disk_mb, 1),
    )


def model_label(base_model: str) -> str:
    """Имя базовой модели для таблицы — из `base_model`, без пути репозитория."""
    return base_model.rstrip("/").rsplit("/", 1)[-1]


def _model_weight_mb(model: Any) -> float:
    """Вес загруженной модели в МБ (десятичных): память модели, а не константа под другую."""
    footprint = getattr(model, "get_memory_footprint", None)
    if callable(footprint):
        return round(float(footprint()) / 1e6, 1)
    total = 0
    for param in model.parameters():
        numel, size = getattr(param, "numel", None), getattr(param, "element_size", None)
        if callable(numel) and callable(size):
            total += int(numel()) * int(size())
    return round(total / 1e6, 1)


def _format_prompt(tokenizer: Any, user_text: str, system: str = STEP4_SYSTEM) -> str:
    return str(
        tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user_text}],
            tokenize=False,
            add_generation_prompt=True,
        )
    )


def _encode_sft(
    pairs: Sequence[tuple[str, str]], tokenizer: Any, system: str, max_len: int
) -> list[tuple[list[int], int]]:
    encoded: list[tuple[list[int], int]] = []
    for u_txt, a_txt in pairs:
        prompt_str = _format_prompt(tokenizer, u_txt, system)
        full_str = tokenizer.apply_chat_template(
            [
                {"role": "system", "content": system},
                {"role": "user", "content": u_txt},
                {"role": "assistant", "content": a_txt},
            ],
            tokenize=False,
            add_generation_prompt=False,
        )
        prompt_ids = tokenizer.encode(prompt_str, add_special_tokens=False)
        full_ids = tokenizer.encode(full_str, add_special_tokens=False)
        if len(full_ids) <= max_len:
            encoded.append((full_ids, len(prompt_ids)))
    return encoded


def _forward_loss(model: Any, ids: list[int], p_len: int, device: Any) -> Any:
    import torch  # noqa: PLC0415

    inp = torch.tensor([ids], dtype=torch.long, device=device)
    labels = inp.clone()
    labels[0, :p_len] = -100
    return model(input_ids=inp, labels=labels).loss


def _load_eval_lm(base_model: str, adapter_dir: Path | None) -> tuple[Any, Any, Any]:
    import peft  # noqa: PLC0415
    import torch  # noqa: PLC0415

    model, tokenizer = _load_4bit_lm(base_model)
    if adapter_dir is not None:
        model = peft.PeftModel.from_pretrained(model, str(adapter_dir))
    model.eval()
    device = next(model.parameters()).device
    torch.cuda.reset_peak_memory_stats()
    return model, tokenizer, device


def _eval_sft_loss(
    model: Any, encoded_val: Sequence[tuple[list[int], int]], device: Any
) -> float:
    import torch  # noqa: PLC0415

    if not encoded_val:
        return 0.0
    model.eval()
    total = 0.0
    with torch.no_grad():
        for ids, p_len in encoded_val:
            total += float(_forward_loss(model, ids, p_len, device).item())
    model.train()
    return round(total / len(encoded_val), 4)


def _train_qlora_step4(
    pairs: Sequence[tuple[str, str]],
    adapter_out: Path,
    *,
    base_model: str,
    epochs: int,
    lr: float,
    seed: int,
    system_prompt: str = STEP4_SYSTEM,
    val_pairs: Sequence[tuple[str, str]] = (),
    max_len: int = 512,
    grad_accum: int = 8,
    grad_checkpointing: bool = False,
) -> tuple[list[dict[str, float]], float]:
    import peft  # noqa: PLC0415
    import torch  # noqa: PLC0415

    torch.manual_seed(seed)
    model, tokenizer = _load_4bit_lm(base_model)
    if grad_checkpointing:
        if hasattr(model, "config"):
            model.config.use_cache = False
        if hasattr(model, "gradient_checkpointing_enable"):
            model.gradient_checkpointing_enable()
    model = peft.prepare_model_for_kbit_training(model)
    lora_cfg = peft.LoraConfig(
        r=16,
        lora_alpha=32,
        lora_dropout=0.05,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=[
            "q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj",
        ],
    )
    model = peft.get_peft_model(model, lora_cfg)
    model.train()

    encoded = _encode_sft(pairs, tokenizer, system_prompt, max_len)
    encoded_val = _encode_sft(val_pairs, tokenizer, system_prompt, max_len)
    total_steps = max(1, (len(encoded) * epochs) // max(1, grad_accum))
    warmup = max(1, int(total_steps * 0.05))
    params = [p for p in model.parameters() if p.requires_grad]
    optim = torch.optim.AdamW(params, lr=lr)
    loss_log: list[dict[str, float]] = []
    step_idx = 0
    device = next(model.parameters()).device
    torch.cuda.reset_peak_memory_stats()

    for epoch in range(1, epochs + 1):
        rng = random.Random(seed + epoch)  # noqa: S311
        order = list(range(len(encoded)))
        rng.shuffle(order)
        total_loss = 0.0
        optim.zero_grad()
        for pos, idx in enumerate(order, 1):
            ids, p_len = encoded[idx]
            loss = _forward_loss(model, ids, p_len, device)
            (loss / grad_accum).backward()
            total_loss += float(loss.item())
            if pos % grad_accum == 0 or pos == len(order):
                step_idx += 1
                prog = (step_idx - warmup) / max(1, total_steps - warmup)
                scale = step_idx / warmup if step_idx <= warmup else 0.1 + 0.45 * (
                    1 + math.cos(math.pi * prog)
                )
                for g in optim.param_groups:
                    g["lr"] = lr * scale
                torch.nn.utils.clip_grad_norm_(params, 1.0)
                optim.step()
                optim.zero_grad()
        avg_loss = round(total_loss / max(1, len(order)), 4)
        entry: dict[str, float] = {"epoch": float(epoch), "loss": avg_loss}
        if encoded_val:
            entry["val_loss"] = _eval_sft_loss(model, encoded_val, device)
        loss_log.append(entry)
        print(f"[step4-qlora] epoch {epoch}/{epochs} {entry}", flush=True)

    peak_vram = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    adapter_out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(adapter_out))
    tokenizer.save_pretrained(str(adapter_out))
    del model, optim
    gc.collect()
    torch.cuda.empty_cache()
    return loss_log, peak_vram


def _eval_llm_step4(
    label: str,
    test_sheets: Sequence[FacadeSheet],
    cfg: config.Config,
    *,
    base_model: str,
    adapter_dir: Path | None,
) -> Step4BenchRow:
    import torch  # noqa: PLC0415

    model, tokenizer, device = _load_eval_lm(base_model, adapter_dir)

    walls_total, walls_valid, houses_ok = 0, 0, 0
    mae_sum, lat_sum = 0.0, 0.0

    for h_idx, ref_sheet in enumerate(test_sheets):
        mode = Mode.WITH_OPENINGS if h_idx % 2 == 0 else Mode.BLIND
        base = given_sides(ref_sheet, mode)
        t0 = time.perf_counter()
        new_facades: list[SideFacade] = []
        all_parsed = True
        for facade in base.facades:
            walls_total += 1
            u_txt = serialize_wall_input(facade, base.spec, mode)
            chat = _format_prompt(tokenizer, u_txt)
            inp = tokenizer(chat, return_tensors="pt").to(device)
            with torch.no_grad():
                out_ids = model.generate(**inp, max_new_tokens=256, do_sample=False)
            toks = out_ids[0][inp["input_ids"].shape[1] :]
            raw = tokenizer.decode(toks, skip_special_tokens=True)
            parsed = parse_wall_json(raw)
            ref_cnt = sum(1 for e in facade.elements if e.cls in OPENINGS)
            if parsed is not None:
                walls_valid += 1
                mae_sum += abs(len(parsed) - ref_cnt)
                new_facades.append(facade.model_copy(update={"elements": parsed}))
            else:
                all_parsed = False
                mae_sum += ref_cnt
                new_facades.append(facade.model_copy(update={"elements": []}))
        lat_sum += (time.perf_counter() - t0) * 1000.0
        if all_parsed:
            cand = base.model_copy(update={"facades": new_facades})
            snapped = snap(cand, cfg.checks)
            if not errors(validate(snapped, cfg.checks)):
                houses_ok += 1

    peak_gb = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    base_mb = _model_weight_mb(model)
    disk_mb = base_mb + (
        sum(p.stat().st_size for p in adapter_dir.rglob("*") if p.is_file()) / 1e6
        if adapter_dir
        else 0.0
    )
    del model, tokenizer
    gc.collect()
    torch.cuda.empty_cache()
    return _make_bench_row(
        label, len(test_sheets), walls_valid, walls_total, houses_ok,
        mae_sum, lat_sum, peak_gb, disk_mb,
    )


def _eval_gpt_step4(test_sheets: Sequence[FacadeSheet], cfg: config.Config) -> Step4BenchRow | None:
    import torch  # noqa: PLC0415

    model = pipeline.trained_model(cfg.models.layout)
    if model is None:
        return None
    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()
    walls_total, walls_valid, houses_ok = 0, 0, 0
    mae_sum, lat_sum = 0.0, 0.0
    for idx, sheet in enumerate(test_sheets):
        run_mode = Mode.WITH_OPENINGS if idx % 2 == 0 else Mode.BLIND
        base = bare(given_sides(sheet, run_mode))
        t0 = time.perf_counter()
        prompt = model.prompt(base, run_mode, cfg)
        try:
            answer = model.answer(prompt, base, cfg.models.layout.seed, cfg)
        except TokenError:
            answer = None
        lat_sum += (time.perf_counter() - t0) * 1000.0
        snapped = snap(answer.sheet, cfg.checks) if answer else base
        if answer:
            walls_valid += len(sheet.facades)
            houses_ok += int(not errors(validate(snapped, cfg.checks)))
        for rf, pf in zip(sheet.facades, snapped.facades, strict=True):
            walls_total += 1
            ref_cnt = sum(1 for e in rf.elements if e.cls in OPENINGS)
            pred_cnt = sum(1 for e in pf.elements if e.cls in OPENINGS)
            mae_sum += abs(pred_cnt - ref_cnt)
    peak_gb = (
        round(torch.cuda.max_memory_allocated() / 1e9, 2) if torch.cuda.is_available() else 0.0
    )
    disk_mb = round(cfg.models.layout.checkpoint.stat().st_size / 1e6, 1)
    return _make_bench_row(
        "GPT-10.8M (наш)", len(test_sheets), walls_valid, walls_total, houses_ok,
        mae_sum, lat_sum, peak_gb, disk_mb,
    )


def run_benchmark(
    out_dir: Path,
    *,
    train_houses: int = 600,
    test_houses: int = 20,
    epochs: int = 2,
    lr: float = 2e-4,
    base_model: str = DEFAULT_BASE_MODEL,
) -> int:
    cfg = config.load()
    out_dir.mkdir(parents=True, exist_ok=True)
    pairs = build_sft_pairs(train_houses, cfg, start_seed=0)
    adapter_dir = out_dir / "adapter"
    loss_log, _ = _train_qlora_step4(
        pairs, adapter_dir, base_model=base_model, epochs=epochs, lr=lr, seed=42
    )
    (out_dir / "loss.json").write_text(json.dumps(loss_log, indent=2), encoding="utf-8")

    test_sheets = [build.sample(10000 + i, cfg).sheet for i in range(test_houses)]
    rows: list[Step4BenchRow] = []
    gpt_row = _eval_gpt_step4(test_sheets, cfg)
    if gpt_row is not None:
        rows.append(gpt_row)
    name = model_label(base_model)
    rows.append(
        _eval_llm_step4(
            f"{name} (zero-shot)", test_sheets, cfg, base_model=base_model, adapter_dir=None
        )
    )
    rows.append(
        _eval_llm_step4(
            f"{name} (QLoRA)", test_sheets, cfg, base_model=base_model, adapter_dir=adapter_dir
        )
    )

    md = format_comparison_table(rows)
    (out_dir / "step4_arch_comparison.md").write_text(md + "\n", encoding="utf-8")
    payload = json.dumps([r.__dict__ for r in rows], ensure_ascii=False, indent=2)
    (out_dir / "step4_arch_comparison.json").write_text(payload, encoding="utf-8")
    print(md, flush=True)
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Сравнение GPT 10,8M и QLoRA-LLM на шаге 4.")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--train-houses", type=int, default=600)
    parser.add_argument("--test-houses", type=int, default=20)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--base-model", type=str, default=DEFAULT_BASE_MODEL)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    opts = _build_parser().parse_args(argv)
    return run_benchmark(
        opts.out,
        train_houses=opts.train_houses,
        test_houses=opts.test_houses,
        epochs=opts.epochs,
        base_model=opts.base_model,
    )


if __name__ == "__main__":
    raise SystemExit(main())
