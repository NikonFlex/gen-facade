"""gf#749..756. Смотровой прогон 1 дома по всем ячейкам матрицы с полным паспортом запуска.

Команды:
    .venv/bin/python -m tools.frontier_preview plan
    .venv/bin/python -m tools.frontier_preview run-local
    .venv/bin/python -m tools.frontier_preview run-all --max-calls <N>

Для каждой ячейки сохраняет input/, trace.json и artifacts/ (sheet.json, sheet.svg,
house3d.json, eval.json с FacadeBench 0.2.1) — и для локальных моделей, и для LLM.
Внешние вызовы идут строго через изолированный frontier_calls.Journal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from typing import Any

from pydantic import ValidationError

from genfacade import config, edit, llm, pipeline, validate
from genfacade.config import Config
from genfacade.metrics import calibrate, measures
from genfacade.metrics import prompt as prompt_metric
from genfacade.models import step1_lora
from genfacade.models.step1_schema import Step1Response
from genfacade.render import house3d
from genfacade.render import svg as svg_render
from genfacade.schema import (
    ElementClass,
    FacadeSheet,
    Mode,
    Source,
    Split,
)
from genfacade.train import tokens
from tools import frontier_end, frontier_json, frontier_layout, frontier_text
from tools import frontier_preview_diag as diag
from tools.frontier_calls import SETTINGS, Journal, Stop

CHAMPION_CHECKPOINT = Path(
    "/root/.bb/thread-storage/thr_s3kzamsjih/shift/champion/train-49796572411/model.pt"
)
FINAL_MANIFEST = Path("data/metrics/final/manifest.json")
DEFAULT_OUT = Path("outputs/frontier/preview-1house")
ATTEMPTS = 5
VAL_HOUSE_ID = "st-54687"

# Отдельный val-кейс для сквозного превью (#753 + #755), чтобы не трогать 17 боевых пар e2e_pilot.
E2E_PREVIEW_PLAN = Path("tests/fixtures/presets/03_square_10x10.svg")
E2E_PREVIEW_TEXT = (
    "Двухэтажный классический дом из светлой штукатурки, серый каменный цоколь, "
    "вальмовая крыша из тёмно-коричневой черепицы, белые наличники на окнах."
)

# 1 план x 3 реплики для превью цепочки правок (#756).
EDIT_CHAIN_PLAN = Path("tests/fixtures/presets/01_compact_8x7.svg")
EDIT_CHAIN_TURNS = [
    {
        "turn": 1,
        "kind": "create",
        "text": (
            "Современный двухэтажный дом из белой штукатурки с плоской "
            "тёмно-серой крышей и панорамными окнами."
        ),
    },
    {
        "turn": 2,
        "kind": "edit_style",
        "text": (
            "Переделай стиль в классический с бежевой штукатуркой и двускатной "
            "черепичной крышей, окна не трогай."
        ),
    },
    {
        "turn": 3,
        "kind": "edit_floors",
        "text": "Сделай дом одноэтажным, но сохрани классический стиль и бежевую штукатурку.",
    },
]

# 3 отложенных примера Шага 1 (#752): создание, правка и неподдерживаемый запрос.
STEP1_PREVIEW_CASES = [
    {
        "id": "val-s1-create",
        "kind": "create",
        "text": (
            "Одноэтажный скандинавский дом из серого сайдинга с тёмной "
            "двускатной металлической крышей и каменным цоколем."
        ),
        "state": None,
        "expected": {"floors": 1, "style": "scandinavian", "roof_kind": "gable"},
    },
    {
        "id": "val-s1-edit",
        "kind": "edit",
        "text": "Поменяй крышу на вальмовую и сделай стены из красного кирпича.",
        "state": {
            "floors": 2,
            "style": "classic",
            "roof": {"kind": "gable", "slope_deg": 32},
            "materials": [
                {"role": "main", "kind": "plaster", "color": "#ece6da"},
                {"role": "roof", "kind": "metal_roof", "color": "#4a4f55"},
            ],
        },
        "expected": {"roof_kind": "hip", "main_material": "brick", "preserve_floors": 2},
    },
    {
        "id": "val-s1-unsupported",
        "kind": "unsupported",
        "text": "Добавь открытый балкон с коваными перилами на втором этаже и подземный гараж.",
        "state": {"floors": 2, "style": "classic"},
        "expected": {"expect_unsupported": True},
    },
]


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


strip_svg_windows_for_blind = diag.strip_svg_windows_for_blind


def check_champion_weights(cfg: Config, checkpoint: Path) -> dict[str, Any]:
    """Проверить словарь 684/684 и SHA-256 весов Шага 4 до первого внешнего вызова."""
    import torch

    if not checkpoint.is_file():
        raise Stop(f"Нет чекпойнта Шага 4: {checkpoint}")
    ck = torch.load(checkpoint, map_location="cpu", weights_only=False)
    ck_vocab = list(ck.get("vocabulary") or [])
    cur_vocab = tokens.vocabulary(cfg)
    if ck_vocab != cur_vocab:
        raise Stop(
            f"Словарь чекпойнта ({len(ck_vocab)}) не совпадает с текущим ({len(cur_vocab)})"
        )
    sha = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    manifest_sha = None
    manifest_match = None
    if FINAL_MANIFEST.is_file():
        manifest = json.loads(FINAL_MANIFEST.read_text(encoding="utf-8"))
        manifest_sha = manifest.get("sha256")
        manifest_match = sha == manifest_sha
    return {
        "checkpoint": str(checkpoint),
        "vocab_len": len(ck_vocab),
        "vocab_exact_match": True,
        "sha256": sha,
        "matches_final_manifest": manifest_match,
    }


def _eval_facadebench(sheet: FacadeSheet, bare: FacadeSheet, mode: Mode) -> dict[str, Any]:
    """Независимая оценка FacadeBench 0.2.1 с ограничениями окон #724 из исходного bare."""
    return diag.eval_facadebench(sheet, bare, mode)


def _render_artifacts(  # noqa: C901 — сборка всех артефактов и метрик одной ячейки
    cell_dir: Path,
    sheet: FacadeSheet | None,
    bare: FacadeSheet | None,
    mode: Mode,
    cfg: Config,
    *,
    raw_sheet: FacadeSheet | None = None,
    raw_svg: str | None = None,
    text_prompt: str | None = None,
    parse_error: str | None = None,
    schema_errors: list[str] | None = None,
    validator_errors: list[str] | None = None,
    plan_svg: str | None = None,
) -> dict[str, Any]:
    """Сохранить sheet.json, sheet.svg, house3d.json и eval.json в artifacts/."""
    art = cell_dir / "artifacts"
    art.mkdir(parents=True, exist_ok=True)
    eval_data: dict[str, Any] = {}
    summary: dict[str, Any] = {
        "has_sheet": False,
        "has_svg": False,
        "has_3d": False,
        "facadebench_status": "REFUSAL",
        "facadebench_raw_status": "REFUSAL",
        "hard_failed": [],
        "soft_failed": [],
        "windows": 0,
        "doors": 0,
        "walls": 0,
    }
    if raw_sheet is not None:
        _write_text(art / "sheet_raw.json", raw_sheet.model_dump_json(indent=2))
    if raw_svg is not None:
        _write_text(art / "raw.svg", raw_svg)
        _write_text(art / "sheet.svg", raw_svg)
        summary["has_svg"] = True
        cov = diag.direct_svg_coverage(raw_svg, True)
        eval_data["verification_coverage"] = cov
        summary["verification_coverage"] = cov

    if sheet is None:
        format_classes = diag.classify_format_errors(parse_error)
        outcome = diag.classify_sheet_outcome(
            has_sheet=False,
            parse_error=parse_error,
            schema_errors=list(schema_errors or []),
            validator_errors=validator_errors,
            facadebench_status="REFUSAL",
            svg_error=None,
            house3d_error=None,
            has_svg=summary["has_svg"],
            has_3d=False,
        )
        summary.update(outcome)
        if format_classes:
            summary["format_error_classes"] = format_classes
            eval_data["format_error_classes"] = format_classes
        if raw_svg is None and parse_error:
            eval_data["parse_error"] = parse_error
        eval_data["outcome"] = outcome
        _write_json(art / "eval.json", eval_data)
        return summary

    _write_text(art / "sheet.json", sheet.model_dump_json(indent=2))
    summary["has_sheet"] = True
    summary["windows"] = sum(len(measures.windows(f)) for f in sheet.facades)
    summary["doors"] = sum(
        1 for f in sheet.facades for e in f.elements if e.cls is ElementClass.DOOR
    )
    summary["walls"] = len(sheet.facades)

    # Проверка ролей материалов в схеме листа (например, trim отсутствует в spec.materials).
    all_schema_errors = list(schema_errors or []) + diag.check_material_roles(sheet)

    if raw_svg is None:
        try:
            svg_text = svg_render.sheet_svg(sheet, cfg)
            _write_text(art / "sheet.svg", svg_text)
            summary["has_svg"] = True
        except Exception as exc:  # noqa: BLE001 — битый raw-ответ не роняет серию
            summary["svg_error"] = f"{type(exc).__name__}: {exc}"

    try:
        h3d = house3d.house_3d(sheet, cfg)
        _write_json(art / "house3d.json", h3d)
        summary["has_3d"] = True
    except Exception as exc:  # noqa: BLE001 — фиксируем сбой 3D явно, не роняя серию
        summary["house3d_error"] = f"{type(exc).__name__}: {exc}"

    # Независимая проверка габаритов/сторон по исходному SVG-плану (#764).
    plan_geom_errors: list[str] = []
    if plan_svg is not None:
        plan_eval = diag.evaluate_against_plan(sheet, plan_svg, mode, cfg)
        plan_geom_errors = plan_eval["geometry_errors"]
        eval_data["plan_check"] = {
            k: v for k, v in plan_eval.items() if k != "independent_bare"
        }
        summary["plan_dimensions_match"] = plan_eval["dimensions_match"]
        if bare is None:
            bare = plan_eval["independent_bare"]

    fb_status = "REFUSAL"
    if bare is not None:
        fb = _eval_facadebench(sheet, bare, mode)
        eval_data["facadebench"] = fb
        fb_status = fb["status"]
        summary["facadebench_raw_status"] = fb_status
        summary["facadebench_status"] = fb_status
        summary["hard_failed"] = fb["hard_failed"]
        summary["soft_failed"] = fb["soft_failed"]
        if raw_sheet is not None:
            disc = diag.diagnose_discretization(bare, raw_sheet, sheet, mode, cfg)
            eval_data["discretization"] = disc
            summary["discretization_counts"] = disc["counts"]
            summary["all_presnap_errors_explained_by_grid"] = disc[
                "all_presnap_errors_explained_by_grid"
            ]

    if validator_errors is None:
        validator_errors = _validator_issues(sheet, cfg)

    outcome = diag.classify_sheet_outcome(
        has_sheet=True,
        parse_error=parse_error,
        schema_errors=all_schema_errors,
        validator_errors=validator_errors,
        facadebench_status=fb_status,
        svg_error=summary.get("svg_error"),
        house3d_error=summary.get("house3d_error"),
        has_svg=summary["has_svg"],
        has_3d=summary["has_3d"],
        plan_geometry_errors=plan_geom_errors,
    )
    summary.update(outcome)
    eval_data["outcome"] = outcome

    if text_prompt:
        claims = prompt_metric.evaluate(text_prompt, sheet, cfg)
        eval_data["text_claims"] = {
            "score": claims.score,
            "coverage": claims.coverage,
            "results": [
                {"clause": r.claim.clause, "kind": str(r.claim.kind), "passed": r.passed}
                for r in claims.results
            ],
        }
        summary["claim_score"] = claims.score
        summary["claim_coverage"] = claims.coverage
    _write_json(art / "eval.json", eval_data)
    return summary


