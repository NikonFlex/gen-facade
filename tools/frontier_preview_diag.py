"""Диагностика и проверки честности смотровой матрицы LLM (gf#760..gf#765).

Содержит чистые автономные функции без сетевых вызовов:
- gf#760: единое задание FacadeBench 0.2.1 (как в tools/dev_measure.task) и разделение
  ошибок разбора, схемы/материалов, внутреннего валидатора, FacadeBench и сборки SVG/3D.
- gf#761: восстановление попыток, call_ids, длительностей и расходов по calls.sqlite без
  двойного учёта общих шагов и устаревших проб, плюс сводка планирования шага 4.
- gf#762: отделение ошибки дискретизации проёмов на сетку 0.05 м от ошибок раскладки модели
  до привязки (для GPT и внешних LLM в обоих форматах).
- gf#763: каноническая очистка blind SVG со слиянием сегментов стен на месте окон и
  структурной проверкой утечки координат.
- gf#764: извлечение правил схемы FacadeSheet и масштаба SVG-плана для одновызовных промптов,
  независимая проверка габаритов/проёмов по исходному плану и покрытие прямого SVG.
- gf#765: строгий провайдер Шага 1 (обученная Qwen или проверенный GPU-пакет) без скрытой
  подмены правилами (edit.stub_edit) и с явной проверкой версии весов и состояния.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import facadebench
from facadebench.core import Status
from genfacade import edit, pipeline
from genfacade.config import Config
from genfacade.models import step1_lora
from genfacade.models.step1_schema import DoorKind, Step1Response
from genfacade.plan.preprocess import ENTRANCE_WIDTH_M
from genfacade.schema import (
    DOOR_OPENING_KINDS,
    BuildingType,
    Element,
    ElementClass,
    FacadeSheet,
    FixedField,
    HouseTrim,
    Mode,
    OpeningKind,
    PaletteRole,
    RoofKind,
    VariantKind,
    WindowGrid,
    ZoneRole,
)
from genfacade.train import tokens
from tools import dev_measure, frontier_text
from tools.frontier_calls import SETTINGS, Channel, State, Stop

SVG_NS = "http://www.w3.org/2000/svg"
GRID_TOL_M = 1e-6
PLAN_DIM_TOL_M = 0.05
EXP_E2E = "e2e"
LOCAL_PROVIDERS = frozenset({"local", "local-gpt", "rule", "qwen"})
LOCAL_STEP4_PROVIDERS = frozenset({"local", "local-gpt"})
FMT_CASING_WORD = "casing"
FMT_COLOR_WORD = "color"


# ---------------------------------------------------------------------------
# gf#760: FacadeBench 0.2.1 (#724 task) + разделение ошибок схемы и сборки
# ---------------------------------------------------------------------------

def eval_facadebench(
    sheet: FacadeSheet | dict[str, Any], bare: FacadeSheet, mode: Mode
) -> dict[str, Any]:
    """Независимая оценка FacadeBench 0.2.1 с ограничениями окон #724 из исходного bare."""
    brief = dev_measure.task(bare, mode.value)
    payload = sheet.model_dump(mode="json") if isinstance(sheet, FacadeSheet) else sheet
    rep = facadebench.evaluate(payload, task=brief, profile="0.2.1")
    checks = []
    hard_failed, soft_failed = [], []
    for defn in rep.definitions:
        out = rep.checks[defn.id]
        st = out.status.value
        if out.status is Status.FAIL:
            (hard_failed if defn.hard else soft_failed).append(defn.id)
        checks.append({
            "id": defn.id,
            "hard": defn.hard,
            "status": st,
            "message": getattr(out, "message", "") or "",
        })
    return {
        "profile": rep.profile,
        "status": rep.status.value,
        "hard_failed": hard_failed,
        "soft_failed": soft_failed,
        "total_checks": len(checks),
        "checks": checks,
        "task_source": "independent_bare_input_724",
        "task_constraints": {
            "min_windows": brief.min_windows,
            "window_floors": list(brief.window_floors or []),
            "floor_edges": list(brief.floor_edges or []),
        },
    }


def check_material_roles(sheet: FacadeSheet) -> list[str]:
    """Проверить, что все роли материалов в элементах и зонах объявлены в spec.materials."""
    known = {m.id for m in sheet.spec.materials}
    issues: list[str] = []
    for fi, facade in enumerate(sheet.facades):
        for elem in facade.elements:
            if elem.material is not None and elem.material not in known:
                issues.append(
                    f"material_missing: side={fi} element={elem.id} role={elem.material!r}"
                )
        for zi, zone in enumerate(facade.zones):
            if zone.material not in known:
                issues.append(
                    f"material_missing: side={fi} zone={zi} role={zone.material!r}"
                )
    return issues


def classify_sheet_outcome(
    *,
    has_sheet: bool,
    parse_error: str | None,
    schema_errors: list[str],
    validator_errors: list[str] | None,
    facadebench_status: str,
    svg_error: str | None,
    house3d_error: str | None,
    has_svg: bool,
    has_3d: bool,
    plan_geometry_errors: list[str] | None = None,
) -> dict[str, Any]:
    """Разделить отказ разбора, ошибки схемы, внутренний валидатор, FacadeBench и сборку."""
    assembly_errors = [
        err for err in (svg_error, house3d_error) if err
    ]
    plan_errs = list(plan_geometry_errors or [])
    validator_accepted = (
        has_sheet and validator_errors is not None and len(validator_errors) == 0
    )
    assembly_ok = has_sheet and has_svg and has_3d and not assembly_errors
    usable_sheet = (
        has_sheet
        and not parse_error
        and not schema_errors
        and facadebench_status == "PASS"
        and assembly_ok
        and not plan_errs
    )
    if not has_sheet:
        stage_status = "PARSE_ERROR" if parse_error else "REFUSAL"
    elif schema_errors:
        stage_status = "SCHEMA_ERROR"
    elif plan_errs:
        stage_status = "PLAN_MISMATCH"
    elif facadebench_status != "PASS":
        stage_status = "FACADEBENCH_FAIL"
    elif not assembly_ok:
        stage_status = "ASSEMBLY_ERROR"
    else:
        stage_status = "USABLE"
    return {
        "parse_error": parse_error,
        "schema_errors": list(schema_errors),
        "validator_accepted": validator_accepted,
        "validator_errors": list(validator_errors) if validator_errors is not None else [],
        "retry_stop_criterion": "internal_validator_zero_errors",
        "facadebench_status": facadebench_status,
        "assembly_ok": assembly_ok,
        "assembly_errors": assembly_errors,
        "plan_geometry_errors": plan_errs,
        "usable_sheet": usable_sheet,
        "outcome_stage": stage_status,
    }


