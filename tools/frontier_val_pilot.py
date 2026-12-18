"""gf#749. Многодомный пилот Шага 4 на manual/val (tokens vs JSON, 3 LLM + GPT-10.8M).

Команды:
    .venv/bin/python -m tools.frontier_val_pilot plan
    .venv/bin/python -m tools.frontier_val_pilot run-local
    .venv/bin/python -m tools.frontier_val_pilot run-external --max-calls 216
    .venv/bin/python -m tools.frontier_val_pilot recompute

Строго ограничен домами manual/val (любой дом из manual/test отклоняется до первого
вызова). Фиксирует протокол и правило выбора формата/моделей в protocol.json до замера.
Сохраняет ячейки в формате, совместимом со смотрелкой /frontier-preview.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from genfacade import config, llm
from genfacade.config import Config
from genfacade.metrics import calibrate
from genfacade.schema import ElementClass, FacadeSheet, Mode, Source, Split
from tools import frontier_layout, frontier_preview
from tools.frontier_calls import SETTINGS, Channel, Journal, Stop

DEFAULT_OUT = Path("outputs/frontier/val-pilot-749")
ATTEMPTS = frontier_preview.ATTEMPTS
VAL_PILOT_HOUSES: tuple[str, ...] = (
    "st-54687",   # 2 этажа, 6 сторон, двускатная, 6 окон, 2 двери
    "st-39522",   # 1 этаж, 4 стороны (22.5x6.7 м), плоская, 21 окно, 2 двери
    "st-108242",  # 1 этаж, 6 сторон (Г-план), вальмовая, 6 окон, 1 дверь
    "st-106763",  # 1 этаж, 4 стороны (6x6 м), двускатная, 4 окна, 1 дверь
    "st-108060",  # 1 этаж, 4 стороны (8x10.5 м), двускатная, 18 окон, 1 дверь
    "st-104890",  # 1 этаж, 4 стороны (11x12.5 м), вальмовая, 6 окон, 2 двери
)
LOCAL_GPT_ID = "local-gpt"
ACT_PLAN = "plan"
ACT_LOCAL = "run-local"
ACT_EXTERNAL = "run-external"
ACT_RECOMPUTE = "recompute"

# Базовые оценки времени/стоимости одного вызова Шага 4 из прогона preview-1house-v2.
EST_SECONDS_PER_CALL: dict[str, float] = {
    Channel.CODEX: 22.0,
    Channel.GEMINI: 55.0,
    Channel.DEEPSEEK: 190.0,
}
EST_USD_PER_CALL: dict[str, float | None] = {
    Channel.CODEX: None,
    Channel.GEMINI: None,
    Channel.DEEPSEEK: 0.028,
}


def select_val_houses(
    house_ids: list[str] | tuple[str, ...], cfg: Config
) -> dict[str, FacadeSheet]:
    """Отобрать дома строго из manual/val; любое пересечение с manual/test блокируется."""
    val_houses = calibrate.houses(Source.MANUAL, Split.VAL, 0, cfg)
    test_houses = calibrate.houses(Source.MANUAL, Split.TEST, 0, cfg)
    overlap = set(val_houses).intersection(test_houses)
    if overlap:
        raise Stop(f"Нарушена изоляция сплитов: дома {sorted(overlap)} есть и в val, и в test")
    selected: dict[str, FacadeSheet] = {}
    for hid in house_ids:
        if hid in test_houses:
            raise Stop(f"Запрещено подавать дом manual/test в пилот #749: {hid}")
        if hid not in val_houses:
            raise Stop(f"Дом {hid} отсутствует в manual/val (доступны: {sorted(val_houses)})")
        selected[hid] = val_houses[hid]
    if not selected:
        raise Stop("Список домов manual/val для пилота пуст")
    return selected


def house_passport(houses: dict[str, FacadeSheet]) -> list[dict[str, Any]]:
    """Краткий паспорт выбранных домов val (этажи, стороны, крыша, проёмы)."""
    rows: list[dict[str, Any]] = []
    for hid, sh in houses.items():
        rows.append({
            "house_id": hid,
            "floors": sh.spec.floors,
            "sides": len(sh.facades),
            "roof_kind": sh.spec.roof.kind.value,
            "windows": sum(
                1 for f in sh.facades for e in f.elements if e.cls is ElementClass.WINDOW
            ),
            "doors": sum(
                1 for f in sh.facades for e in f.elements if e.cls is ElementClass.DOOR
            ),
            "side_lengths_m": [round(f.side.length_m, 2) for f in sh.facades],
        })
    return rows


def estimate_val_budget(
    houses: list[str] | tuple[str, ...], providers: list[str]
) -> dict[str, dict[str, Any]]:
    """Смета Шага 4 по каждому каналу: типичный (1-я попытка) и верхняя граница (до 5)."""
    n_houses = len(houses)
    typical_per_house = 2 * 2  # 2 режима x 2 формата (если 1-я попытка проходит валидатор)
    max_per_house = 2 * 2 * (1 + (ATTEMPTS - 1) + (ATTEMPTS - 1))  # r1 + 4 plain + 4 fb = 36
    budget: dict[str, dict[str, Any]] = {}
    for prov in providers:
        typ = n_houses * typical_per_house
        hi = n_houses * max_per_house
        sec_each = EST_SECONDS_PER_CALL.get(prov, 60.0)
        usd_each = EST_USD_PER_CALL.get(prov)
        budget[prov] = {
            "houses": n_houses,
            "modes": 2,
            "formats": 2,
            "attempts_limit": ATTEMPTS,
            "typical_calls": typ,
            "max_calls": hi,
            "est_typical_minutes": round(typ * sec_each / 60.0, 1),
            "est_max_minutes": round(hi * sec_each / 60.0, 1),
            "est_typical_usd": round(typ * usd_each, 3) if usd_each is not None else None,
            "est_max_usd": round(hi * usd_each, 3) if usd_each is not None else None,
            "billing_kind": "api_usd" if usd_each is not None else "subscription_quota",
        }
    return budget


def build_protocol(
    houses: dict[str, FacadeSheet],
    providers: list[str],
    weights_info: dict[str, Any],
    cfg: Config,
) -> dict[str, Any]:
    """Зафиксированный до замера протокол пилота #749 и правила выбора формата/моделей."""
    return {
        "task": "gf#749",
        "scope": "step4_only_val_pilot",
        "split": "manual/val",
        "test_excluded": True,
        "grid_step_m": cfg.tokens.grid_m,
        "attempts_limit": ATTEMPTS,
        "modes": [m.value for m in Mode],
        "formats": ["tokens", "json"],
        "weights": weights_info,
        "models": frontier_preview._models_block(providers),
        "houses": house_passport(houses),
        "budget": estimate_val_budget(list(houses), providers),
        "selection_rules": {
            "format_primary": (
                "Наибольшая доля пригодных листов (usable_sheet: FacadeBench 0.2.1 PASS "
                "+ без ошибок схемы/палитры + собранные SVG и 3D) на 1-й попытке после "
                "привязки (snap1) по всем парам (дом x режим x провайдер)."
            ),
            "format_tiebreakers": [
                "Доля пригодных после повторов (retry / feedback, до 5 попыток).",
                "Доля пригодных в режиме blind.",
                "Медианное время вызова и расход токенов/стоимости.",
            ],
            "models_selection": (
                "Оставить 2-3 внешние модели с лучшей долей пригодных в выбранном формате "
                "и приемлемым бюджетом времени/квоты для серии на 64 домах test."
            ),
        },
    }


