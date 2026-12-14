"""Честный полнодомный бенчмарк шага 4: компактный GPT (10,8M) против QLoRA-LLM (gf#585, gf#10).

Учит 4-bit QLoRA (`Qwen/Qwen3-4B-Instruct-2507`) на том же самом полнодомном представлении
`tokens.condition` → `tokens.answer` (все стены дома сразу, оба режима `with_openings` и `blind`,
все классы элементов, отделка, цоколь, карниз, пояса, синтетика + `manual/train`), логирует
`loss` и `val_loss`, декодирует через `tokens.decode` + `snap` + `validate` (с retry) и выгружает
листы 64 реальных домов `manual/test` в формате `genfacade realtest --sheets qlora=<dir>`.
"""

from __future__ import annotations

import argparse
import gc
import json
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from genfacade import config, parts
from genfacade.datasets.synthetic import build
from genfacade.metrics import calibrate
from genfacade.models.step1_lora import DEFAULT_BASE_MODEL
from genfacade.schema import FacadeSheet, Mode, Refusal, Source, Split, refusal_record
from genfacade.snap import snap
from genfacade.train import tokens
from genfacade.train.step4_qlora import _format_prompt, _load_eval_lm, _train_qlora_step4
from genfacade.train.tokens import TokenError
from genfacade.validate import errors, validate

DEFAULT_MAX_LEN = 4096
DEFAULT_MAX_NEW_TOKENS = 3072

FULL_HOUSE_SYSTEM = (
    "You are a structural architectural facade layout generator. Given a house token sequence "
    "ending with <answer>, output ONLY the continuation tokens (<types> ... <wall> ... <end>) "
    "in the exact GenFacade token vocabulary."
)


@dataclass(frozen=True)
class FullHouseEvalStats:
    """Сводка генерации QLoRA на реальном тесте по одному режиму."""

    mode: str
    houses: int
    decoded_ok: int
    validator_ok: int
    avg_attempts: float
    avg_latency_ms: float
    peak_vram_gb: float


def serialize_house_pair(sheet: FacadeSheet, mode: Mode, cfg: config.Config) -> tuple[str, str]:
    """Сериализовать весь дом целиком в пару `(condition_str, answer_str)` через `tokens.py`."""
    cond = " ".join(tokens.condition(sheet, mode, cfg))
    ans = " ".join(tokens.answer(sheet, mode, cfg))
    return cond, ans


def decode_house_answer(
    raw_text: str, bare_sheet: FacadeSheet, mode: Mode, cfg: config.Config
) -> FacadeSheet | None:
    """Разобрать сгенерированный LLM хвост `<types> ... <end>` в `FacadeSheet`."""
    cleaned = raw_text.strip()
    if not cleaned:
        return None
    parts = cleaned.split()
    if tokens.Mark.ANSWER in parts:
        parts = parts[parts.index(tokens.Mark.ANSWER) :]
    else:
        parts = [tokens.Mark.ANSWER, *parts]
    if tokens.Mark.END in parts:
        parts = parts[: parts.index(tokens.Mark.END) + 1]
    else:
        parts.append(tokens.Mark.END)
    try:
        return tokens.decode(parts, bare_sheet, cfg)
    except Exception:  # noqa: BLE001
        return None


def _units(sheet: FacadeSheet) -> list[FacadeSheet]:
    """Дом или его части одной этажности: ступенчатый дом пишется по частям (parts.split)."""
    return list(parts.split(sheet).values()) if parts.stepped(sheet) else [sheet]


def _house_pairs(sheet: FacadeSheet, mode: Mode, cfg: config.Config) -> list[tuple[str, str]]:
    """Пары дома; стену длиннее сетки токенов (TokenError) пропускаем, а не роняем корпус."""
    out: list[tuple[str, str]] = []
    for unit in _units(sheet):
        try:
            out.append(serialize_house_pair(unit, mode, cfg))
        except TokenError:
            continue
    return out


def build_house_sft_pairs(
    n_synthetic: int,
    cfg: config.Config,
    *,
    include_real: bool = True,
    real_repeat: int = 3,
    start_seed: int = 0,
) -> list[tuple[str, str]]:
    """Собрать полнодомные пары `(condition, answer)` из синтетики и `manual/train`."""
    modes = (Mode.WITH_OPENINGS, Mode.BLIND)
    pairs: list[tuple[str, str]] = []
    for i in range(n_synthetic):
        pairs.extend(_house_pairs(build.sample(start_seed + i, cfg).sheet, modes[i % 2], cfg))
    if include_real:
        try:
            real_train = calibrate.houses(Source.MANUAL, Split.TRAIN, 0, cfg)
        except Exception:  # noqa: BLE001
            real_train = {}
        for _ in range(max(1, real_repeat)):
            for sheet in real_train.values():
                for mode in Mode:
                    pairs.extend(_house_pairs(sheet, mode, cfg))
    return pairs


