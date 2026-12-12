"""Обучение QLoRA-адаптера шага 1 (`Qwen/Qwen3-4B-Instruct-2507`) и CLI оценки (gf#575).

CPU-часть (`LoraConfig`, `build_training_text`, `split_prompt_and_target`, `load_training_examples`)
работает без `torch`/`transformers`/`peft`. GPU-обучение (`train_lora`) импортирует зависимости
лениво, использует 4-bit NF4 квантование (`bitsandbytes`) + PEFT LoRA, маскирует loss на части
промпта и сохраняет адаптер в `<out>/adapter`, историю потерь в `<out>/loss.json`, а при передаче
`--eval-test` сразу снимает таблицу `stub` / `zero_shot` / `qlora` в `<out>/summary.md`.
"""

import argparse
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass, replace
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


@dataclass(frozen=True)
class LoraConfig:
    """Гиперпараметры QLoRA-обучения шага 1 на RTX 3060 12 ГБ."""

    base_model: str = DEFAULT_BASE_MODEL
    r: int = 16
    lora_alpha: int = 32
    lora_dropout: float = 0.05
    epochs: int = 3
    batch_size: int = 2
    grad_accum: int = 8
    lr: float = 2e-4
    max_seq_len: int = 1024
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

    bnb_cfg = transformers.BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_use_double_quant=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.bfloat16,
    )
    model = transformers.AutoModelForCausalLM.from_pretrained(
        conf.base_model,
        quantization_config=bnb_cfg,
        device_map="auto",
    )
    model = peft.prepare_model_for_kbit_training(model)
    peft_cfg = peft.LoraConfig(
        r=conf.r,
        lora_alpha=conf.lora_alpha,
        lora_dropout=conf.lora_dropout,
        target_modules=list(conf.target_modules),
        bias="none",
        task_type="CAUSAL_LM",
    )
    model = peft.get_peft_model(model, peft_cfg)
    encoded = [_encode_sample(ex, tokenizer, conf.max_seq_len) for ex in examples]
    history = _run_sft_loop(model, encoded, conf, tokenizer.pad_token_id)

    adapter_dir = out_dir / "adapter"
    model.save_pretrained(adapter_dir)
    tokenizer.save_pretrained(adapter_dir)
    (out_dir / "loss.json").write_text(
        json.dumps(history, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return adapter_dir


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


def _run_sft_loop(
    model: Any,
    samples: list[tuple[list[int], list[int]]],
    cfg: LoraConfig,
    pad_id: int,
) -> list[dict[str, object]]:
    import torch  # noqa: PLC0415

    optimizer = torch.optim.AdamW(
        (p for p in model.parameters() if p.requires_grad),
        lr=cfg.lr,
    )
    device = next(model.parameters()).device
    model.train()
    history: list[dict[str, object]] = []
    for epoch in range(1, cfg.epochs + 1):
        loss_sum = 0.0
        steps = 0
        optimizer.zero_grad()
        for start in range(0, len(samples), cfg.batch_size):
            batch = samples[start:start + cfg.batch_size]
            ids_t, mask_t, labels_t = _collate_batch(batch, pad_id, device)
            out = model(input_ids=ids_t, attention_mask=mask_t, labels=labels_t)
            (out.loss / cfg.grad_accum).backward()
            loss_sum += float(out.loss.detach().cpu())
            steps += 1
            if steps % cfg.grad_accum == 0 or start + cfg.batch_size >= len(samples):
                optimizer.step()
                optimizer.zero_grad()
        history.append({"epoch": epoch, "loss": round(loss_sum / max(steps, 1), 4)})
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
    def _run(rec: CorpusRecord) -> tuple[str, float]:
        started = time.perf_counter()
        raw = predictor.generate_raw(rec.prompt, rec.state)
        return raw, (time.perf_counter() - started) * 1000.0

    row = evaluate_predictor(name, records, _run)
    mt_score = evaluate_multi_turn(
        base_sheet,
        chains,
        lambda prompt, state: predictor.generate_raw(prompt, state),
        app_cfg,
    )
    return replace(row, multi_turn=mt_score)


def build_arg_parser() -> argparse.ArgumentParser:
    """Парсер аргументов CLI обучения и оценки QLoRA шага 1."""
    parser = argparse.ArgumentParser(description="Обучение QLoRA шага 1 (Qwen3-4B-Instruct-2507)")
    parser.add_argument("--train", type=Path, required=True, help="Путь к train.jsonl")
    parser.add_argument("--out", type=Path, required=True, help="Папка для адаптера и отчётов")
    parser.add_argument("--base-model", default=DEFAULT_BASE_MODEL)
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--batch-size", type=int, default=2)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--max-seq-len", type=int, default=1024)
    parser.add_argument("--eval-test", "--test", dest="eval_test", type=Path, default=None)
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
    adapter_dir = train_lora(args.train, args.out, cfg)
    if args.eval_test is not None:
        table = evaluate_suite(args.eval_test, adapter_dir, cfg.base_model, args.out)
        print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