def _validator_issues(sheet: FacadeSheet, cfg: Config) -> list[str]:
    return [f"{v.rule}: {v.message}" for v in validate.errors(validate.validate(sheet, cfg.checks))]


def _feedback_prompt(base_prompt: str, prev_reply: str, diag: str) -> str:
    """Промпт для ветки #754: исходное условие + предыдущий ответ + диагностика ошибки."""
    return (
        f"{base_prompt}\n\n"
        f"Предыдущий ответ отклонён проверкой.\n"
        f"Предыдущий ответ:\n{prev_reply}\n\n"
        f"Ошибки парсера/валидатора:\n{diag}\n\n"
        f"Исправь только ошибки и верни полную корректную запись в том же формате без пояснений."
    )


def _parse_external_layout(
    reply: str,
    bare: FacadeSheet,
    cfg: Config,
    *,
    json_layout: bool,
) -> tuple[FacadeSheet | None, str | None, list[str]]:
    """Декодировать ответ LLM в FacadeSheet тем же декодером, что и локальную GPT."""
    text = reply
    if json_layout:
        try:
            text = llm.record(frontier_json.words(text))
        except tokens.TokenError as exc:
            return None, f"json_error: {exc}", []
    words = llm.reply_words(text)
    unknown = set(words).difference(tokens.vocabulary(cfg))
    if unknown:
        return None, f"unknown_token: {min(unknown)!r}", words
    if words and words[0] != tokens.Mark.ANSWER:
        words = [tokens.Mark.ANSWER, *words]
    try:
        sheet = tokens.decode(words, bare, cfg)
        return sheet, None, words
    except (tokens.TokenError, ValidationError, ValueError) as exc:
        return None, str(exc).splitlines()[0], words


def _blind_leak_check(
    bare: FacadeSheet | None, prompt_text: str, svg_text: str | None = None
) -> dict[str, Any]:
    return diag.check_blind_leak(bare, prompt_text, svg_text)


def _format_tokens(obj: Any) -> str:
    if isinstance(obj, str):
        return obj
    if isinstance(obj, (list, tuple)):
        if obj and isinstance(obj[0], (list, tuple)):
            return "\n".join(" ".join(map(str, row)) for row in obj)
        return " ".join(map(str, obj))
    return str(obj)


def _load_cached_cell(out: Path, cid: str) -> dict | None:
    path = out / "cells" / cid / "meta.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _run_step4_local(  # noqa: C901 — прогон 5 локальных строк GPT в обоих режимах
    out: Path,
    cfg: Config,
    val_house: FacadeSheet,
    house_id: str,
    model: Any,
    cells: list[dict],
) -> None:
    """5 локальных строк GPT (#751) в обоих режимах на 1 доме manual/val."""
    for mode in Mode:
        expected_ids = [
            f"step4__{mode.value}__{slug}"
            for slug in (
                "gpt-free-nosnap",
                "gpt-free-snap",
                "gpt-guard-nosnap",
                "gpt-guard-snap",
                "gpt-guard-retry",
            )
        ]
        cached = [_load_cached_cell(out, cid) for cid in expected_ids]
        if all(c is not None for c in cached):
            for c in cached:
                assert c is not None  # noqa: S101
                print(f"[preview] cached {c['cell_id']} -> {c['status']}", flush=True)
                cells.append(c)
            continue
        bare = tokens.bare(tokens.given_sides(val_house, mode))
        bare_windows = sum(
            1 for f in bare.facades for e in f.elements if e.cls is ElementClass.WINDOW
        )
        # Прогоняем 2 локальные трассы: без Стража (1 попытка) и со Стражем (до ATTEMPTS).
        for constrain, max_att in ((False, 1), (True, ATTEMPTS)):
            layout_cfg = cfg.models.layout.model_copy(
                update={
                    "constrain": constrain,
                    "attempts": max_att,
                    "best_of": 1,
                    "wall_retry": False,
                }
            )
            run_cfg = cfg.model_copy(
                update={"models": cfg.models.model_copy(update={"layout": layout_cfg})}
            )
            prompt_toks = model.prompt(bare, mode, run_cfg)
            trace: list[dict] = []
            first_raw: FacadeSheet | None = None
            first_snapped: FacadeSheet | None = None
            best_snapped: FacadeSheet | None = None
            best_round = 0

            for rnd in range(1, max_att + 1):
                seed = layout_cfg.seed + rnd - 1
                t0 = perf_counter()
                [ans] = model.answers(prompt_toks, bare, seed, run_cfg, 1)
                sec = perf_counter() - t0
                rec: dict[str, Any] = {
                    "round": rnd,
                    "seed": seed,
                    "prompt": _format_tokens(prompt_toks),
                    "raw_reply": _format_tokens(ans.words),
                    "seconds": round(sec, 3),
                }
                if isinstance(ans, tokens.TokenError):
                    rec["decode_error"] = str(ans)
                else:
                    checked = pipeline._check(ans.sheet, run_cfg, {})
                    raw_err = _validator_issues(ans.sheet, run_cfg)
                    snap_err = [
                        f"{v.rule}: {v.message}" for v in validate.errors(checked.violations)
                    ]
                    rec["raw_errors"] = raw_err
                    rec["snapped_errors"] = snap_err
                    if rnd == 1:
                        first_raw = ans.sheet
                        first_snapped = checked.sheet
                    if not snap_err and best_snapped is None:
                        best_snapped = checked.sheet
                        best_round = rnd
                trace.append(rec)
                if best_snapped is not None:
                    break

            variants = (
                [
                    ("gpt-free-nosnap", "GPT без Стража, без snap (1-я)", first_raw, trace[:1]),
                    ("gpt-free-snap", "GPT без Стража, со snap (1-я)", first_snapped, trace[:1]),
                ]
                if not constrain
                else [
                    ("gpt-guard-nosnap", "GPT со Стражем, без snap (1-я)", first_raw, trace[:1]),
                    ("gpt-guard-snap", "GPT со Стражем, со snap (1-я)", first_snapped, trace[:1]),
                    (
                        "gpt-guard-retry",
                        f"GPT со Стражем + snap + повторы (до {ATTEMPTS})",
                        best_snapped or first_snapped,
                        trace,
                    ),
                ]
            )
            for slug, label, chosen, sub_trace in variants:
                cid = f"step4__{mode.value}__{slug}"
                cdir = out / "cells" / cid
                _write_text(cdir / "input" / "prompt.txt", _format_tokens(prompt_toks))
                _write_text(cdir / "input" / "bare.json", bare.model_dump_json(indent=2))
                _write_text(cdir / "input" / "spec.json", bare.spec.model_dump_json(indent=2))
                _write_json(cdir / "trace.json", sub_trace)
                art = _render_artifacts(
                    cdir, chosen, bare, mode, run_cfg, raw_sheet=first_raw
                )
                cell_status = (
                    "PASS"
                    if art["usable_sheet"]
                    else ("REFUSAL" if not art["has_sheet"] else "FAIL")
                )
                timing = diag.build_cell_timing(
                    cell_id=cid,
                    experiment="step4",
                    provider="local-gpt",
                    mode=mode.value,
                    fmt="tokens",
                    trace=sub_trace,
                    db_rows={},
                )
                meta = {
                    "cell_id": cid,
                    "experiment": "step4",
                    "group": "local_gpt",
                    "row_label": label,
                    "provider": "local-gpt",
                    "model": "GPT-10.8M (champion)",
                    "mode": mode.value,
                    "format": "tokens",
                    "house_id": house_id,
                    "status": cell_status,
                    "attempts": timing["attempts"],
                    "accepted_round": (
                        best_round if slug == "gpt-guard-retry" else (1 if chosen else 0)
                    ),
                    "seconds": timing["generation_seconds"],
                    "timing": timing,
                    "metrics": art,
                    "fairness_checks": {
                        "val_only_not_test": True,
                        "blind_zero_windows": (bare_windows == 0) if mode is Mode.BLIND else True,
                        "same_attempt_limit_5": True,
                        "independent_facadebench_task": True,
                    },
                }
                _write_json(cdir / "meta.json", meta)
                print(f"[preview] {cid} -> {meta['status']} ({meta['seconds']}s)", flush=True)
                cells.append(meta)