# ---------------------------------------------------------------------------
# gf#761: Восстановление попыток, call_ids, времени и расходов по calls.sqlite
# ---------------------------------------------------------------------------

def load_journal_rows(db_path: Path) -> dict[tuple[str, str], dict[str, Any]]:
    """Прочитать все записи calls.sqlite без обращения к сети."""
    if not db_path.is_file():
        return {}
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM calls ORDER BY rowid").fetchall()
    finally:
        conn.close()
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        res = json.loads(row["result"]) if row["result"] else None
        out[(row["provider"], row["id"])] = {
            "provider": row["provider"],
            "key": row["id"],
            "model": row["model"],
            "started": row["started"],
            "seconds": row["seconds"],
            "state": row["state"],
            "usage": res.get("usage") if isinstance(res, dict) else None,
            "reported_cost": res.get("reported_cost") if isinstance(res, dict) else None,
            "error": res.get("error") if isinstance(res, dict) else None,
            "result": res,
        }
    return out


def _sum_usage(records: list[dict[str, Any]]) -> dict[str, int] | None:
    totals: Counter[str] = Counter()
    for rec in records:
        usage = rec.get("usage")
        if not isinstance(usage, dict):
            continue
        for key, val in usage.items():
            if isinstance(val, int):
                totals[key] += val
            elif key == "cache" and isinstance(val, dict):
                for ck, cv in val.items():
                    if isinstance(cv, int):
                        totals[f"cache_{ck}"] += cv
    return dict(totals) or None


def _sum_cost(records: list[dict[str, Any]]) -> float | None:
    if not records:
        return None
    costs = [r.get("reported_cost") for r in records]
    known = [float(c) for c in costs if c is not None]
    return round(sum(known), 6) if len(known) == len(costs) else None


def _first_present(
    provider: str,
    candidates: tuple[str, ...],
    db_rows: dict[tuple[str, str], dict[str, Any]],
) -> list[tuple[str, str]]:
    for key in candidates:
        if (provider, key) in db_rows:
            return [(provider, key)]
    return []


def layout_call_prefix(mode: str, slug: str) -> str:
    tag = "blind-v2" if mode == Mode.BLIND else mode
    return f"prev-e2e-{tag}-{slug}"


def _layout_keys(provider, mode, slug, db_rows):
    # До удаления разрывов окон префикс blind был без версии. Серии не смешиваем.
    for prefix in dict.fromkeys((layout_call_prefix(mode, slug), f"prev-e2e-{mode}-{slug}")):
        pattern = re.compile(re.escape(prefix) + r"-(\d+)")
        keys = [pair for pair in db_rows if pair[0] == provider and pattern.fullmatch(pair[1])]
        if keys:
            return sorted(keys, key=lambda pair: int(pair[1].rsplit("-", 1)[1]))
    return []


def _external_step1(cell_id: str) -> str | None:
    # Формат сохранённого идентификатора матрицы — e2e__режим__шаг1-шаг4.
    source, _, _ = cell_id.rpartition("__")[2].partition("-")
    return source if source in SETTINGS["models"] else None


def resolve_e2e_call_keys(
    cell_id: str,
    provider: str,
    mode: str,
    fmt: str,
    db_rows: dict[tuple[str, str], dict[str, Any]],
) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """Найти (step1_keys, stage_keys) в calls.sqlite для сквозной ячейки."""
    if fmt == "oneshot_json":
        return [], _first_present(
            provider,
            (
                f"prev-e2e-oneshot-json-v4-{mode}-{provider}",
                f"prev-e2e-oneshot-json-v3-{mode}-{provider}",
                f"prev-e2e-oneshot-json-v2-{mode}-{provider}",
                f"prev-e2e-oneshot-json-{mode}-{provider}",
            ),
            db_rows,
        )
    if fmt == "direct_svg":
        return [], _first_present(
            provider,
            (
                f"prev-e2e-direct-svg-v2-{mode}-{provider}",
                f"prev-e2e-direct-svg-{mode}-{provider}",
            ),
            db_rows,
        )
    if fmt != "pipeline":
        return [], []

    parts = cell_id.split("__")
    slug = parts[2] if len(parts) >= 3 else ""
    s1_prov = _external_step1(cell_id)
    step1_keys = (
        [(s1_prov, f"prev-e2e-s1-{s1_prov}")]
        if s1_prov
        and (s1_prov, f"prev-e2e-s1-{s1_prov}") in db_rows
        else []
    )
    if provider in LOCAL_STEP4_PROVIDERS:
        return step1_keys, []
    return step1_keys, _layout_keys(provider, mode, slug, db_rows)


def _blocked_turn(trace: list[dict[str, Any]]) -> bool:
    if not trace:
        return False
    turn = trace[0]
    if "blocked_by_previous" in turn:
        return turn["blocked_by_previous"]
    # Сохранённые до gf#770 ходы записывали входное состояние, но ещё не флаг.
    return (
        turn.get("round", 0) > 1 and "state_before" in turn
        and turn["state_before"] is None and not turn.get("call_record")
        and not turn.get("raw_reply")
    )


def _pipeline_traceable(cell_id, provider, step1_pairs, stage_pairs):
    if _external_step1(cell_id) and not step1_pairs:
        return False
    if provider in LOCAL_STEP4_PROVIDERS:
        return True
    return bool(stage_pairs) and all(
        key.rpartition("-")[2] == str(index)
        for index, (_, key) in enumerate(stage_pairs, 1)
    )


def _trace_pairs(trace, provider):
    pairs = []
    for item in trace:
        record = item.get("call_record")
        if record and record.get("provider") and record.get("key"):
            pairs.append((record["provider"], record["key"]))
        elif item.get("key") and provider not in LOCAL_PROVIDERS:
            pairs.append((provider, item["key"]))
    return list(dict.fromkeys(pairs))