def _rekey_house_cells(
    out: Path, house_id: str, cells: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Перенести ячейки step4__<mode>__<slug> в step4__<house>__<mode>__<slug>."""
    moved: list[dict[str, Any]] = []
    cells_root = out / "cells"
    for meta in cells:
        old_id = meta["cell_id"]
        if f"__{house_id}__" in old_id:
            moved.append(meta)
            continue
        parts = old_id.split("__", 2)
        if len(parts) != 3:
            moved.append(meta)
            continue
        new_id = f"{parts[0]}__{house_id}__{parts[1]}__{parts[2]}"
        old_dir = cells_root / old_id
        new_dir = cells_root / new_id
        if old_dir.is_dir():
            if new_dir.exists():
                import shutil

                shutil.rmtree(new_dir)
            old_dir.rename(new_dir)
        meta["cell_id"] = new_id
        meta["row_label"] = f"[{house_id}] {meta['row_label']}"
        frontier_preview._write_json(new_dir / "meta.json", meta)
        moved.append(meta)
    return moved


def _ext_cells(cells: list[dict[str, Any]], fmt: str, suffix: str) -> list[dict[str, Any]]:
    return [
        c
        for c in cells
        if c["provider"] != LOCAL_GPT_ID
        and c["format"] == fmt
        and c["cell_id"].endswith(suffix)
    ]


def _build_val_summary(
    manifest: dict[str, Any], protocol: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    """Сформировать проверяемую сводку по домам, режимам, форматам, каналам и рекомендациям."""
    cells = manifest["cells"]
    table: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for c in cells:
        cid = c["cell_id"]
        prov, fmt, mode = c["provider"], c["format"], c["mode"]
        stage = cid.rsplit("__", 1)[-1] if prov == LOCAL_GPT_ID else cid.rsplit("-", 1)[-1]
        table[(prov, fmt, stage, mode)].append(c)

    fmt_scores: dict[str, dict[str, Any]] = {}
    for fmt in ("tokens", "json"):
        snap = _ext_cells(cells, fmt, "-snap1")
        retry = _ext_cells(cells, fmt, "-retry")
        fb = _ext_cells(cells, fmt, "-feedback")
        fmt_scores[fmt] = {
            "snap1_total": len(snap),
            "snap1_usable": sum(1 for c in snap if (c.get("metrics") or {}).get("usable_sheet")),
            "snap1_fb_pass": sum(
                1
                for c in snap
                if (c.get("metrics") or {}).get("facadebench_status") == "PASS"
            ),
            "snap1_floor_cov_fail": sum(
                1
                for c in snap
                if "window_floor_coverage" in ((c.get("metrics") or {}).get("hard_failed") or [])
            ),
            "retry_usable": sum(1 for c in retry if (c.get("metrics") or {}).get("usable_sheet")),
            "feedback_usable": sum(1 for c in fb if (c.get("metrics") or {}).get("usable_sheet")),
            "median_seconds": (
                round(sorted(c["seconds"] for c in snap)[len(snap) // 2], 2) if snap else None
            ),
        }

    recommended_format = None
    if fmt_scores["tokens"]["snap1_total"] and fmt_scores["json"]["snap1_total"]:
        t_key = (
            fmt_scores["tokens"]["snap1_usable"],
            fmt_scores["tokens"]["retry_usable"],
            -(fmt_scores["tokens"]["median_seconds"] or 0.0),
        )
        j_key = (
            fmt_scores["json"]["snap1_usable"],
            fmt_scores["json"]["retry_usable"],
            -(fmt_scores["json"]["median_seconds"] or 0.0),
        )
        recommended_format = "json" if j_key >= t_key else "tokens"

    summary_obj = {
        "houses": [h["house_id"] for h in protocol["houses"]],
        "format_comparison": fmt_scores,
        "recommended_format": recommended_format,
        "series_accounting": manifest.get("series_accounting"),
    }

    lines = [
        "# Пилот Шага 4 на manual/val (gf#749)",
        "",
        f"Дома ({len(protocol['houses'])}): {', '.join(summary_obj['houses'])}",
        f"Лимит попыток: {ATTEMPTS}, сетка: {protocol['grid_step_m']} м",
        "",
        "## Сравнение форматов (внешние LLM, snap1 / retry / feedback)",
        "",
        (
            "| Формат | snap1 пригодных | snap1 FB PASS | Ошибки этажей окон | "
            "retry пригодных | feedback пригодных | Медиана, с |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for fmt in ("tokens", "json"):
        s = fmt_scores[fmt]
        lines.append(
            f"| {fmt} | {s['snap1_usable']}/{s['snap1_total']} | "
            f"{s['snap1_fb_pass']}/{s['snap1_total']} | {s['snap1_floor_cov_fail']} | "
            f"{s['retry_usable']}/{s['snap1_total']} | {s['feedback_usable']}/{s['snap1_total']} | "
            f"{s['median_seconds']} |"
        )
    if recommended_format:
        lines.extend(["", f"**Рекомендуемый формат по правилу #749:** `{recommended_format}`"])

    lines.extend([
        "",
        "## Срез по провайдерам, форматам и режимам",
        "",
        "| Провайдер | Формат | Срез | Режим | Пригодных | Среднее попыток | Среднее время, с |",
        "|---|---|---|---|---:|---:|---:|",
    ])
    keep_stages = {
        "snap1",
        "retry",
        "feedback",
        "gpt-guard-snap",
        "gpt-guard-retry",
        "gpt-free-snap",
    }
    for (prov, fmt, stage, mode), group in sorted(table.items()):
        if stage not in keep_stages:
            continue
        usable = sum(1 for c in group if (c.get("metrics") or {}).get("usable_sheet"))
        avg_att = round(sum(c["attempts"] for c in group) / len(group), 2)
        avg_sec = round(sum(c["seconds"] for c in group) / len(group), 1)
        lines.append(
            f"| {prov} | {fmt} | {stage} | {mode} | {usable}/{len(group)} | {avg_att} | {avg_sec} |"
        )

    return summary_obj, "\n".join(lines) + "\n"


def _write_pilot_manifest(
    protocol: dict[str, Any], out: Path, providers: list[str], call_stats: dict[str, Any]
) -> dict[str, Any]:
    manifest = frontier_preview._build_manifest(
        out, protocol["weights"], providers, call_stats
    )
    house_list = [h["house_id"] for h in protocol["houses"]]
    manifest.update({
        "title": f"gf#749 · Пилот Шага 4 на {len(house_list)} домах manual/val",
        "house_id": ",".join(house_list),
        "protocol": protocol,
    })
    val_sum, md_text = _build_val_summary(manifest, protocol)
    manifest["val_pilot_summary"] = val_sum
    frontier_preview._write_json(out / "manifest.json", manifest)
    frontier_preview._write_text(out / "summary.md", md_text)
    return manifest


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="frontier_val_pilot", description=__doc__)
    ap.add_argument("action", choices=(ACT_PLAN, ACT_LOCAL, ACT_EXTERNAL, ACT_RECOMPUTE))
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--checkpoint", type=Path, default=frontier_preview.CHAMPION_CHECKPOINT)
    ap.add_argument("--houses", nargs="+", default=list(VAL_PILOT_HOUSES))
    ap.add_argument(
        "--providers", nargs="+", choices=list(SETTINGS["models"]), default=list(SETTINGS["models"])
    )
    ap.add_argument("--max-calls", type=int, default=0)
    return ap.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    cfg = config.load()
    if args.action == ACT_RECOMPUTE:
        manifest = frontier_preview.recompute_preview(args.out, cfg)
        proto_path = args.out / "protocol.json"
        if proto_path.is_file():
            proto = json.loads(proto_path.read_text(encoding="utf-8"))
            val_sum, md_text = _build_val_summary(manifest, proto)
            manifest["val_pilot_summary"] = val_sum
            frontier_preview._write_json(args.out / "manifest.json", manifest)
            frontier_preview._write_text(args.out / "summary.md", md_text)
        print(f"Офлайн-пересчёт пилота завершён: {len(manifest['cells'])} ячеек")
        return 0

    cfg = cfg.model_copy(
        update={
            "models": cfg.models.model_copy(
                update={
                    "layout": cfg.models.layout.model_copy(
                        update={"checkpoint": args.checkpoint, "attempts": ATTEMPTS}
                    )
                }
            )
        }
    )

    weights_info = frontier_preview.check_champion_weights(cfg, args.checkpoint)
    houses = select_val_houses(args.houses, cfg)
    protocol = build_protocol(houses, args.providers, weights_info, cfg)

    args.out.mkdir(parents=True, exist_ok=True)
    frontier_preview._write_json(args.out / "protocol.json", protocol)

    print("Веса Шага 4:", json.dumps(weights_info, ensure_ascii=False))
    print(f"Дома manual/val ({len(houses)}):", ", ".join(houses))
    print("Смета пилота Шага 4 (без сквозных серий):")
    print(json.dumps(protocol["budget"], ensure_ascii=False, indent=2))

    if args.action == ACT_PLAN:
        return 0

    if args.action == ACT_LOCAL:
        model = frontier_layout.local_model(cfg)
        for hid, sheet in houses.items():
            house_cells: list[dict[str, Any]] = []
            frontier_preview._run_step4_local(args.out, cfg, sheet, hid, model, house_cells)
            _rekey_house_cells(args.out, hid, house_cells)
        manifest = _write_pilot_manifest(protocol, args.out, args.providers, {})
        print(f"Локальный контроль готов: {len(manifest['cells'])} ячеек в {args.out}")
        return 0

    req_cap = max((b["max_calls"] for b in protocol["budget"].values()), default=0)
    if args.max_calls < req_cap:
        raise Stop(f"Для run-external укажите явное согласие на потолок --max-calls {req_cap}")
    pool = llm.Pool.load(cfg)
    model_map = {p: SETTINGS["models"][p] for p in args.providers}
    with Journal(args.out, model_map, args.max_calls) as journal:
        for hid, sheet in houses.items():
            house_cells = []
            frontier_preview._run_step4_external(
                args.out, cfg, sheet, hid, args.providers, journal, pool, house_cells
            )
            _rekey_house_cells(args.out, hid, house_cells)
        call_stats = journal.stats()

    manifest = _write_pilot_manifest(protocol, args.out, args.providers, call_stats)
    print(f"Внешний пилот готов: {len(manifest['cells'])} ячеек в {args.out}")
    return 0


if __name__ == "__main__":
    import sys

    try:
        sys.exit(main())
    except (Stop, ValueError, RuntimeError, OSError) as err:
        sys.exit(f"Пилот остановлен: {err}")