def _run_step4_external(  # noqa: C901 — матрица внешних LLM по режимам и форматам
    out: Path,
    cfg: Config,
    val_house: FacadeSheet,
    house_id: str,
    providers: list[str],
    journal: Journal,
    pool: llm.Pool,
    cells: list[dict],
) -> None:
    """Внешние LLM на Шаге 4 (#749 + #751 + #754): tokens vs JSON, 4 состояния."""
    for mode in Mode:
        bare = tokens.bare(tokens.given_sides(val_house, mode))
        for provider in providers:
            for json_layout in (False, True):
                fmt = "json" if json_layout else "tokens"
                base_prompt = frontier_json.prompt(
                    bare, mode, cfg, pool, json_layout=json_layout
                )
                leak = _blind_leak_check(bare, base_prompt) if mode is Mode.BLIND else {
                    "bare_has_zero_windows": True,
                    "svg_has_no_window_marker": True,
                    "prompt_non_empty": bool(base_prompt.strip()),
                }

                def _call_one(
                    key: str,
                    pr: str,
                    rnd: int,
                    feedback: str | None = None,
                    *,
                    _provider: str = provider,
                    _bare: FacadeSheet = bare,
                    _json_layout: bool = json_layout,
                ) -> dict:
                    t0 = perf_counter()
                    try:
                        reply = journal(_provider, key, pr)
                    except RuntimeError as exc:
                        return {
                            "round": rnd,
                            "key": key,
                            "prompt": pr,
                            "feedback_sent": feedback,
                            "transport_error": str(exc),
                            "seconds": round(perf_counter() - t0, 3),
                            "call_record": journal.record(_provider, key),
                        }
                    sheet, dec_err, words = _parse_external_layout(
                        reply, _bare, cfg, json_layout=_json_layout
                    )
                    rec: dict[str, Any] = {
                        "round": rnd,
                        "key": key,
                        "prompt": pr,
                        "feedback_sent": feedback,
                        "raw_reply": reply,
                        "words": words,
                        "decode_error": dec_err,
                        "seconds": round(perf_counter() - t0, 3),
                        "call_record": journal.record(_provider, key),
                    }
                    if sheet is not None:
                        checked = pipeline._check(sheet, cfg, {})
                        rec["raw_errors"] = _validator_issues(sheet, cfg)
                        rec["snapped_errors"] = [
                            f"{v.rule}: {v.message}" for v in validate.errors(checked.violations)
                        ]
                        rec["_raw_sheet"] = sheet
                        rec["_snapped_sheet"] = checked.sheet
                    return rec

                key_prefix = f"prev-s4-{house_id}-{mode.value}-{fmt}"
                first = _call_one(f"{key_prefix}-r1", base_prompt, 1)
                first_ok = (
                    first.get("_snapped_sheet") is not None and not first.get("snapped_errors")
                )

                # Ветка обычных повторов (#751): стартует от общей 1-й попытки.
                plain_trace = [first]
                plain_best = first.get("_snapped_sheet") if first_ok else None
                plain_round = 1 if first_ok else 0
                if not first_ok:
                    for rnd in range(2, ATTEMPTS + 1):
                        rec = _call_one(f"{key_prefix}-plain-r{rnd}", base_prompt, rnd)
                        plain_trace.append(rec)
                        if rec.get("_snapped_sheet") is not None and not rec.get("snapped_errors"):
                            plain_best = rec["_snapped_sheet"]
                            plain_round = rnd
                            break

                # Ветка повторов с диагностикой (#754): тоже стартует от общей 1-й попытки!
                fb_trace = [first]
                fb_best = first.get("_snapped_sheet") if first_ok else None
                fb_round = 1 if first_ok else 0
                if not first_ok:
                    prev = first
                    for rnd in range(2, ATTEMPTS + 1):
                        diag = (
                            prev.get("decode_error")
                            or "; ".join(prev.get("snapped_errors") or [])
                            or prev.get("transport_error")
                            or "Неизвестная ошибка"
                        )
                        fb_pr = _feedback_prompt(base_prompt, prev.get("raw_reply", ""), diag)
                        rec = _call_one(f"{key_prefix}-fb-r{rnd}", fb_pr, rnd, feedback=diag)
                        fb_trace.append(rec)
                        prev = rec
                        if rec.get("_snapped_sheet") is not None and not rec.get("snapped_errors"):
                            fb_best = rec["_snapped_sheet"]
                            fb_round = rnd
                            break

                def _clean_trace(items: list[dict]) -> list[dict]:
                    return [
                        {k: v for k, v in it.items() if not k.startswith("_")} for it in items
                    ]

                rows = [
                    (
                        f"{provider}-{fmt}-raw1",
                        f"{provider} ({fmt}) · 1-я до snap",
                        first.get("_raw_sheet"),
                        [first],
                        1 if first.get("_raw_sheet") and not first.get("raw_errors") else 0,
                    ),
                    (
                        f"{provider}-{fmt}-snap1",
                        f"{provider} ({fmt}) · 1-я после snap",
                        first.get("_snapped_sheet"),
                        [first],
                        1 if first_ok else 0,
                    ),
                    (
                        f"{provider}-{fmt}-retry",
                        f"{provider} ({fmt}) · повторы (до {ATTEMPTS}, #751)",
                        plain_best or first.get("_snapped_sheet"),
                        plain_trace,
                        plain_round,
                    ),
                    (
                        f"{provider}-{fmt}-feedback",
                        f"{provider} ({fmt}) · повторы с ошибкой (до {ATTEMPTS}, #754)",
                        fb_best or first.get("_snapped_sheet"),
                        fb_trace,
                        fb_round,
                    ),
                ]
                db_rows = diag.load_journal_rows(out / "calls.sqlite")
                for slug, label, chosen, sub_trace, acc_rnd in rows:
                    cid = f"step4__{mode.value}__{slug}"
                    cdir = out / "cells" / cid
                    _write_text(cdir / "input" / "prompt.txt", base_prompt)
                    _write_text(cdir / "input" / "bare.json", bare.model_dump_json(indent=2))
                    _write_text(cdir / "input" / "spec.json", bare.spec.model_dump_json(indent=2))
                    clean_sub = _clean_trace(sub_trace)
                    _write_json(cdir / "trace.json", clean_sub)
                    last_rec = sub_trace[-1] if sub_trace else {}
                    p_err = last_rec.get("decode_error") or last_rec.get("transport_error")
                    art = _render_artifacts(
                        cdir,
                        chosen,
                        bare,
                        mode,
                        cfg,
                        raw_sheet=first.get("_raw_sheet"),
                        parse_error=p_err if chosen is None else None,
                    )
                    cell_status = (
                        "PASS"
                        if art["usable_sheet"]
                        else ("REFUSAL" if not art["has_sheet"] else "FAIL")
                    )
                    timing = diag.build_cell_timing(
                        cell_id=cid,
                        experiment="step4",
                        provider=provider,
                        mode=mode.value,
                        fmt=fmt,
                        trace=clean_sub,
                        db_rows=db_rows,
                    )
                    meta = {
                        "cell_id": cid,
                        "experiment": "step4",
                        "group": f"{provider}_{fmt}",
                        "row_label": label,
                        "provider": provider,
                        "model": SETTINGS["models"][provider],
                        "mode": mode.value,
                        "format": fmt,
                        "house_id": house_id,
                        "status": cell_status,
                        "attempts": timing["attempts"],
                        "accepted_round": acc_rnd,
                        "seconds": timing["generation_seconds"],
                        "timing": timing,
                        "metrics": art,
                        "fairness_checks": {
                            **leak,
                            "val_only_not_test": True,
                            "same_attempt_limit_5": True,
                            "shared_first_attempt_with_754": (
                                plain_trace[0].get("raw_reply") == fb_trace[0].get("raw_reply")
                            ),
                            "isolated_channel": True,
                            "independent_facadebench_task": True,
                        },
                    }
                    _write_json(cdir / "meta.json", meta)
                    cells.append(meta)


def _check_step1_case(case: dict, parsed: Step1Response | None) -> dict[str, Any]:
    exp = case["expected"]
    if parsed is None:
        return {"ok": False, "reason": "не разобран Step1Response"}
    if exp.get("expect_unsupported"):
        ok = bool(parsed.unsupported)
        return {"ok": ok, "unsupported": list(parsed.unsupported)}
    checks = {}
    if "floors" in exp:
        checks["floors"] = parsed.patch.floors == exp["floors"]
    if "style" in exp:
        checks["style"] = str(parsed.patch.style) == exp["style"]
    if "roof_kind" in exp:
        checks["roof_kind"] = str(parsed.patch.roof_kind) == exp["roof_kind"]
    if "main_material" in exp:
        mats = parsed.patch.materials or {}
        if isinstance(mats, dict):
            main_patch = next((v for k, v in mats.items() if str(k) == "main"), None)
            main = main_patch.kind if main_patch is not None else None
        else:
            main = next((m.kind for m in mats if str(m.role) == "main"), None)
        checks["main_material"] = str(main) == exp["main_material"]
    if "preserve_floors" in exp:
        checks["preserve_floors"] = parsed.patch.floors in (None, exp["preserve_floors"])
    return {"ok": all(checks.values()) and bool(checks), "checks": checks}