def _bare_copy(sheet: FacadeSheet) -> FacadeSheet:
    return sheet.model_copy(
        update={
            "facades": [
                f.model_copy(update={"elements": [], "zones": []}) for f in sheet.facades
            ]
        }
    )


class GenerationBudget(NamedTuple):
    """Бюджет попыток и длины ответа генерации дома."""

    retries: int
    max_new_tokens: int


@dataclass(frozen=True)
class HouseGenerator:
    """Загруженная QLoRA-модель, токенизатор, настройки, устройство и бюджет генерации."""

    model: Any
    tokenizer: Any
    cfg: config.Config
    device: Any
    budget: GenerationBudget


def _generate_one_house(
    runner: HouseGenerator, bare: FacadeSheet, mode: Mode
) -> tuple[FacadeSheet | None, bool, int]:
    import torch  # noqa: PLC0415

    cond_str = " ".join(tokens.condition(bare, mode, runner.cfg))
    chat = _format_prompt(runner.tokenizer, cond_str, FULL_HOUSE_SYSTEM)
    inp = runner.tokenizer(chat, return_tensors="pt").to(runner.device)
    best_sheet: FacadeSheet | None = None
    attempts = 0
    for attempt in range(1, max(1, runner.budget.retries) + 1):
        attempts += 1
        gen_kw: dict[str, Any] = {"max_new_tokens": runner.budget.max_new_tokens}
        if attempt == 1:
            gen_kw["do_sample"] = False
        else:
            gen_kw.update({"do_sample": True, "temperature": 0.4, "top_p": 0.9})
        with torch.no_grad():
            seq = runner.model.generate(**inp, **gen_kw)[0]
        prompt_len = inp["input_ids"].shape[1]
        raw = runner.tokenizer.decode(seq[prompt_len:], skip_special_tokens=True)
        cand = decode_house_answer(raw, bare, mode, runner.cfg)
        if cand is None:
            continue
        snapped = snap(cand, runner.cfg.checks)
        best_sheet = snapped
        if not errors(validate(snapped, runner.cfg.checks)):
            return snapped, True, attempts
    return best_sheet, False, attempts


def _generate_house(
    runner: HouseGenerator, given: FacadeSheet, mode: Mode
) -> tuple[FacadeSheet | None, bool, int]:
    """Сгенерировать дом: ступенчатый — по частям, как pipeline.layout, и собрать обратно."""
    if not parts.stepped(given):
        return _generate_one_house(runner, _bare_copy(given), mode)
    subs = parts.sub_sheets(given)
    items = {floors: pcs for floors, (_, pcs) in subs.items()}
    answers: dict[int, FacadeSheet] = {}
    total_attempts = 0
    for floors, (sub, _) in subs.items():
        best, _passed, tries = _generate_one_house(runner, _bare_copy(sub), mode)
        total_attempts += tries
        if best is None:
            return None, False, total_attempts
        answers[floors] = best
    merged = parts.merge(given, answers, items)
    return merged, not errors(validate(merged, runner.cfg.checks)), total_attempts


def _refusal_json(code: Refusal, detail: str, attempts: int) -> str:
    """Ответ-отказ строки realtest: та же форма, что `realtest.answers` для модели/LLM."""
    rows = [{"error": detail} for _ in range(max(0, attempts))]
    return json.dumps({"refusal": refusal_record(code, detail), "attempts": rows},
                      ensure_ascii=False)


def export_realtest_sheets(
    adapter_dir: Path,
    sheets_out: Path,
    cfg: config.Config,
    *,
    base_model: str = DEFAULT_BASE_MODEL,
    retries: int = 3,
    max_new_tokens: int = DEFAULT_MAX_NEW_TOKENS,
    limit: int = 0,
) -> list[FullHouseEvalStats]:
    """Сгенерировать листы 64 реальных домов `manual/test` в обоих режимах для `realtest`."""
    import torch  # noqa: PLC0415

    real_test = calibrate.houses(Source.MANUAL, Split.TEST, limit, cfg)
    model, tokenizer, device = _load_eval_lm(base_model, adapter_dir)

    runner = HouseGenerator(model, tokenizer, cfg, device,
                            GenerationBudget(retries, max_new_tokens))
    stats_list: list[FullHouseEvalStats] = []
    for mode in Mode:
        out_dir = sheets_out / mode.value / "model"
        out_dir.mkdir(parents=True, exist_ok=True)
        decoded_ok, validator_ok, total_attempts = 0, 0, 0
        lat_sum = 0.0
        for name, ref_sheet in real_test.items():
            t0 = time.perf_counter()
            given = tokens.given_sides(ref_sheet, mode)
            try:
                best_sheet, passed, tries = _generate_house(runner, given, mode)
            except TokenError as e:
                lat_sum += (time.perf_counter() - t0) * 1000.0
                (out_dir / f"{name}.json").write_text(
                    _refusal_json(Refusal.HOUSE_OUT_OF_MODEL, str(e), 0), encoding="utf-8")
                continue
            lat_sum += (time.perf_counter() - t0) * 1000.0
            total_attempts += tries
            if best_sheet is not None:
                decoded_ok += 1
            if best_sheet is not None and passed:
                validator_ok += 1
                (out_dir / f"{name}.json").write_text(
                    best_sheet.model_dump_json(indent=2), encoding="utf-8")
            else:
                detail = "ответ не разобран" if best_sheet is None else "лист не прошёл валидатор"
                (out_dir / f"{name}.json").write_text(
                    _refusal_json(Refusal.MODEL_NO_ANSWER, detail, tries), encoding="utf-8")
        n_h = max(1, len(real_test))
        stats_list.append(
            FullHouseEvalStats(
                mode=mode.value,
                houses=len(real_test),
                decoded_ok=decoded_ok,
                validator_ok=validator_ok,
                avg_attempts=round(total_attempts / n_h, 2),
                avg_latency_ms=round(lat_sum / n_h, 1),
                peak_vram_gb=round(torch.cuda.max_memory_allocated() / 1e9, 2),
            )
        )

    del model, tokenizer
    gc.collect()
    torch.cuda.empty_cache()
    return stats_list