def build_cell_timing(
    *,
    cell_id: str,
    experiment: str,
    provider: str,
    mode: str,
    fmt: str,
    trace: list[dict[str, Any]],
    db_rows: dict[tuple[str, str], dict[str, Any]],
    local_seconds: float | None = None,
    replay_seconds: float | None = None,
) -> dict[str, Any]:
    """Построить честный паспорт попыток, call_ids и длительностей ячейки по журналу."""
    step1_pairs: list[tuple[str, str]] = []
    stage_pairs = _trace_pairs(trace, provider)

    # Для сквозных ячеек добираем step1 и step4 вызовы из calls.sqlite.
    if experiment == EXP_E2E:
        s1_found, s4_found = resolve_e2e_call_keys(cell_id, provider, mode, fmt, db_rows)
        step1_pairs = s1_found
        if s4_found and not stage_pairs:
            stage_pairs = s4_found

    s1_recs = [db_rows[p] for p in step1_pairs if p in db_rows]
    stage_recs = [db_rows[p] for p in stage_pairs if p in db_rows]
    all_recs = s1_recs + stage_recs

    step1_sec = (
        round(sum(float(r["seconds"] or 0.0) for r in s1_recs), 3) if s1_recs else None
    )
    stage_sec = (
        round(sum(float(r["seconds"] or 0.0) for r in stage_recs), 3)
        if stage_recs
        else None
    )
    blocked = experiment == "edit_chain" and _blocked_turn(trace)
    if blocked:
        generation_sec = 0.0
    elif experiment == EXP_E2E and fmt == "pipeline" and provider in LOCAL_STEP4_PROVIDERS:
        generation_sec = local_seconds
    elif stage_sec is None:
        # Локальная модель или нет внешних записей в sqlite.
        trace_sum = round(sum(float(it.get("seconds") or 0.0) for it in trace), 3)
        generation_sec = trace_sum
    else:
        generation_sec = stage_sec

    total_request_sec = (
        round((step1_sec or 0.0) + (stage_sec or 0.0), 3)
        if (step1_sec is not None or stage_sec is not None)
        else generation_sec
    )
    attempts = len(stage_recs) if (experiment == EXP_E2E and stage_recs) else max(len(trace), 1)
    call_ids = [k for _, k in (step1_pairs + stage_pairs)]
    stage_call_ids = [k for _, k in stage_pairs]
    step1_call_ids = [k for _, k in step1_pairs]
    failed_calls = sum(1 for r in all_recs if r.get("state") == State.FAILED)
    pending_calls = sum(1 for r in all_recs if r.get("state") == State.PENDING)
    if blocked:
        attempts = 0
    if experiment == EXP_E2E and fmt == "pipeline":
        all_traceable = _pipeline_traceable(cell_id, provider, step1_pairs, stage_pairs)
    else:
        all_traceable = blocked or provider in LOCAL_PROVIDERS or bool(stage_pairs)
    all_traceable = all_traceable and len(all_recs) == len(call_ids)

    return {
        "attempts": attempts,
        "blocked_by_previous": blocked,
        "call_ids": call_ids,
        "step1_call_ids": step1_call_ids,
        "stage_call_ids": stage_call_ids,
        "step1_seconds": step1_sec,
        "stage_seconds": stage_sec,
        "inference_seconds": trace[0].get("inference_seconds") if trace else None,
        "generation_seconds": generation_sec,
        "total_request_seconds": total_request_sec,
        "local_processing_seconds": round(local_seconds, 3) if local_seconds is not None else None,
        "replay_seconds": round(replay_seconds, 3) if replay_seconds is not None else None,
        "usage": _sum_usage(all_recs),
        "reported_cost": _sum_cost(all_recs),
        "failed_calls": failed_calls,
        "pending_calls": pending_calls,
        "all_calls_traceable": all_traceable,
    }