def _run_step1(
    out: Path,
    cfg: Config,
    providers: list[str],
    journal: Journal | None,
    cells: list[dict],
    *,
    include_qwen: bool = True,
    qwen_provider: diag.QwenStep1Provider | None = None,
) -> None:
    """Шаг 1 (#752): 3 val-примера (create, edit, unsupported) на rule / Qwen / LLM."""
    all_providers: list[str] = [frontier_text.Control.RULE]
    if include_qwen or qwen_provider is not None:
        all_providers.append(frontier_text.Control.LOCAL)
    all_providers.extend(providers)
    db_rows = diag.load_journal_rows(out / "calls.sqlite")

    for case in STEP1_PREVIEW_CASES:
        messages = step1_lora.format_step1_messages(case["text"], case["state"])
        prompt_text = "\n\n".join(m["content"] for m in messages)
        for prov in all_providers:
            t0 = perf_counter()
            raw = ""
            err = None
            parsed: Step1Response | None = None
            call_rec = None
            raw_json = False
            raw_schema = False
            step1_source = "external_llm"
            model_ver = SETTINGS["models"].get(str(prov), str(prov))
            adapter_sha: str | None = None
            try:
                if prov == frontier_text.Control.RULE:
                    step1_source = "rule_stub"
                    res = edit.stub_edit(case["text"], case["state"] or {}, cfg)
                    raw = res.model_dump_json()
                    parsed = res
                    raw_json = raw_schema = True
                elif prov == frontier_text.Control.LOCAL:
                    qp = qwen_provider or diag.QwenStep1Provider(require_available=True)
                    pred = qp.predict(case["id"], case["text"], case["state"])
                    step1_source = pred.source
                    model_ver = pred.model_version
                    adapter_sha = pred.adapter_sha256
                    raw, raw_json, raw_schema, parsed, err = (
                        pred.raw_reply,
                        pred.raw_json,
                        pred.raw_schema,
                        pred.parsed,
                        pred.error,
                    )
                else:
                    if journal is None:
                        raise RuntimeError("Нет журнала для внешней модели")
                    key = f"prev-s1-{case['id']}-{prov}"
                    raw = journal(prov, key, prompt_text)
                    call_rec = journal.record(prov, key)
                    att = frontier_text._measure(lambda _, _r=raw: _r, 0)
                    raw_json, raw_schema, parsed = att.raw_json, att.raw_schema, att.parsed
            except Exception as exc:  # noqa: BLE001 — фиксируем ошибку/отказ явно
                err = f"{type(exc).__name__}: {exc}"
            sec = round(perf_counter() - t0, 3)
            ev = _check_step1_case(case, parsed)
            cid = f"step1__{case['id']}__{prov}"
            cdir = out / "cells" / cid
            _write_text(cdir / "input" / "prompt.txt", prompt_text)
            _write_json(cdir / "input" / "case.json", case)
            trace_rows = [
                {
                    "round": 1,
                    "prompt": prompt_text,
                    "raw_reply": raw,
                    "raw_json": raw_json,
                    "raw_schema": raw_schema,
                    "parsed": parsed.model_dump(mode="json") if parsed else None,
                    "error": err,
                    "seconds": sec,
                    "call_record": call_rec,
                    "step1_source": step1_source,
                    "adapter_sha256": adapter_sha,
                }
            ]
            _write_json(cdir / "trace.json", trace_rows)
            _write_json(cdir / "artifacts" / "eval.json", ev)
            if call_rec:
                db_rows = diag.load_journal_rows(out / "calls.sqlite")
            timing = diag.build_cell_timing(
                cell_id=cid,
                experiment="step1",
                provider=str(prov),
                mode=case["kind"],
                fmt="json",
                trace=trace_rows,
                db_rows=db_rows,
                local_seconds=sec if call_rec is None else None,
            )
            meta = {
                "cell_id": cid,
                "experiment": "step1",
                "group": case["kind"],
                "row_label": f"{prov} · {case['kind']}",
                "provider": str(prov),
                "model": model_ver,
                "step1_source": step1_source,
                "step1_adapter_sha256": adapter_sha,
                "mode": case["kind"],
                "format": "json",
                "house_id": case["id"],
                "status": "PASS" if ev["ok"] else ("REFUSAL" if err else "FAIL"),
                "attempts": timing["attempts"],
                "seconds": timing["generation_seconds"],
                "timing": timing,
                "metrics": {
                    "raw_json": raw_json,
                    "raw_schema": raw_schema,
                    "has_sheet": False,
                    "has_svg": False,
                    "has_3d": False,
                    **ev,
                },
                "fairness_checks": {
                    "same_input_state": True,
                    "isolated_channel": True,
                },
            }
            _write_json(cdir / "meta.json", meta)
            cells.append(meta)


def _trace_seconds(items: list[dict]) -> float:
    total = 0.0
    for item in items:
        rec = item.get("call_record")
        sec = (
            rec.get("seconds")
            if isinstance(rec, dict) and rec.get("seconds") is not None
            else item.get("seconds", 0.0)
        )
        total += float(sec or 0.0)
    return round(total, 3)


def _one_shot_json_prompt(
    svg_text: str,
    text_desc: str,
    mode: Mode,
    example_sheet: FacadeSheet,
    cfg: Config | None = None,
) -> str:
    run_cfg = cfg or config.load()
    example_json = example_sheet.model_dump_json()
    schema_guide = diag.facade_sheet_schema_guide()
    scale_guide = diag.plan_scale_guide(svg_text, mode, run_cfg)
    return (
        "Построй полный JSON-лист фасадов дома (строго по формату FacadeSheet) "
        "по SVG-плану и описанию.\n"
        f"Режим: {mode.value}. "
        + (
            "В режиме blind окон в плане нет — расставь окна сам по архитектуре дома.\n"
            if mode is Mode.BLIND
            else "В режиме with_openings сохрани проёмы из плана.\n"
        )
        + f"\n{schema_guide}\n\n{scale_guide}\n\n"
        f"Пример валидного FacadeSheet (из train, для образца схемы):\n{example_json}\n\n"
        f"Описание дома:\n{text_desc}\n\n"
        f"SVG-план:\n{svg_text}\n\n"
        "Верни ровно один валидный JSON-объект FacadeSheet без пояснений и без Markdown."
    )


def _one_shot_svg_prompt(
    svg_text: str, text_desc: str, mode: Mode, cfg: Config | None = None
) -> str:
    run_cfg = cfg or config.load()
    scale_guide = diag.plan_scale_guide(svg_text, mode, run_cfg)
    return (
        "Нарисуй готовый векторный чертёж всех фасадов дома в цвете в формате SVG "
        "по приложенному SVG-плану и описанию.\n"
        f"Режим: {mode.value}. "
        + (
            "В режиме blind окон в плане нет — расставь окна сам.\n"
            if mode is Mode.BLIND
            else "В режиме with_openings сохрани расположение проёмов из плана.\n"
        )
        + f"\n{scale_guide}\n\n"
        + f"Описание дома:\n{text_desc}\n\n"
        f"SVG-план:\n{svg_text}\n\n"
        "Верни только валидный документ <svg ...>...</svg> без пояснений и без Markdown."
    )