def format_fullhouse_stats(stats: Sequence[FullHouseEvalStats]) -> str:
    """Собрать Markdown-сводку полнодомной оценки QLoRA на `manual/test`."""
    head = (
        "| Режим | Домов | Декодировано | Валидатор 0-err "
        "| Попыток/дом | Latency, мс | Peak VRAM, ГБ |"
    )
    lines = [head, "|---|---:|---:|---:|---:|---:|---:|"]
    for s in stats:
        lines.append(
            f"| {s.mode} | {s.houses} | {s.decoded_ok}/{s.houses} | {s.validator_ok}/{s.houses} "
            f"| {s.avg_attempts:.2f} | {s.avg_latency_ms:.1f} | {s.peak_vram_gb:.2f} |"
        )
    return "\n".join(lines)


def _make_cli() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Полнодомный QLoRA-рематч шага 4 (gf#585).")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--train-houses", type=int, default=2500)
    p.add_argument("--val-houses", type=int, default=64)
    p.add_argument("--epochs", type=int, default=3)
    p.add_argument("--grad-accum", type=int, default=8)
    p.add_argument("--max-len", type=int, default=DEFAULT_MAX_LEN)
    p.add_argument("--max-new-tokens", type=int, default=DEFAULT_MAX_NEW_TOKENS)
    p.add_argument("--retries", type=int, default=3)
    p.add_argument("--base-model", type=str, default=DEFAULT_BASE_MODEL)
    p.add_argument("--no-real", action="store_true")
    p.add_argument("--eval-only", action="store_true")
    p.add_argument("--adapter", type=Path, default=None)
    p.add_argument("--test-limit", type=int, default=0)
    p.add_argument("-c", "--config", type=Path, action="append", default=[],
                   help="папка настроек поверх умолчаний (как `genfacade -c`)")
    return p


def main(argv: Sequence[str] | None = None) -> int:
    opts = _make_cli().parse_args(argv)
    cfg = config.load(*opts.config)
    opts.out.mkdir(parents=True, exist_ok=True)
    adapter_dir = opts.adapter or (opts.out / "adapter")

    if not opts.eval_only:
        train_pairs = build_house_sft_pairs(
            opts.train_houses, cfg, include_real=not opts.no_real, start_seed=0
        )
        val_pairs = build_house_sft_pairs(
            opts.val_houses, cfg, include_real=False, start_seed=9000
        )
        history, peak_train = _train_qlora_step4(
            train_pairs,
            adapter_dir,
            base_model=opts.base_model,
            epochs=opts.epochs,
            lr=2e-4,
            seed=42,
            system_prompt=FULL_HOUSE_SYSTEM,
            val_pairs=val_pairs,
            max_len=opts.max_len,
            grad_accum=opts.grad_accum,
            grad_checkpointing=True,
        )
        (opts.out / "loss.json").write_text(
            json.dumps({"peak_vram_gb": peak_train, "history": history}, indent=2),
            encoding="utf-8",
        )

    sheets_dir = opts.out / "qlora-sheets"
    stats = export_realtest_sheets(
        adapter_dir,
        sheets_dir,
        cfg,
        base_model=opts.base_model,
        retries=opts.retries,
        max_new_tokens=opts.max_new_tokens,
        limit=opts.test_limit,
    )
    md = format_fullhouse_stats(stats)
    (opts.out / "step4_fullhouse_summary.md").write_text(md + "\n", encoding="utf-8")
    (opts.out / "step4_fullhouse_stats.json").write_text(
        json.dumps([s.__dict__ for s in stats], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(md, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