def build_series_accounting(
    cells: list[dict[str, Any]],
    db_rows: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Посчитать честные итоги серии с дедупликацией общих вызовов и отделением устаревших."""
    active_pairs: set[tuple[str, str]] = set()
    pair_usage_count: Counter[tuple[str, str]] = Counter()
    for cell in cells:
        timing = cell.get("timing") or {}
        prov = cell.get("provider", "")
        for cid in timing.get("step1_call_ids") or []:
            for p_k in db_rows:
                if p_k[1] == cid:
                    active_pairs.add(p_k)
                    pair_usage_count[p_k] += 1
        for cid in timing.get("stage_call_ids") or []:
            if (prov, cid) in db_rows:
                active_pairs.add((prov, cid))
                pair_usage_count[(prov, cid)] += 1

    obsolete_pairs = sorted(set(db_rows) - active_pairs)
    by_provider: dict[str, dict[str, Any]] = {}
    provs = sorted({p for p, _ in active_pairs})
    for prov in provs:
        recs = [db_rows[pk] for pk in sorted(active_pairs) if pk[0] == prov]
        lats = sorted(float(r["seconds"]) for r in recs if r.get("seconds") is not None)
        by_provider[prov] = {
            "unique_calls": len(recs),
            "total_seconds": round(sum(lats), 3),
            "p50_seconds": round(statistics.median(lats), 3) if lats else None,
            "p95_seconds": (
                round(lats[math.ceil(0.95 * len(lats)) - 1], 3) if lats else None
            ),
            "failed": sum(1 for r in recs if r.get("state") == State.FAILED),
            "pending": sum(1 for r in recs if r.get("state") == State.PENDING),
            "usage": _sum_usage(recs),
            "reported_cost": _sum_cost(recs),
            "reused_calls": [
                {"key": k, "used_in_cells": cnt}
                for (p, k), cnt in sorted(pair_usage_count.items())
                if p == prov and cnt > 1
            ],
        }

    # Доля внешних строк с полной трассировкой до calls.sqlite (датчик gf#761).
    ext_cells = [
        c for c in cells
        if (c.get("provider") not in LOCAL_PROVIDERS or c.get("step1_source") == "external_llm")
        and not (c.get("timing") or {}).get("blocked_by_previous")
    ]
    traceable = sum(1 for c in ext_cells if (c.get("timing") or {}).get("all_calls_traceable"))

    return {
        "unique_active_calls": len(active_pairs),
        "by_provider": by_provider,
        "obsolete_calls": [
            {
                "provider": p,
                "key": k,
                "seconds": round(float(db_rows[(p, k)]["seconds"] or 0.0), 3),
                "state": db_rows[(p, k)]["state"],
            }
            for p, k in obsolete_pairs
        ],
        "external_cells_total": len(ext_cells),
        "external_cells_traceable": traceable,
        "traceable_ratio": round(traceable / len(ext_cells), 4) if ext_cells else 1.0,
    }


def build_step4_planning(
    db_rows: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, Any]:
    """Выделить шаг 4 по каналу, формату и режиму для планирования пилота + оценка DeepSeek."""
    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    pat = re.compile(r"^prev-s4-[^-]+-\d+-(blind|with_openings)-(tokens|json)-")
    for (prov, key), rec in db_rows.items():
        m = pat.match(key)
        if not m:
            continue
        mode, fmt = m.group(1), m.group(2)
        model_cfg = f"{rec.get('model')}@{SETTINGS.get('reasoning', {}).get(prov) or 'default'}"
        groups[(prov, model_cfg, fmt, mode)].append(rec)

    rows = []
    for (prov, model_cfg, fmt, mode), recs in sorted(groups.items()):
        lats = sorted(float(r["seconds"]) for r in recs if r.get("seconds") is not None)
        rows.append({
            "provider": prov,
            "model_config": model_cfg,
            "format": fmt,
            "mode": mode,
            "n": len(recs),
            "min_seconds": round(min(lats), 3) if lats else None,
            "p50_seconds": round(statistics.median(lats), 3) if lats else None,
            "max_seconds": round(max(lats), 3) if lats else None,
            "total_seconds": round(sum(lats), 3),
            "usage": _sum_usage(recs),
            "reported_cost": _sum_cost(recs),
        })

    # Отдельная оценка влияния длинных reasoning-ответов DeepSeek Flash High.
    ds_s4 = [
        rec
        for (prov, key), rec in db_rows.items()
        if prov == Channel.DEEPSEEK and key.startswith("prev-s4-")
    ]
    ds_reasoning_tokens = 0
    ds_output_tokens = 0
    ds_seconds = 0.0
    for rec in ds_s4:
        u = rec.get("usage") or {}
        ds_reasoning_tokens += int(u.get("reasoning", 0) or 0)
        ds_output_tokens += int(u.get("output", 0) or 0)
        ds_seconds += float(rec.get("seconds") or 0.0)

    return {
        "by_channel_format_mode": rows,
        "deepseek_reasoning_impact": {
            "step4_calls": len(ds_s4),
            "total_seconds": round(ds_seconds, 3),
            "reasoning_tokens": ds_reasoning_tokens,
            "output_tokens": ds_output_tokens,
            "reasoning_to_output_ratio": (
                round(ds_reasoning_tokens / ds_output_tokens, 2) if ds_output_tokens else None
            ),
            "note": (
                "Смена уровня рассуждений (например #high -> #medium) учитывается как "
                "отдельная конфигурация на val."
            ),
        },
    }


# ---------------------------------------------------------------------------
# gf#762: Отделение ошибки дискретизации проёмов (0.05 м) от ошибок модели
# ---------------------------------------------------------------------------

def _opening_class(kind: OpeningKind) -> ElementClass:
    return ElementClass.DOOR if kind in DOOR_OPENING_KINDS else ElementClass.WINDOW


def _element_floor(elem: Element, bare: FacadeSheet) -> int:
    if elem.floor is not None:
        return elem.floor
    edges = bare.spec.floor_levels()
    cy = elem.y_m + elem.h_m / 2.0
    for idx in range(len(edges) - 1):
        if edges[idx] - 0.05 <= cy <= edges[idx + 1] + 0.05:
            return idx + 1
    return 1


def _match_openings_on_side(
    expected: list[dict[str, Any]],
    candidates: list[Element],
) -> list[tuple[dict[str, Any], Element | None]]:
    """Однозначное жадное 1-к-1 сопоставление проёмов одного класса на стороне."""
    unused = list(range(len(candidates)))
    pairs: list[tuple[dict[str, Any], Element | None]] = []
    for exp in expected:
        best_idx = None
        best_dist = float("inf")
        for idx in unused:
            el = candidates[idx]
            dist = abs(el.x_m - exp["encoded_x_m"]) + abs(el.w_m - exp["encoded_width_m"])
            if dist < best_dist:
                best_dist = dist
                best_idx = idx
        if best_idx is not None:
            unused.remove(best_idx)
            pairs.append((exp, candidates[best_idx]))
        else:
            pairs.append((exp, None))
    return pairs


def _classify_opening_pair(
    exp: dict[str, Any],
    raw_el: Element | None,
    snap_el: Element | None,
    raw_sheet: FacadeSheet,
    side_idx: int,
    cls_val: str,
) -> tuple[dict[str, Any], str]:
    entry = dict(exp)
    snap_info = (
        {"x_m": round(snap_el.x_m, 6), "width_m": round(snap_el.w_m, 6)}
        if snap_el
        else None
    )
    entry["snapped_answer"] = snap_info
    if raw_el is None:
        moved = [
            fi
            for fi, f in enumerate(raw_sheet.facades)
            if fi != side_idx and any(e.cls.value == cls_val for e in f.elements)
        ]
        entry["raw_answer"] = None
        entry["classification"] = "missing_opening"
        if moved:
            entry["note"] = f"отсутствует на стороне {side_idx}; найдено на сторонах {moved}"
        return entry, "missing_opening"

    dx_enc = abs(raw_el.x_m - exp["encoded_x_m"])
    dw_enc = abs(raw_el.w_m - exp["encoded_width_m"])
    dx_raw = abs(raw_el.x_m - exp["raw_x_m"])
    dw_raw = abs(raw_el.w_m - exp["raw_width_m"])
    entry["raw_answer"] = {
        "x_m": round(raw_el.x_m, 6),
        "width_m": round(raw_el.w_m, 6),
        "dx_vs_encoded_m": round(dx_enc, 6),
        "dw_vs_encoded_m": round(dw_enc, 6),
        "dx_vs_raw_m": round(dx_raw, 6),
        "dw_vs_raw_m": round(dw_raw, 6),
    }
    if dx_raw <= GRID_TOL_M and dw_raw <= GRID_TOL_M:
        cls_name = "exact_raw"
    elif dx_enc <= GRID_TOL_M and dw_enc <= GRID_TOL_M:
        cls_name = "grid_quantization_only"
    else:
        cls_name = "model_position_or_size_error"
    entry["classification"] = cls_name
    return entry, cls_name


def _collect_given_openings(
    bare: FacadeSheet, mode: Mode, cfg: Config
) -> list[dict[str, Any]]:
    tcfg = cfg.tokens
    out: list[dict[str, Any]] = []
    for side_idx, facade in enumerate(bare.facades):
        for o_idx, op in enumerate(facade.side.openings):
            if not tokens.given(op.kind, mode):
                continue
            x_u = tokens.units(op.x_m, tcfg)
            w_u = tokens.units(op.x_m + op.width_m, tcfg) - x_u
            enc_x, enc_w = tokens.metres(x_u, tcfg), tokens.metres(w_u, tcfg)
            out.append({
                "side_index": side_idx,
                "opening_index": o_idx,
                "kind": op.kind.value,
                "cls": _opening_class(op.kind).value,
                "floor": 1,
                "raw_x_m": round(op.x_m, 6),
                "raw_width_m": round(op.width_m, 6),
                "prompt_x_units": x_u,
                "prompt_width_units": w_u,
                "grid_step_m": tcfg.grid_m,
                "encoded_x_m": enc_x,
                "encoded_width_m": enc_w,
                "expected_quantization_dx_m": round(abs(enc_x - op.x_m), 6),
                "expected_quantization_dw_m": round(abs(enc_w - op.width_m), 6),
            })
    return out


def diagnose_discretization(
    bare: FacadeSheet,
    raw_sheet: FacadeSheet | None,
    snapped_sheet: FacadeSheet | None,
    mode: Mode,
    cfg: Config,
) -> dict[str, Any]:
    """Сравнить сырой ответ с реально закодированным условием на сетке 0.05 м."""
    tcfg = cfg.tokens
    given_openings = _collect_given_openings(bare, mode, cfg)

    if raw_sheet is None:
        return {
            "mode": mode.value,
            "grid_step_m": tcfg.grid_m,
            "given_openings_count": len(given_openings),
            "items": [],
            "counts": {
                "exact_raw": 0,
                "grid_quantization_only": 0,
                "model_position_or_size_error": 0,
                "missing_opening": len(given_openings),
            },
            "all_presnap_errors_explained_by_grid": False,
        }

    items: list[dict[str, Any]] = []
    counts: Counter[str] = Counter()
    by_side_cls: dict[tuple[int, str], list[dict[str, Any]]] = defaultdict(list)
    for exp in given_openings:
        by_side_cls[(exp["side_index"], exp["cls"])].append(exp)

    for (side_idx, cls_val), exp_list in sorted(by_side_cls.items()):
        raw_cands = (
            [
                e
                for e in raw_sheet.facades[side_idx].elements
                if e.cls.value == cls_val and _element_floor(e, bare) == 1
            ]
            if side_idx < len(raw_sheet.facades)
            else []
        )
        snap_cands = (
            [
                e
                for e in snapped_sheet.facades[side_idx].elements
                if e.cls.value == cls_val and _element_floor(e, bare) == 1
            ]
            if snapped_sheet is not None and side_idx < len(snapped_sheet.facades)
            else []
        )
        raw_pairs = _match_openings_on_side(exp_list, raw_cands)
        snap_pairs = _match_openings_on_side(exp_list, snap_cands)
        for (exp, raw_el), (_, snap_el) in zip(raw_pairs, snap_pairs, strict=True):
            entry, cls_name = _classify_opening_pair(
                exp, raw_el, snap_el, raw_sheet, side_idx, cls_val
            )
            counts[cls_name] += 1
            items.append(entry)

    non_exact = (
        counts["grid_quantization_only"]
        + counts["model_position_or_size_error"]
        + counts["missing_opening"]
    )
    grid_only_share = (
        round(counts["grid_quantization_only"] / non_exact, 4) if non_exact > 0 else 1.0
    )
    return {
        "mode": mode.value,
        "grid_step_m": tcfg.grid_m,
        "given_openings_count": len(given_openings),
        "items": items,
        "counts": {
            "exact_raw": counts["exact_raw"],
            "grid_quantization_only": counts["grid_quantization_only"],
            "model_position_or_size_error": counts["model_position_or_size_error"],
            "missing_opening": counts["missing_opening"],
        },
        "grid_only_share_of_presnap_deviations": grid_only_share,
        "all_presnap_errors_explained_by_grid": (
            counts["model_position_or_size_error"] == 0 and counts["missing_opening"] == 0
        ),
    }


# ---------------------------------------------------------------------------
# gf#763: Честное удаление окон в blind SVG со слиянием сегментов стен
# ---------------------------------------------------------------------------

def _local_tag(tag: str) -> str:
    return tag.split("}", 1)[-1] if "}" in tag else tag


def _fmt_num(val: float) -> str:
    rounded = round(val, 4)
    if abs(rounded - round(rounded)) < 1e-6:
        return str(int(round(rounded)))
    return f"{rounded:g}"


def _merge_intervals(
    intervals: list[tuple[float, float]], eps: float = 0.5
) -> list[tuple[float, float]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda iv: (iv[0], iv[1]))
    merged = [ordered[0]]
    for a, b in ordered[1:]:
        pa, pb = merged[-1]
        if a <= pb + eps:
            merged[-1] = (pa, max(pb, b))
        else:
            merged.append((a, b))
    return merged


def _merge_axis(
    rects: list[tuple[float, float, float, float]], *, vertical: bool
) -> tuple[list[tuple[float, float, float, float]], bool]:
    groups: dict[tuple[float, float], list[tuple[float, float]]] = defaultdict(list)
    for x, y, w, h in rects:
        if vertical:
            groups[(round(x, 2), round(w, 2))].append((y, y + h))
        else:
            groups[(round(y, 2), round(h, 2))].append((x, x + w))
    out: list[tuple[float, float, float, float]] = []
    changed = False
    for (fixed, thick), ivs in groups.items():
        merged = _merge_intervals(ivs)
        changed = changed or len(merged) < len(ivs)
        for a, b in merged:
            out.append((fixed, a, thick, b - a) if vertical else (a, fixed, b - a, thick))
    return out, changed


def _merge_wall_rects(
    rects: list[tuple[float, float, float, float]],
) -> list[tuple[float, float, float, float]]:
    """Объединить коллинеарные смежные/перекрывающиеся прямоугольники стен (H и V)."""
    current = list(rects)
    for _ in range(4):
        current, ch_h = _merge_axis(current, vertical=False)
        current, ch_v = _merge_axis(current, vertical=True)
        if not (ch_h or ch_v):
            break
    current.sort(key=lambda r: (round(r[1], 2), round(r[0], 2), round(r[2], 2), round(r[3], 2)))
    return current


def _rect_box(child: ElementTree.Element) -> tuple[float, float, float, float]:
    return (
        float(child.attrib.get("x", 0)),
        float(child.attrib.get("y", 0)),
        float(child.attrib.get("width", 0)),
        float(child.attrib.get("height", 0)),
    )


def _clean_svg_child(child: ElementTree.Element, tag: str) -> ElementTree.Element:
    clean = ElementTree.Element(f"{{{SVG_NS}}}{tag}")
    for k, v in child.attrib.items():
        if k.lower() not in ("id", "class") and not k.lower().startswith("data-"):
            clean.attrib[k] = v
    return clean


def strip_svg_windows_for_blind(svg_text: str) -> str:
    """Убрать окна из SVG-плана и слить сегменты стен так, чтобы координаты окон исчезли.

    Два плана, различающиеся только числом и расположением окон, дают одинаковый
    канонический blind SVG (контур, масштаб, двери и вход сохраняются).
    """
    ElementTree.register_namespace("", SVG_NS)
    root = ElementTree.fromstring(svg_text)  # noqa: S314 — локальные SVG-планы GenPlan

    wall_rects: list[tuple[float, float, float, float]] = []
    other_elems: list[ElementTree.Element] = []

    for child in list(root):
        tag = _local_tag(child.tag)
        if tag in ("metadata", "title", "desc"):
            continue
        fill = (child.attrib.get("fill") or "").strip().lower()
        if tag == "rect" and fill in ("#000000", "#000", "black", "#99ccff", "#9cf"):
            wall_rects.append(_rect_box(child))
            continue
        other_elems.append(_clean_svg_child(child, tag))

    merged_walls = _merge_wall_rects(wall_rects)
    svg_attrs = " ".join(
        f'{k}="{root.attrib[k]}"' for k in ("width", "height", "viewBox") if k in root.attrib
    )
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', f'<svg xmlns="{SVG_NS}" {svg_attrs}>']
    for x, y, w, h in merged_walls:
        lines.append(
            f'<rect x="{_fmt_num(x)}" y="{_fmt_num(y)}" '
            f'width="{_fmt_num(w)}" height="{_fmt_num(h)}" fill="#000000" />'
        )
    other_elems.sort(key=lambda e: (e.tag, sorted(e.attrib.items())))
    for elem in other_elems:
        attrs = " ".join(f'{k}="{v}"' for k, v in elem.attrib.items())
        lines.append(f"<{_local_tag(elem.tag)} {attrs} />")
    lines.append("</svg>")
    return "\n".join(lines)


def count_unmerged_wall_joins(svg_text: str) -> int:
    """Посчитать число неслитых коллинеарных стыков прямоугольников стен."""
    root = ElementTree.fromstring(svg_text)  # noqa: S314 — локальные SVG-планы GenPlan
    wall_rects = [
        _rect_box(child)
        for child in root
        if _local_tag(child.tag) == "rect"
        and (child.attrib.get("fill") or "").strip().lower() in ("#000000", "#000", "black")
    ]
    merged = _merge_wall_rects(wall_rects)
    return max(0, len(wall_rects) - len(merged))


def check_blind_leak(
    bare: FacadeSheet | None,
    prompt_text: str,
    svg_text: str | None = None,
) -> dict[str, Any]:
    """Проверить blind-вход на утечку окон: цвет, неслитые стыки сегментов и bare."""
    bare_windows = (
        sum(1 for f in bare.facades for e in f.elements if e.cls is ElementClass.WINDOW)
        if bare is not None
        else 0
    )
    svg_has_window_marker = bool(svg_text and "#99ccff" in svg_text.lower())
    unmerged_joins = count_unmerged_wall_joins(svg_text) if svg_text else 0
    prompt_has_window_marker = "#99ccff" in prompt_text.lower()
    return {
        "bare_has_zero_windows": bare_windows == 0,
        "svg_has_no_window_marker": not svg_has_window_marker,
        "svg_has_no_unmerged_window_splits": unmerged_joins == 0,
        "prompt_has_no_window_marker": not prompt_has_window_marker,
        "prompt_non_empty": bool(prompt_text.strip()),
    }


# ---------------------------------------------------------------------------
# gf#764: Схема FacadeSheet, масштаб плана и независимая проверка габаритов
# ---------------------------------------------------------------------------

def facade_sheet_schema_guide() -> str:
    """Краткая выжимка действующей схемы FacadeSheet (обязательные поля, enum, HEX)."""
    required = [name for name, field in FacadeSheet.model_fields.items() if field.is_required()]
    return (
        "Правила схемы FacadeSheet (строгая проверка Pydantic):\n"
        f"- spec.building_type: {', '.join(v.value for v in BuildingType)}\n"
        f"- spec.roof.kind: {', '.join(v.value for v in RoofKind)}\n"
        f"- spec.window_grid (опц.): {', '.join(v.value for v in WindowGrid)}\n"
        f"- spec.trim.door: {', '.join(v.value for v in DoorKind)}\n"
        f"- spec.materials[].id (роли палитры): {', '.join(v.value for v in PaletteRole)}\n"
        f"- У spec.trim допустимы только поля {', '.join(HouseTrim.model_fields)}.\n"
        "- Цвета (spec.materials[].color, spec.accent_trim, spec.door_color) "
        "задавай в нижнем регистре #rrggbb "
        "(например #3a2e28, НЕ #3A2E28).\n"
        f"- facades[].elements[].cls: {', '.join(v.value for v in ElementClass)} "
        "(наличник задаётся в spec.trim.casing, без отдельного элемента).\n"
        f"- facades[].elements[].variant.kind: {', '.join(v.value for v in VariantKind)} "
        "(обычное окно — 'regular', НЕ 'standard'!).\n"
        f"- facades[].elements[].fixed: {', '.join(v.value for v in FixedField)}\n"
        f"- facades[].zones[].role: {', '.join(v.value for v in ZoneRole)}\n"
        "- Каждый material в elements/zones обязан присутствовать в spec.materials[].id.\n"
        f"- Верхний уровень допускает только {', '.join(FacadeSheet.model_fields)}. "
        f"Обязательные поля: {', '.join(required)}."
    )


def plan_scale_guide(plan_svg: str, mode: Mode, cfg: Config) -> str:
    """Явные правила масштаба SVG->метры, порядка сторон и координат из исходного плана."""
    plan = pipeline.preprocess(plan_svg, mode, cfg.plan)
    entrance_side = next((s for s in plan.sides if s.has_entrance), plan.sides[0])
    entrance_op = next(
        (o for o in entrance_side.openings if o.kind is OpeningKind.ENTRANCE), None
    )
    side_lines = []
    for idx, side in enumerate(plan.sides):
        ops_desc = []
        for op in side.openings:
            if mode is Mode.WITH_OPENINGS or op.kind in DOOR_OPENING_KINDS:
                ops_desc.append(f"{op.kind.value}(x={op.x_m:.2f}m, w={op.width_m:.2f}m)")
        ent_tag = " [ВХОД]" if side.has_entrance else ""
        ops_str = f", проёмы: {', '.join(ops_desc)}" if ops_desc else ""
        side_lines.append(f"  - Сторона {idx}{ent_tag}: длина {side.length_m:.2f} м{ops_str}")
    ent_w = entrance_op.width_m if entrance_op else ENTRANCE_WIDTH_M
    return (
        "Масштаб плана и система координат (обязательно соблюдать):\n"
        f"- Протокол GenPlan: ширина проёма входной двери в SVG = {ENTRANCE_WIDTH_M:.2f} м "
        f"(входная дверь на плане: {ent_w:.2f} м); остальные размеры масштабируются "
        "пропорционально этому коэффициенту (НЕ считать 100 px = 1 м!).\n"
        f"- Число наружных сторон контура: {len(plan.sides)} "
        "(обход против часовой стрелки, начиная со стороны входа — индекс 0).\n"
        "- Координаты на каждой стене: x_m от 0.0 до length_m слева направо, "
        "y_m вверх от уровня земли 0.0.\n"
        "- Точные длины сторон по плану:\n" + "\n".join(side_lines)
    )


def classify_format_errors(err_text: str | None) -> list[str]:
    """Разложить ошибку валидации JSON/Pydantic по классам (enum, element class, hex case)."""
    if not err_text:
        return []
    classes: list[str] = []
    low = err_text.lower()
    if "standard" in low or "variant" in low:
        classes.append("invalid_variant_enum")
    if FMT_CASING_WORD in low or "elementclass" in low or ".cls" in low:
        classes.append("invalid_element_class")
    if FMT_COLOR_WORD in low or "pattern" in low or "hex" in low:
        classes.append("invalid_hex_color_case")
    if "jsondecodeerror" in low or "json_invalid" in low:
        classes.append("invalid_json_syntax")
    if not classes:
        classes.append("schema_validation_error")
    return classes


def evaluate_against_plan(
    sheet: FacadeSheet | None,
    plan_svg: str,
    mode: Mode,
    cfg: Config,
) -> dict[str, Any]:
    """Независимая проверка листа (габариты, число сторон, проёмы) по исходному SVG-плану."""
    plan = pipeline.preprocess(plan_svg, mode, cfg.plan)
    expected_lengths = [round(s.length_m, 3) for s in plan.sides]
    if sheet is None:
        return {
            "plan_sides_expected": len(plan.sides),
            "expected_lengths_m": expected_lengths,
            "actual_lengths_m": [],
            "dimensions_match": False,
            "geometry_errors": ["no_sheet"],
            "independent_bare": None,
        }

    actual_lengths = [round(f.side.length_m, 3) for f in sheet.facades]
    geom_errors: list[str] = []
    if len(sheet.facades) != len(plan.sides):
        geom_errors.append(
            f"side_count_mismatch: expected={len(plan.sides)} actual={len(sheet.facades)}"
        )
    else:
        for idx, (exp_l, act_l) in enumerate(zip(expected_lengths, actual_lengths, strict=True)):
            if abs(act_l - exp_l) > PLAN_DIM_TOL_M:
                geom_errors.append(
                    f"wall_length_mismatch: side={idx} expected={exp_l:.2f}m actual={act_l:.2f}m"
                )
    independent_bare = pipeline.walls(sheet.spec, plan)
    return {
        "plan_sides_expected": len(plan.sides),
        "expected_lengths_m": expected_lengths,
        "actual_lengths_m": actual_lengths,
        "dimensions_match": len(geom_errors) == 0,
        "geometry_errors": geom_errors,
        "independent_bare": independent_bare,
    }


def direct_svg_coverage(svg_text: str | None, svg_ok: bool) -> dict[str, Any]:
    """Явное покрытие проверки для свободного прямого SVG (#755/#764)."""
    has_viewbox = bool(svg_text and "viewbox" in svg_text.lower())
    return {
        "svg_well_formed": svg_ok,
        "has_viewbox": has_viewbox,
        "facadebench_checked": False,
        "plan_dimensions_checked": False,
        "plan_openings_checked": False,
        "text_claims_checked": False,
        "note": (
            "Прямой SVG не имеет структурированного FacadeSheet; "
            "геометрическая и текстовая проверка не покрыта."
        ),
    }


# ---------------------------------------------------------------------------
# gf#765: Строгий провайдер Qwen (живая модель или GPU-пакет) без подмены стабом
# ---------------------------------------------------------------------------

def _canonical_state_digest(state: dict[str, Any] | None) -> str:
    payload = json.dumps(state or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


@dataclass
class Step1Prediction:
    parsed: Step1Response | None
    raw_reply: str
    raw_json: bool
    raw_schema: bool
    seconds: float
    source: str
    model_version: str
    adapter_sha256: str | None
    error: str | None = None


class QwenStep1Provider:
    """Провайдер обученной Qwen для Шага 1 (#765): live LoRA или проверенный GPU-пакет.

    Никогда не подменяет ответ правилами (edit.stub_edit) в режиме сравнения.
    """

    def __init__(
        self,
        *,
        pack_path: Path | None = None,
        require_available: bool = True,
    ) -> None:
        self.pack_path = pack_path
        self.pack_data: dict[str, Any] | None = None
        self.source = "qwen_pack" if pack_path else "qwen_lora"
        self.model_version = ""
        self.adapter_sha256: str | None = None
        self._live_predictor: Any = None

        if pack_path is not None:
            self._load_and_validate_pack(pack_path)
        elif require_available:
            self._init_live()

    def _load_and_validate_pack(self, pack_path: Path) -> None:
        file_path = pack_path / "qwen.json" if pack_path.is_dir() else pack_path
        if not file_path.is_file():
            raise Stop(f"Пакет Qwen не найден: {file_path}")
        data = json.loads(file_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not data.get("adapter_sha256"):
            raise Stop(f"Некорректный пакет Qwen (нет adapter_sha256): {file_path}")
        self.pack_data = data
        self.model_version = str(data.get("base_model") or "Qwen3-4B-Instruct-2507")
        self.adapter_sha256 = str(data["adapter_sha256"])

    def _init_live(self) -> None:
        pred = step1_lora.predictor_from_env()
        adapter = pred.adapter_dir
        if adapter is None or not adapter.is_dir():
            raise Stop(
                "Адаптер Qwen3-4B не найден (задайте GENFACADE_STEP1_ADAPTER или --qwen-pack)."
            )
        cfg_file = adapter / "adapter_config.json"
        wt_file = adapter / "adapter_model.safetensors"
        if not cfg_file.is_file() or not wt_file.is_file():
            raise Stop(f"Неполный адаптер Qwen в {adapter}")
        h = hashlib.sha256()
        for f in (cfg_file, wt_file):
            h.update(f.read_bytes())
        self.adapter_sha256 = h.hexdigest()
        self.model_version = str(getattr(pred, "base_model", "Qwen3-4B-Instruct-2507"))
        self._live_predictor = pred

    def predict(
        self,
        case_id: str,
        text: str,
        state_before: dict[str, Any] | None,
    ) -> Step1Prediction:
        """Получить ответ Qwen с проверкой текста, состояния и версии адаптера."""
        if self.pack_data is not None:
            entries = self.pack_data.get("cases") or {}
            entry = entries.get(case_id)
            if not isinstance(entry, dict):
                return Step1Prediction(
                    parsed=None,
                    raw_reply="",
                    raw_json=False,
                    raw_schema=False,
                    seconds=0.0,
                    source=self.source,
                    model_version=self.model_version,
                    adapter_sha256=self.adapter_sha256,
                    error=f"missing_pack_case: {case_id}",
                )
            if entry.get("text") != text:
                raise Stop(f"Пакет Qwen несовместим по тексту для {case_id}")
            exp_state_digest = _canonical_state_digest(state_before)
            got_state_digest = entry.get("state_digest") or _canonical_state_digest(
                entry.get("state_before")
            )
            if got_state_digest != exp_state_digest:
                raise Stop(
                    f"Пакет Qwen несовместим по состоянию перед правкой для {case_id} "
                    f"(expected={exp_state_digest}, got={got_state_digest})"
                )
            raw = str(entry.get("raw_reply") or "")
            sec = float(entry.get("seconds") or 0.0)
            att = frontier_text._measure(lambda _: raw, 0)
            err = None if att.parsed is not None else (entry.get("error") or "parse_failed")
            return Step1Prediction(
                parsed=att.parsed,
                raw_reply=raw,
                raw_json=att.raw_json,
                raw_schema=att.raw_schema,
                seconds=round(sec, 3),
                source=self.source,
                model_version=self.model_version,
                adapter_sha256=self.adapter_sha256,
                error=err,
            )

        # Живой вызов Qwen LoRA.
        if self._live_predictor is None:
            self._init_live()
        from time import perf_counter

        messages = step1_lora.format_step1_messages(text, state_before)
        t0 = perf_counter()
        try:
            raw = self._live_predictor._generate_raw(messages, 0)
            sec = round(perf_counter() - t0, 3)
            att = frontier_text._measure(lambda _: raw, 0)
            err = None if att.parsed is not None else "parse_failed"
            return Step1Prediction(
                parsed=att.parsed,
                raw_reply=raw,
                raw_json=att.raw_json,
                raw_schema=att.raw_schema,
                seconds=sec,
                source=self.source,
                model_version=self.model_version,
                adapter_sha256=self.adapter_sha256,
                error=err,
            )
        except Exception as exc:  # noqa: BLE001 — фиксируем отказ Qwen без подмены стабом
            return Step1Prediction(
                parsed=None,
                raw_reply="",
                raw_json=False,
                raw_schema=False,
                seconds=round(perf_counter() - t0, 3),
                source=self.source,
                model_version=self.model_version,
                adapter_sha256=self.adapter_sha256,
                error=f"{type(exc).__name__}: {exc}",
            )


def run_pipeline_session(
    req: pipeline.PlanRun,
    plan_svg: str,
    s1_ans: Step1Response,
    s4_model: Any,
    label: str,
    run_cfg: Config,
) -> tuple[FacadeSheet, FacadeSheet]:
    """Прогнать pipeline.generate в изолированном временном каталоге через frontier_end._Session."""
    import tempfile

    from tools import frontier_end

    session = frontier_end._Session(
        label=label, native=True, answer=s1_ans, model=s4_model, cfg=run_cfg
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
    return sheet, bare


class _PackStubLayout:
    """Лёгкая заглушка шага 4 для вычисления spec после хода 1 при сборке пакета Qwen."""

    path = Path("pack-stub")

    def __init__(self, cfg: Config) -> None:
        self.words = tokens.vocabulary(cfg)

    def prompt(self, bare: FacadeSheet, mode: Mode, cfg: Config) -> Mode:
        return mode

    def answers(
        self, prompt: Mode, bare: FacadeSheet, seed: int, cfg: Config, n: int
    ) -> list[tokens.Answer]:
        from genfacade import baselines

        return [tokens.Answer([], baselines.genplan(bare, cfg))] * n


def prepare_qwen_pack(
    out_path: Path,
    *,
    step1_cases: list[dict[str, Any]],
    e2e_text: str,
    edit_chain_turns: list[dict[str, Any]],
    edit_chain_plan_svg: str,
    cfg: Config,
) -> dict[str, Any]:
    """Собрать проверенный пакет ответов обученной Qwen3-4B на GPU (gf#765).

    Для цепочки правок каждый следующий ход продолжается от собственного состояния
    Qwen после предыдущего хода; при отказе продолжение останавливается без подмены.
    """
    qp = QwenStep1Provider(require_available=True)
    cases_out: dict[str, dict[str, Any]] = {}

    def _record(cid: str, text: str, state: dict[str, Any] | None) -> Step1Prediction:
        pred = qp.predict(cid, text, state)
        cases_out[cid] = {
            "text": text,
            "state_before": state,
            "state_digest": _canonical_state_digest(state),
            "raw_reply": pred.raw_reply,
            "seconds": pred.seconds,
            "error": pred.error,
        }
        return pred

    for case in step1_cases:
        _record(case["id"], case["text"], case["state"])

    _record("e2e-create", e2e_text, None)

    # Цепочка правок: применяем реальный патч Qwen через штатный pipeline, чтобы
    # state_before на ходах 2 и 3 в точности совпадало с _run_edit_chain.
    prev_sheet: FacadeSheet | None = None
    for item in edit_chain_turns:
        turn = item["turn"]
        text = item["text"]
        state_before = prev_sheet.spec.model_dump(mode="json") if prev_sheet else None
        pred = _record(f"chain-t{turn}", text, state_before)
        if pred.parsed is None:
            prev_sheet = None
            break
        if turn == 1 or prev_sheet is None:
            req = pipeline.PlanRun(plan="01_compact_8x7.svg", text=text, mode=Mode.WITH_OPENINGS)
            prev_sheet, _ = run_pipeline_session(
                req, edit_chain_plan_svg, pred.parsed, _PackStubLayout(cfg), "qwen-pack-t1", cfg
            )
        else:
            prev_sheet = edit.apply_edit(prev_sheet, pred.parsed, cfg).sheet

    pack = {
        "base_model": qp.model_version,
        "adapter_sha256": qp.adapter_sha256,
        "cases": cases_out,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(pack, ensure_ascii=False, indent=2), encoding="utf-8")
    return pack