def _run_e2e_preview(  # noqa: C901 — сквозная матрица (#753 + #755)
    out: Path,
    cfg: Config,
    model: Any,
    pool: llm.Pool,
    lead_provider: str | None,
    journal: Journal | None,
    cells: list[dict],
    *,
    include_qwen: bool = True,
    qwen_provider: diag.QwenStep1Provider | None = None,
) -> None:
    """Сквозной превью (#753 + #755) на 1 плане в обоих режимах."""
    raw_plan_svg = E2E_PREVIEW_PLAN.read_text(encoding="utf-8")

    # Явная отдельная строка правил (stub_edit) — никогда не выдаётся за Qwen (#765).
    rule_s1 = edit.stub_edit(E2E_PREVIEW_TEXT, {}, cfg)
    qwen_pred: diag.Step1Prediction | None = None
    if include_qwen or qwen_provider is not None:
        qp = qwen_provider or diag.QwenStep1Provider(require_available=True)
        qwen_pred = qp.predict("e2e-create", E2E_PREVIEW_TEXT, None)

    ext_s1: Step1Response | None = None
    ext_s1_prompt = "\n\n".join(
        m["content"] for m in step1_lora.format_step1_messages(E2E_PREVIEW_TEXT, None)
    )
    ext_s1_raw = ""
    if lead_provider and journal:
        try:
            ext_s1_raw = journal(lead_provider, f"prev-e2e-s1-{lead_provider}", ext_s1_prompt)
            ext_s1 = frontier_text._measure(lambda _: ext_s1_raw, 0).parsed
        except RuntimeError:
            ext_s1 = None

    for mode in Mode:
        plan_svg = (
            strip_svg_windows_for_blind(raw_plan_svg) if mode is Mode.BLIND else raw_plan_svg
        )
        blind_check = (
            _blind_leak_check(None, E2E_PREVIEW_TEXT, plan_svg)
            if mode is Mode.BLIND
            else {"svg_has_no_window_marker": True, "svg_has_no_unmerged_window_splits": True}
        )

        # Список кортежей: (slug, label, s1_ans, s4_kind, s1_src, s1_ver, s1_sha, s1_sec, s1_err)
        combos: list[tuple[Any, ...]] = [
            (
                "rule-local",
                "rule-step1 (правила) + GPT",
                rule_s1,
                "local",
                "rule_stub",
                "stub_edit",
                None,
                0.0,
                None,
            ),
        ]
        if qwen_pred is not None:
            combos.append((
                "qwen-local",
                f"{qwen_pred.source} + GPT (штатный)",
                qwen_pred.parsed,
                "local",
                qwen_pred.source,
                qwen_pred.model_version,
                qwen_pred.adapter_sha256,
                qwen_pred.seconds,
                qwen_pred.error,
            ))
        if lead_provider and journal:
            combos.append((
                f"{lead_provider}-local",
                f"{lead_provider} (Шаг 1) + GPT (Шаг 4)",
                ext_s1,
                "local",
                "external_llm",
                SETTINGS["models"][lead_provider],
                None,
                None,
                None if ext_s1 else "Шаг 1 внешней LLM не вернул Step1Response",
            ))
            if qwen_pred is not None:
                combos.append((
                    f"qwen-{lead_provider}",
                    f"{qwen_pred.source} (Шаг 1) + {lead_provider} (Шаг 4)",
                    qwen_pred.parsed,
                    lead_provider,
                    qwen_pred.source,
                    qwen_pred.model_version,
                    qwen_pred.adapter_sha256,
                    qwen_pred.seconds,
                    qwen_pred.error,
                ))
            combos.append((
                f"{lead_provider}-{lead_provider}",
                f"{lead_provider} + {lead_provider} (2 этапа)",
                ext_s1,
                lead_provider,
                "external_llm",
                SETTINGS["models"][lead_provider],
                None,
                None,
                None if ext_s1 else "Шаг 1 внешней LLM не вернул Step1Response",
            ))

        for slug, label, s1_ans, s4_kind, s1_src, s1_ver, s1_sha, s1_sec, s1_err in combos:
            cid = f"e2e__{mode.value}__{slug}"
            cdir = out / "cells" / cid
            _write_text(cdir / "input" / "plan.svg", plan_svg)
            _write_text(cdir / "input" / "prompt.txt", E2E_PREVIEW_TEXT)
            t0 = perf_counter()
            sheet: FacadeSheet | None = None
            bare: FacadeSheet | None = None
            err = s1_err
            trace: list[dict] = []
            try:
                if s1_ans is None:
                    raise RuntimeError(s1_err or "Шаг 1 не вернул валидный Step1Response")
                req = pipeline.PlanRun(
                    plan=E2E_PREVIEW_PLAN.name, text=E2E_PREVIEW_TEXT, mode=mode
                )
                layout_cfg = cfg.models.layout.model_copy(
                    update={
                        "constrain": True,
                        "attempts": ATTEMPTS,
                        "best_of": 1,
                        "wall_retry": False,
                    }
                )
                run_cfg = cfg.model_copy(
                    update={"models": cfg.models.model_copy(update={"layout": layout_cfg})}
                )
                key_tag = "blind-v2" if mode is Mode.BLIND else mode.value
                s4_model = (
                    model
                    if s4_kind == "local"
                    else frontier_layout.external(
                        s4_kind, journal, pool, f"prev-e2e-{key_tag}-{slug}", json_layout=True
                    )
                )
                session = frontier_end._Session(
                    label=slug, native=True, answer=s1_ans, model=s4_model, cfg=run_cfg
                )
                with tempfile.TemporaryDirectory(prefix="e2e-run-") as tmp_run:
                    rdir = Path(tmp_run)
                    tok = frontier_end.bridge.current.set(session)
                    try:
                        pipeline.generate(req, plan_svg, rdir, run_cfg)
                    finally:
                        frontier_end.bridge.current.reset(tok)
                    sheet = FacadeSheet.model_validate_json(
                        (rdir / pipeline.SHEET_JSON).read_text(encoding="utf-8")
                    )
                    bare = FacadeSheet.model_validate_json(
                        (rdir / pipeline.UNFOLD_JSON).read_text(encoding="utf-8")
                    )
                _write_text(cdir / "input" / "bare.json", bare.model_dump_json(indent=2))
                _write_text(cdir / "input" / "spec.json", sheet.spec.model_dump_json(indent=2))
                trace.append({
                    "round": 1,
                    "step1": s1_ans.model_dump(mode="json"),
                    "step1_source": s1_src,
                    "step1_adapter_sha256": s1_sha,
                    "step4": "local GPT" if s4_kind == "local" else f"{s4_kind} (json)",
                    "errors": _validator_issues(sheet, run_cfg),
                })
            except Exception as exc:  # noqa: BLE001
                err = f"{type(exc).__name__}: {exc}"
                trace.append({"round": 1, "step1_source": s1_src, "error": err})

            local_sec = round(perf_counter() - t0, 3)
            _write_json(cdir / "trace.json", trace)
            art = _render_artifacts(
                cdir,
                sheet,
                bare,
                mode,
                cfg,
                text_prompt=E2E_PREVIEW_TEXT,
                parse_error=err if sheet is None else None,
                plan_svg=plan_svg,
            )
            db_rows = diag.load_journal_rows(out / "calls.sqlite")
            timing = diag.build_cell_timing(
                cell_id=cid,
                experiment="e2e",
                provider=s4_kind,
                mode=mode.value,
                fmt="pipeline",
                trace=trace,
                db_rows=db_rows,
                local_seconds=local_sec,
            )
            if s1_sec is not None and timing["step1_seconds"] is None:
                timing["step1_seconds"] = round(s1_sec, 3)
            cell_status = (
                "PASS" if art["usable_sheet"] else ("REFUSAL" if not art["has_sheet"] else "FAIL")
            )
            meta = {
                "cell_id": cid,
                "experiment": "e2e",
                "group": "matrix_753",
                "row_label": label,
                "provider": s4_kind,
                "model": SETTINGS["models"].get(s4_kind, "GPT-10.8M"),
                "step1_source": s1_src,
                "step1_model_version": s1_ver,
                "step1_adapter_sha256": s1_sha,
                "mode": mode.value,
                "format": "pipeline",
                "house_id": E2E_PREVIEW_PLAN.stem,
                "status": cell_status,
                "attempts": timing["attempts"],
                "seconds": timing["generation_seconds"],
                "timing": timing,
                "metrics": art,
                "fairness_checks": {
                    **blind_check,
                    "blind_svg_stripped": (
                        blind_check.get("svg_has_no_window_marker", True)
                        and blind_check.get("svg_has_no_unmerged_window_splits", True)
                    ),
                    "reused_step1": True,
                    "independent_facadebench_task": True,
                },
            }
            _write_json(cdir / "meta.json", meta)
            cells.append(meta)

        # + 5-я строка (#753): 1-вызовный JSON всего дома и 6-я строка (#755): прямой SVG.
        if lead_provider and journal:
            pr_json = _one_shot_json_prompt(
                plan_svg, E2E_PREVIEW_TEXT, mode, pool.shots[0].sheet, cfg
            )
            cid_j = f"e2e__{mode.value}__{lead_provider}-oneshot-json"
            cdir_j = out / "cells" / cid_j
            _write_text(cdir_j / "input" / "plan.svg", plan_svg)
            _write_text(cdir_j / "input" / "prompt.txt", pr_json)
            t0 = perf_counter()
            sheet_j: FacadeSheet | None = None
            raw_j = ""
            err_j = None
            key_j = f"prev-e2e-oneshot-json-v3-{mode.value}-{lead_provider}"
            try:
                raw_j = journal(lead_provider, key_j, pr_json)
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_j.strip())
                sheet_j = FacadeSheet.model_validate_json(cleaned)
            except Exception as exc:  # noqa: BLE001
                err_j = f"{type(exc).__name__}: {exc}"
            sec_j = round(perf_counter() - t0, 3)
            tr_j = [{
                "round": 1,
                "key": key_j,
                "prompt": pr_json,
                "raw_reply": raw_j,
                "error": err_j,
                "seconds": sec_j,
                "call_record": journal.record(lead_provider, key_j),
            }]
            _write_json(cdir_j / "trace.json", tr_j)
            # Независимая проверка по исходному SVG-плану (НЕ tokens.bare(sheet_j)!).
            art_j = _render_artifacts(
                cdir_j,
                sheet_j,
                None,
                mode,
                cfg,
                text_prompt=E2E_PREVIEW_TEXT,
                parse_error=err_j if sheet_j is None else None,
                plan_svg=plan_svg,
            )
            db_rows = diag.load_journal_rows(out / "calls.sqlite")
            timing_j = diag.build_cell_timing(
                cell_id=cid_j,
                experiment="e2e",
                provider=lead_provider,
                mode=mode.value,
                fmt="oneshot_json",
                trace=tr_j,
                db_rows=db_rows,
                local_seconds=sec_j,
            )
            status_j = (
                "PASS"
                if art_j["usable_sheet"]
                else ("REFUSAL" if not art_j["has_sheet"] else "FAIL")
            )
            meta_j = {
                "cell_id": cid_j,
                "experiment": "e2e",
                "group": "oneshot_753",
                "row_label": f"{lead_provider} · 1-вызовный JSON всего дома (без шага 5)",
                "provider": lead_provider,
                "model": SETTINGS["models"][lead_provider],
                "mode": mode.value,
                "format": "oneshot_json",
                "house_id": E2E_PREVIEW_PLAN.stem,
                "status": status_j,
                "attempts": timing_j["attempts"],
                "seconds": timing_j["generation_seconds"],
                "timing": timing_j,
                "metrics": art_j,
                "fairness_checks": {
                    **blind_check,
                    "blind_svg_stripped": (
                        blind_check.get("svg_has_no_window_marker", True)
                        and blind_check.get("svg_has_no_unmerged_window_splits", True)
                    ),
                    "schema_example_from_train": True,
                    "scale_and_schema_provided": True,
                    "independent_plan_check": True,
                    "isolated_channel": True,
                },
            }
            _write_json(cdir_j / "meta.json", meta_j)
            cells.append(meta_j)

            # 1-вызовный прямой SVG (#755)
            pr_svg = _one_shot_svg_prompt(plan_svg, E2E_PREVIEW_TEXT, mode, cfg)
            cid_s = f"e2e__{mode.value}__{lead_provider}-direct-svg"
            cdir_s = out / "cells" / cid_s
            _write_text(cdir_s / "input" / "plan.svg", plan_svg)
            _write_text(cdir_s / "input" / "prompt.txt", pr_svg)
            t0 = perf_counter()
            raw_s = ""
            err_s = None
            svg_ok = False
            key_s = f"prev-e2e-direct-svg-v2-{mode.value}-{lead_provider}"
            try:
                raw_s = journal(lead_provider, key_s, pr_svg)
                m = re.search(r"<svg[\s\S]*</svg>", raw_s, flags=re.IGNORECASE)
                svg_out = m.group(0) if m else raw_s
                svg_ok = "<svg" in svg_out.lower() and "</svg>" in svg_out.lower()
            except Exception as exc:  # noqa: BLE001
                err_s = f"{type(exc).__name__}: {exc}"
                svg_out = ""
            sec_s = round(perf_counter() - t0, 3)
            tr_s = [{
                "round": 1,
                "key": key_s,
                "prompt": pr_svg,
                "raw_reply": raw_s,
                "error": err_s,
                "svg_parsed": svg_ok,
                "seconds": sec_s,
                "call_record": journal.record(lead_provider, key_s),
            }]
            _write_json(cdir_s / "trace.json", tr_s)
            art_s = _render_artifacts(
                cdir_s,
                None,
                None,
                mode,
                cfg,
                raw_svg=svg_out if svg_ok else None,
                parse_error=err_s,
            )
            art_s["facadebench_status"] = "SVG_ONLY" if svg_ok else "REFUSAL"
            db_rows = diag.load_journal_rows(out / "calls.sqlite")
            timing_s = diag.build_cell_timing(
                cell_id=cid_s,
                experiment="e2e",
                provider=lead_provider,
                mode=mode.value,
                fmt="direct_svg",
                trace=tr_s,
                db_rows=db_rows,
                local_seconds=sec_s,
            )
            meta_s = {
                "cell_id": cid_s,
                "experiment": "e2e",
                "group": "direct_svg_755",
                "row_label": f"{lead_provider} · прямой SVG за 1 вызов (#755)",
                "provider": lead_provider,
                "model": SETTINGS["models"][lead_provider],
                "mode": mode.value,
                "format": "direct_svg",
                "house_id": E2E_PREVIEW_PLAN.stem,
                "status": art_s["facadebench_status"],
                "attempts": timing_s["attempts"],
                "seconds": timing_s["generation_seconds"],
                "timing": timing_s,
                "metrics": art_s,
                "fairness_checks": {
                    **blind_check,
                    "blind_svg_stripped": (
                        blind_check.get("svg_has_no_window_marker", True)
                        and blind_check.get("svg_has_no_unmerged_window_splits", True)
                    ),
                    "scale_provided": True,
                    "isolated_channel": True,
                },
            }
            _write_json(cdir_s / "meta.json", meta_s)
            cells.append(meta_s)


def _chain_edit_json_prompt(prev_sheet: FacadeSheet, edit_text: str) -> str:
    return (
        "Отредактируй существующий JSON-лист фасадов дома (формат FacadeSheet) "
        "строго по просьбе пользователя, сохранив все незатронутые поля и координаты окон, "
        "если правка их не касается.\n\n"
        f"Просьба пользователя:\n{edit_text}\n\n"
        f"Текущий FacadeSheet:\n{prev_sheet.model_dump_json()}\n\n"
        "Верни ровно один обновлённый валидный JSON-объект FacadeSheet "
        "без пояснений и без Markdown."
    )


def _run_edit_chain(  # noqa: C901 — цепочка правок (#756) по системам и ходам
    out: Path,
    cfg: Config,
    model: Any,
    pool: llm.Pool,
    lead_provider: str | None,
    journal: Journal | None,
    cells: list[dict],
    *,
    qwen_provider: diag.QwenStep1Provider | None = None,
) -> None:
    """Цепочка из 3 реплик (#756): правила (демо), обученная Qwen+GPT (#765) и внешняя LLM."""
    plan_svg = EDIT_CHAIN_PLAN.read_text(encoding="utf-8")
    systems: list[str] = ["rule"]
    if qwen_provider is not None:
        systems.append("qwen")
    if lead_provider and journal:
        systems.append(lead_provider)
    layout_cfg = cfg.models.layout.model_copy(
        update={"constrain": True, "attempts": ATTEMPTS, "best_of": 1, "wall_retry": False}
    )
    run_cfg = cfg.model_copy(
        update={"models": cfg.models.model_copy(update={"layout": layout_cfg})}
    )
    for sys_name in systems:
        prev_sheet: FacadeSheet | None = None
        for item in EDIT_CHAIN_TURNS:
            turn = item["turn"]
            text = item["text"]
            cid = f"edit_chain__t{turn}__{sys_name}"
            cdir = out / "cells" / cid
            _write_text(cdir / "input" / "plan.svg", plan_svg)
            _write_text(cdir / "input" / "prompt.txt", text)
            state_before = prev_sheet.spec.model_dump(mode="json") if prev_sheet else None
            if prev_sheet is not None:
                _write_text(
                    cdir / "input" / "spec.json", prev_sheet.spec.model_dump_json(indent=2)
                )
            t0 = perf_counter()
            sheet: FacadeSheet | None = None
            bare: FacadeSheet | None = None
            raw = ""
            err = None
            call_rec = None
            prompt_used = text
            step1_source = (
                "rule_stub"
                if sys_name == "rule"
                else (
                    qwen_provider.source
                    if sys_name == "qwen" and qwen_provider
                    else "external_llm"
                )
            )
            step1_model_ver = (
                "stub_edit"
                if sys_name == "rule"
                else (
                    qwen_provider.model_version
                    if sys_name == "qwen" and qwen_provider
                    else SETTINGS["models"].get(sys_name, sys_name)
                )
            )
            step1_sha = (
                qwen_provider.adapter_sha256 if sys_name == "qwen" and qwen_provider else None
            )
            step1_sec: float | None = None
            try:
                if sys_name in ("rule", "qwen"):
                    if turn > 1 and prev_sheet is None:
                        raise RuntimeError(
                            "Предыдущий ход завершился отказом — продолжение без подмены запрещено"
                        )
                    if sys_name == "rule":
                        s1 = edit.stub_edit(text, state_before or {}, run_cfg)
                        raw = s1.model_dump_json()
                        step1_sec = 0.0
                    else:
                        if qwen_provider is None:
                            raise RuntimeError("Провайдер Qwen не инициализирован")
                        pred = qwen_provider.predict(f"chain-t{turn}", text, state_before)
                        raw = pred.raw_reply
                        step1_sec = pred.seconds
                        if pred.parsed is None:
                            raise RuntimeError(
                                pred.error or "Qwen не вернул валидный Step1Response"
                            )
                        s1 = pred.parsed
                    if turn == 1 or prev_sheet is None:
                        req = pipeline.PlanRun(
                            plan=EDIT_CHAIN_PLAN.name, text=text, mode=Mode.WITH_OPENINGS
                        )
                        session = frontier_end._Session(
                            label=cid, native=True, answer=s1, model=model, cfg=run_cfg
                        )
                        with tempfile.TemporaryDirectory(prefix="chain-run-") as tmp_run:
                            rdir = Path(tmp_run)
                            tok = frontier_end.bridge.current.set(session)
                            try:
                                pipeline.generate(req, plan_svg, rdir, run_cfg)
                            finally:
                                frontier_end.bridge.current.reset(tok)
                            sheet = FacadeSheet.model_validate_json(
                                (rdir / pipeline.SHEET_JSON).read_text(encoding="utf-8")
                            )
                            bare = FacadeSheet.model_validate_json(
                                (rdir / pipeline.UNFOLD_JSON).read_text(encoding="utf-8")
                            )
                    else:
                        res = edit.apply_edit(prev_sheet, s1, run_cfg)
                        sheet = res.sheet
                        bare = None  # построится независимо из plan_svg
                else:
                    if journal is None:
                        raise RuntimeError("Нет журнала для внешней модели")
                    if turn == 1:
                        prompt_used = _one_shot_json_prompt(
                            plan_svg, text, Mode.WITH_OPENINGS, pool.shots[0].sheet, cfg
                        )
                    elif prev_sheet is None:
                        raise RuntimeError(
                            "Предыдущий ход завершился отказом — продолжение невозможно"
                        )
                    else:
                        prompt_used = _chain_edit_json_prompt(prev_sheet, text)
                    _write_text(cdir / "input" / "prompt.txt", prompt_used)
                    key = f"prev-chain-full-v2-t{turn}-{sys_name}"
                    raw = journal(sys_name, key, prompt_used)
                    call_rec = journal.record(sys_name, key)
                    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
                    sheet = FacadeSheet.model_validate_json(cleaned)
                    bare = None  # независимая проверка по plan_svg (#764)
            except Exception as exc:  # noqa: BLE001
                err = f"{type(exc).__name__}: {exc}"

            sec = round(perf_counter() - t0, 3)
            tr_c = [{
                "round": turn,
                "prompt": prompt_used,
                "raw_reply": raw,
                "error": err,
                "seconds": sec,
                "call_record": call_rec,
                "step1_source": step1_source,
                "step1_adapter_sha256": step1_sha,
                "state_before": state_before,
                "spec_after": sheet.spec.model_dump(mode="json") if sheet else None,
            }]
            _write_json(cdir / "trace.json", tr_c)
            art = _render_artifacts(
                cdir,
                sheet,
                bare,
                Mode.WITH_OPENINGS,
                cfg,
                text_prompt=text,
                parse_error=err if sheet is None else None,
                plan_svg=plan_svg,
            )
            if prev_sheet and sheet and item["kind"] == "edit_style":
                prev_wins = [
                    (f.side, round(e.x_m, 2), round(e.y_m, 2))
                    for f in prev_sheet.facades
                    for e in f.elements
                    if e.cls is ElementClass.WINDOW
                ]
                cur_wins = [
                    (f.side, round(e.x_m, 2), round(e.y_m, 2))
                    for f in sheet.facades
                    for e in f.elements
                    if e.cls is ElementClass.WINDOW
                ]
                art["windows_preserved_on_style_edit"] = prev_wins == cur_wins
            prev_sheet = sheet
            db_rows = diag.load_journal_rows(out / "calls.sqlite")
            timing_c = diag.build_cell_timing(
                cell_id=cid,
                experiment="edit_chain",
                provider=sys_name,
                mode=f"turn_{turn}",
                fmt="chain",
                trace=tr_c,
                db_rows=db_rows,
                local_seconds=sec if call_rec is None else None,
            )
            if step1_sec is not None and timing_c["step1_seconds"] is None:
                timing_c["step1_seconds"] = round(step1_sec, 3)
            status_c = (
                "PASS" if art["usable_sheet"] else ("REFUSAL" if not art["has_sheet"] else "FAIL")
            )
            meta = {
                "cell_id": cid,
                "experiment": "edit_chain",
                "group": sys_name,
                "row_label": f"{sys_name} · ход {turn} ({item['kind']})",
                "provider": sys_name,
                "model": step1_model_ver,
                "step1_source": step1_source,
                "step1_adapter_sha256": step1_sha,
                "mode": f"turn_{turn}",
                "format": "chain",
                "house_id": EDIT_CHAIN_PLAN.stem,
                "status": status_c,
                "attempts": timing_c["attempts"],
                "seconds": timing_c["generation_seconds"],
                "timing": timing_c,
                "metrics": art,
                "fairness_checks": {
                    "same_plan_and_turns": True,
                    "continues_own_state": True,
                    "independent_plan_check": True,
                    "full_system_not_step1_only": True,
                },
            }
            _write_json(cdir / "meta.json", meta)
            cells.append(meta)


def _step4_format_summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
    """Сводка по форматам Шага 4 (tokens vs json) среди внешних моделей после привязки (#760)."""
    summary: dict[str, dict[str, int]] = {}
    for fmt in ("tokens", "json"):
        snap_cells = [
            c
            for c in cells
            if c.get("experiment") == "step4"
            and c.get("provider") not in ("local-gpt", "local", "rule")
            and c.get("format") == fmt
            and c.get("cell_id", "").endswith("-snap1")
        ]
        summary[fmt] = {
            "total": len(snap_cells),
            "usable": sum(1 for c in snap_cells if (c.get("metrics") or {}).get("usable_sheet")),
            "facadebench_pass": sum(
                1
                for c in snap_cells
                if (c.get("metrics") or {}).get("facadebench_status") == "PASS"
            ),
            "validator_accepted": sum(
                1
                for c in snap_cells
                if (c.get("metrics") or {}).get("validator_accepted")
            ),
        }
    return summary


def _qwen_summary(cells: list[dict[str, Any]]) -> dict[str, Any]:
    """Агрегат строк с подтверждённой обученной Qwen, строго исключая rule_stub (#765)."""
    qwen_cells = [
        c for c in cells if c.get("step1_source") in ("qwen_lora", "qwen_pack")
    ]
    stub_cells = [c for c in cells if c.get("step1_source") == "rule_stub"]
    return {
        "confirmed_qwen_cells": len(qwen_cells),
        "confirmed_qwen_pass": sum(1 for c in qwen_cells if c.get("status") == "PASS"),
        "excluded_rule_stub_cells": len(stub_cells),
    }


def _build_manifest(
    out: Path,
    weights_info: dict[str, Any],
    providers: list[str],
    call_stats: dict[str, Any],
) -> dict[str, Any]:
    all_cells = sorted(
        (json.loads(p.read_text(encoding="utf-8")) for p in (out / "cells").glob("*/meta.json")),
        key=lambda item: item["cell_id"],
    )
    db_rows = diag.load_journal_rows(out / "calls.sqlite")
    series = diag.build_series_accounting(all_cells, db_rows)
    planning = diag.build_step4_planning(db_rows)
    return {
        "title": "gf#749 · Смотровая матрица 1 дома (val)",
        "house_id": VAL_HOUSE_ID,
        "split": "manual/val",
        "attempts_limit": ATTEMPTS,
        "weights": weights_info,
        "models": {
            p: {
                "model": SETTINGS["models"][p],
                "reasoning": SETTINGS.get("reasoning", {}).get(p),
            }
            for p in providers
            if p in SETTINGS["models"]
        },
        "isolation": {
            "codex": "--ephemeral --ignore-user-config -s read-only + пустая TemporaryDirectory",
            "gemini": (
                f"bb thread spawn --project {SETTINGS.get('gemini_project')} "
                "--new-environment personal (пустое окружение без AGENTS.md и репо)"
            ),
            "deepseek": "opencode run --standalone + permission=deny + пустая TemporaryDirectory",
        },
        "calls": call_stats,
        "series_accounting": series,
        "step4_planning": planning,
        "step4_format_summary": _step4_format_summary(all_cells),
        "qwen_summary": _qwen_summary(all_cells),
        "cells": all_cells,
    }


def recompute_preview(out: Path, cfg: Config) -> dict[str, Any]:  # noqa: C901 — офлайн-пересчёт всех типов ячеек
    """Пересчитать все сохранённые ячейки матрицы без сетевых вызовов (#760..#765).

    Исходные input/, calls.sqlite, trace.json и sheet.json сохраняются без изменений.
    """
    cells_root = out / "cells"
    if not cells_root.is_dir():
        raise Stop(f"Нет каталога ячеек для пересчёта: {cells_root}")
    db_rows = diag.load_journal_rows(out / "calls.sqlite")
    prev_manifest = (
        json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        if (out / "manifest.json").is_file()
        else {}
    )

    for meta_path in sorted(cells_root.glob("*/meta.json")):
        t_replay = perf_counter()
        cdir = meta_path.parent
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        cid = meta["cell_id"]
        exp = meta.get("experiment", "")
        prov = meta.get("provider", "")
        mode_str = meta.get("mode", "blind")
        fmt = meta.get("format", "")
        trace = (
            json.loads((cdir / "trace.json").read_text(encoding="utf-8"))
            if (cdir / "trace.json").is_file()
            else []
        )

        # Явная маркировка старых строк rule_stub (#765).
        row_label = str(meta.get("row_label") or "")
        if "step1_source" not in meta:
            if "stub-step1" in row_label or (exp == "edit_chain" and prov == "local"):
                meta["step1_source"] = "rule_stub"
            elif exp == "step1" and prov == "rule":
                meta["step1_source"] = "rule_stub"
            elif exp in ("e2e", "edit_chain", "step1") and prov in SETTINGS["models"]:
                meta["step1_source"] = "external_llm"

        if exp in ("step4", "e2e", "edit_chain"):
            mode = (
                Mode.WITH_OPENINGS
                if exp == "edit_chain"
                else (Mode.BLIND if mode_str == "blind" else Mode.WITH_OPENINGS)
            )
            sheet_path = cdir / "artifacts" / "sheet.json"
            raw_sheet_path = cdir / "artifacts" / "sheet_raw.json"
            bare_path = cdir / "input" / "bare.json"
            plan_svg_path = cdir / "input" / "plan.svg"
            raw_svg_path = cdir / "artifacts" / "raw.svg"
            prompt_path = cdir / "input" / "prompt.txt"

            sheet: FacadeSheet | None = None
            sheet_raw_dict: dict[str, Any] | None = None
            schema_errs: list[str] = []
            if sheet_path.is_file():
                sheet_text = sheet_path.read_text(encoding="utf-8")
                try:
                    sheet = FacadeSheet.model_validate_json(sheet_text)
                except ValidationError as exc:
                    sheet_raw_dict = json.loads(sheet_text)
                    lines_exc = str(exc).splitlines()
                    schema_errs.append(lines_exc[1].strip() if len(lines_exc) > 1 else str(exc))
            raw_sheet: FacadeSheet | None = None
            if raw_sheet_path.is_file():
                try:
                    raw_sheet = FacadeSheet.model_validate_json(
                        raw_sheet_path.read_text(encoding="utf-8")
                    )
                except ValidationError:
                    raw_sheet = None
            bare = (
                FacadeSheet.model_validate_json(bare_path.read_text(encoding="utf-8"))
                if bare_path.is_file()
                else None
            )
            plan_svg = (
                plan_svg_path.read_text(encoding="utf-8") if plan_svg_path.is_file() else None
            )
            raw_svg = raw_svg_path.read_text(encoding="utf-8") if raw_svg_path.is_file() else None
            text_prompt = (
                E2E_PREVIEW_TEXT
                if exp == "e2e"
                else (
                    EDIT_CHAIN_TURNS[int(mode_str.split("_")[1]) - 1]["text"]
                    if exp == "edit_chain" and mode_str.startswith("turn_")
                    else None
                )
            )
            last_tr = trace[-1] if trace else {}
            p_err = (
                last_tr.get("error")
                or last_tr.get("decode_error")
                or last_tr.get("transport_error")
            )
            # Для oneshot_json и edit_chain всегда проверяем по исходному plan_svg (#764).
            use_bare = None if (fmt in ("oneshot_json", "chain") and plan_svg) else bare
            if sheet is None and sheet_raw_dict is not None and use_bare is not None:
                # Лист на диске не прошёл строгую схему (напр. trim у Gemini JSON):
                # показываем и технический FacadeBench 0.2.1, и ошибку схемы/сборки (#760).
                fb = diag.eval_facadebench(sheet_raw_dict, use_bare, mode)
                prev_m = meta.get("metrics") or {}
                svg_err = prev_m.get("svg_error") or "; ".join(schema_errs)
                outcome = diag.classify_sheet_outcome(
                    has_sheet=True,
                    parse_error=None,
                    schema_errors=schema_errs,
                    validator_errors=last_tr.get("snapped_errors") or [],
                    facadebench_status=fb["status"],
                    svg_error=svg_err,
                    house3d_error=prev_m.get("house3d_error"),
                    has_svg=(cdir / "artifacts" / "sheet.svg").is_file(),
                    has_3d=(cdir / "artifacts" / "house3d.json").is_file(),
                )
                art = {
                    "has_sheet": True,
                    "has_svg": (cdir / "artifacts" / "sheet.svg").is_file(),
                    "has_3d": (cdir / "artifacts" / "house3d.json").is_file(),
                    "svg_error": svg_err,
                    "facadebench_raw_status": fb["status"],
                    "facadebench_status": fb["status"],
                    "hard_failed": fb["hard_failed"],
                    "soft_failed": fb["soft_failed"],
                    "windows": prev_m.get("windows", 0),
                    "doors": prev_m.get("doors", 0),
                    "walls": prev_m.get("walls", 0),
                    **outcome,
                }
                _write_json(
                    cdir / "artifacts" / "eval.json",
                    {"facadebench": fb, "outcome": outcome},
                )
            else:
                art = _render_artifacts(
                    cdir,
                    sheet,
                    use_bare,
                    mode,
                    cfg,
                    raw_sheet=raw_sheet,
                    raw_svg=raw_svg if fmt == "direct_svg" else None,
                    text_prompt=text_prompt,
                    parse_error=p_err if sheet is None else None,
                    schema_errors=schema_errs,
                    plan_svg=plan_svg if exp in ("e2e", "edit_chain") else None,
                )
            if fmt == "direct_svg":
                art["facadebench_status"] = "SVG_ONLY" if raw_svg else "REFUSAL"
                meta["status"] = art["facadebench_status"]
            else:
                meta["status"] = (
                    "PASS"
                    if art["usable_sheet"]
                    else ("REFUSAL" if not art["has_sheet"] else "FAIL")
                )
            meta["metrics"] = art

            # Проверяем blind-утечку на сохранённом plan.svg (#763).
            if mode is Mode.BLIND and plan_svg is not None:
                pr_text = prompt_path.read_text(encoding="utf-8") if prompt_path.is_file() else ""
                leak = _blind_leak_check(bare, pr_text, plan_svg)
                fc = dict(meta.get("fairness_checks") or {})
                fc.update(leak)
                fc["blind_svg_stripped"] = (
                    leak["svg_has_no_window_marker"]
                    and leak["svg_has_no_unmerged_window_splits"]
                )
                meta["fairness_checks"] = fc

        replay_sec = round(perf_counter() - t_replay, 3)
        timing = diag.build_cell_timing(
            cell_id=cid,
            experiment=exp,
            provider=prov,
            mode=mode_str,
            fmt=fmt,
            trace=trace,
            db_rows=db_rows,
            replay_seconds=replay_sec,
        )
        meta["attempts"] = timing["attempts"]
        meta["seconds"] = timing["generation_seconds"]
        meta["timing"] = timing
        _write_json(meta_path, meta)

    providers = list(prev_manifest.get("models") or SETTINGS["models"])
    weights_info = prev_manifest.get("weights") or {}
    call_stats = prev_manifest.get("calls") or {}
    manifest = _build_manifest(out, weights_info, providers, call_stats)
    _write_json(out / "manifest.json", manifest)
    return manifest


def estimate_budget(providers: list[str], lead_provider: str | None) -> dict[str, dict[str, int]]:
    """Верхняя граница внешних вызовов для 1 дома по всем ячейкам (включая повторы до 5)."""
    budget: dict[str, dict[str, int]] = {}
    for p in providers:
        # Шаг 4: 2 режима x 2 формата x (1 общая 1-я + до 4 обычных + до 4 с фидбэком) = 36 макс.
        s4_max = 2 * 2 * (1 + (ATTEMPTS - 1) + (ATTEMPTS - 1))
        # Шаг 1: 3 примера x 1 вызов = 3.
        s1_max = len(STEP1_PREVIEW_CASES)
        # Сквозной (#753 + #755) + цепочка (#756) только для ведущего провайдера:
        # Шаг 1 (1) + 2 режима x (2 этапа x 5 + 1-shot JSON + direct SVG) = 1 + 2*(10+1+1) = 25;
        # + цепочка 3 хода = 3.
        e2e_max = (1 + 2 * (2 * ATTEMPTS + 2)) if p == lead_provider else 0
        chain_max = len(EDIT_CHAIN_TURNS) if p == lead_provider else 0
        budget[p] = {
            "step4_max": s4_max,
            "step1_max": s1_max,
            "e2e_max": e2e_max,
            "chain_max": chain_max,
            "total_max": s4_max + s1_max + e2e_max + chain_max,
            "typical_if_valid_first": 4 + s1_max + (7 if p == lead_provider else 0) + chain_max,
        }
    return budget


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("plan", "run-local", "run-external", "run-all", "recompute", "prepare-qwen-pack"),
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--checkpoint", type=Path, default=CHAMPION_CHECKPOINT)
    parser.add_argument(
        "--qwen-pack", type=Path, default=None, help="Пакет ответов Qwen с GPU (#765)"
    )
    parser.add_argument(
        "--providers",
        nargs="+",
        choices=list(SETTINGS["models"]),
        default=list(SETTINGS["models"]),
    )
    parser.add_argument("--lead", default="codex", choices=list(SETTINGS["models"]))
    parser.add_argument("--max-calls", type=int, default=0)
    parser.add_argument("--skip-qwen", action="store_true")
    args = parser.parse_args(argv)

    cfg = config.load()
    if args.action == "prepare-qwen-pack":
        pack_file = args.out / "qwen.json"
        pack = diag.prepare_qwen_pack(
            pack_file,
            step1_cases=STEP1_PREVIEW_CASES,
            e2e_text=E2E_PREVIEW_TEXT,
            edit_chain_turns=EDIT_CHAIN_TURNS,
            edit_chain_plan_svg=EDIT_CHAIN_PLAN.read_text(encoding="utf-8"),
            cfg=cfg,
        )
        print(
            f"Пакет Qwen готов: {pack_file} ({len(pack['cases'])} кейсов, "
            f"adapter_sha256={pack['adapter_sha256'][:12]})"
        )
        return 0

    if args.action == "recompute":
        manifest = recompute_preview(args.out, cfg)
        print(
            f"Пересчёт без сети завершён: {len(manifest['cells'])} ячеек, "
            f"форматы шага 4: {json.dumps(manifest['step4_format_summary'], ensure_ascii=False)}"
        )
        return 0

    layout_settings = cfg.models.layout.model_copy(
        update={"checkpoint": args.checkpoint, "attempts": ATTEMPTS}
    )
    cfg = cfg.model_copy(
        update={"models": cfg.models.model_copy(update={"layout": layout_settings})}
    )

    weights_info = check_champion_weights(cfg, args.checkpoint)
    budget = estimate_budget(args.providers, args.lead if args.lead in args.providers else None)
    max_per_provider = max((b["total_max"] for b in budget.values()), default=0)

    print("Веса Шага 4:", json.dumps(weights_info, ensure_ascii=False))
    print("Модели:", json.dumps(
        {p: {"model": SETTINGS["models"][p], "reasoning": SETTINGS.get("reasoning", {}).get(p)}
         for p in args.providers},
        ensure_ascii=False,
    ))
    print("Смета (верхняя граница на 1 дом по всем ячейкам):")
    print(json.dumps(budget, ensure_ascii=False, indent=2))

    if args.action == "plan":
        return 0

    # Проверка весов/пакета Qwen ДО первого внешнего вызова (#765).
    qwen_provider: diag.QwenStep1Provider | None = None
    if not args.skip_qwen:
        qwen_provider = diag.QwenStep1Provider(
            pack_path=args.qwen_pack, require_available=True
        )

    val_houses = calibrate.houses(Source.MANUAL, Split.VAL, 0, cfg)
    test_houses = calibrate.houses(Source.MANUAL, Split.TEST, 0, cfg)
    if VAL_HOUSE_ID not in val_houses or VAL_HOUSE_ID in test_houses:
        raise Stop(f"Дом {VAL_HOUSE_ID} должен быть в manual/val и не в manual/test")
    val_house = val_houses[VAL_HOUSE_ID]

    model = frontier_layout.local_model(cfg)
    args.out.mkdir(parents=True, exist_ok=True)
    cells: list[dict] = []

    if args.action == "run-local":
        _run_step4_local(args.out, cfg, val_house, VAL_HOUSE_ID, model, cells)
        _run_step1(
            args.out,
            cfg,
            [],
            None,
            cells,
            include_qwen=qwen_provider is not None,
            qwen_provider=qwen_provider,
        )
        _run_e2e_preview(
            args.out,
            cfg,
            model,
            llm.Pool([]),
            None,
            None,
            cells,
            include_qwen=qwen_provider is not None,
            qwen_provider=qwen_provider,
        )
        _run_edit_chain(
            args.out, cfg, model, llm.Pool([]), None, None, cells, qwen_provider=qwen_provider
        )
        call_stats: dict[str, Any] = {}
    elif args.action == "run-external":
        if args.max_calls < max_per_provider:
            raise Stop(
                f"Для run-external укажите явное разрешение --max-calls {max_per_provider}"
            )
        pool = llm.Pool.load(cfg)
        models = {p: SETTINGS["models"][p] for p in args.providers}
        with Journal(args.out, models, args.max_calls) as journal:
            _run_step4_external(
                args.out, cfg, val_house, VAL_HOUSE_ID, args.providers, journal, pool, cells
            )
            _run_step1(
                args.out, cfg, args.providers, journal, cells, include_qwen=False
            )
            lead = args.lead if args.lead in args.providers else args.providers[0]
            _run_e2e_preview(
                args.out,
                cfg,
                model,
                pool,
                lead,
                journal,
                cells,
                include_qwen=qwen_provider is not None,
                qwen_provider=qwen_provider,
            )
            _run_edit_chain(
                args.out, cfg, model, pool, lead, journal, cells, qwen_provider=qwen_provider
            )
            call_stats = journal.stats()
    else:
        if args.max_calls < max_per_provider:
            raise Stop(
                f"Для run-all укажите явное разрешение --max-calls {max_per_provider}"
            )
        pool = llm.Pool.load(cfg)
        models = {p: SETTINGS["models"][p] for p in args.providers}
        with Journal(args.out, models, args.max_calls) as journal:
            _run_step4_local(args.out, cfg, val_house, VAL_HOUSE_ID, model, cells)
            _run_step4_external(
                args.out, cfg, val_house, VAL_HOUSE_ID, args.providers, journal, pool, cells
            )
            _run_step1(
                args.out,
                cfg,
                args.providers,
                journal,
                cells,
                include_qwen=qwen_provider is not None,
                qwen_provider=qwen_provider,
            )
            lead = args.lead if args.lead in args.providers else args.providers[0]
            _run_e2e_preview(
                args.out,
                cfg,
                model,
                pool,
                lead,
                journal,
                cells,
                include_qwen=qwen_provider is not None,
                qwen_provider=qwen_provider,
            )
            _run_edit_chain(
                args.out, cfg, model, pool, lead, journal, cells, qwen_provider=qwen_provider
            )
            call_stats = journal.stats()

    manifest = _build_manifest(args.out, weights_info, args.providers, call_stats)
    _write_json(args.out / "manifest.json", manifest)
    print(f"Готово: {len(manifest['cells'])} ячеек сохранено в {args.out}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Stop, ValueError, RuntimeError, OSError) as exc:
        sys.exit(f"Остановлено: {exc}")
