"""Сборка канонического индекса `metrics_hub.json` для вкладки «Метрики» в Lab (gf#739).

Читает финальные артефакты (`manual/test` 64 дома, `blender12`, `photo3`, `docs/*.md`,
`tools/e2e_pilot_cases.toml` и опциональные расширения `opening_only` / `2afc_summary.json`)
и вычисляет все сводные таблицы, 95 % доверительные интервалы Вилсона, подсветки лучших
значений и флаги фильтрации домов на стороне Python.
"""

import argparse
import json
import math
import os
import re
import sys
import tomllib
from enum import StrEnum
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FINAL = Path("/root/.bb/thread-storage/thr_pmj9d34ggr/final")
DEFAULT_BLENDER = Path("/root/.bb/thread-storage/thr_32xhug5z6i/final")
DEFAULT_PHOTO = Path("/root/.bb/thread-storage/thr_32xhug5z6i/photo")
DEFAULT_OUT = REPO_ROOT / "genfacade" / "viewer" / "metrics_hub.json"

MODES = ("blind", "with_openings")
METHODS = (
    ("gpt", "GPT + Страж"),
    ("axes", "dev_axes"),
    ("grid", "Сетка 3 м"),
    ("genplan", "GenPlan"),
    ("anchor", "Якорь 2AFC"),
    ("owl", "OWLv2"),
    ("owl-snap", "OWLv2 + привязка"),
    ("seg", "CMP PNG"),
    ("seg-snap", "CMP PNG + привязка"),
    ("svgseg", "CMP SVG"),
    ("svgseg-snap", "CMP SVG + привязка"),
    ("manual", "Разметка"),
    ("random", "random"),
)
METHOD_LABELS = dict(METHODS)
NON_REF_METHODS = frozenset({
    "gpt", "axes", "grid", "genplan", "anchor", "owl", "owl-snap",
    "seg", "seg-snap", "svgseg", "svgseg-snap",
})


class SliceKind(StrEnum):
    ALL64 = "all64"
    COMMON_VALID = "common_valid"
    STROIM_RF = "stroim_rf"
    FREEFARMHOUSE = "freefarmhouse"
    SOLAR_DECATHLON = "solar_decathlon"


_LABEL_TO_METHOD = {lbl: m for m, lbl in METHODS}
_GF730_SLICE_MAP = {
    "Все": SliceKind.ALL64.value,
    "common-valid": SliceKind.COMMON_VALID.value,
    "stroim": SliceKind.STROIM_RF.value,
    "freefarmhouse": SliceKind.FREEFARMHOUSE.value,
    "solar-decathlon": SliceKind.SOLAR_DECATHLON.value,
}
_GF730_COL_MAP = {
    "c2st 17": ("group_loo_c2st", 3),
    "FID проёмы": ("opening_fid", 3),
    "KID проёмы": ("opening_kid", 6),
    "c2st 23": ("c2st", 3),
    "FID все": ("fid", 3),
    "KID все": ("kid", 6),
}
_CI_RE = re.compile(
    r"^\s*(-?\d+(?:\.\d+)?)\s*\[\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)\s*\]\s*$"
)
_BLOCK_RE = re.compile(r"^###\s+(blind|with_openings)\s+·\s+(.+?)\s+·\s+N\s*=\s*(\d+)\s*$")


def _read_json(path: Path) -> object | None:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None
    except (OSError, ValueError):
        return None


def _wilson_ci(successes: int, total: int) -> tuple[float, float]:
    """95 % доверительный интервал Вилсона в процентах."""
    if total <= 0:
        return (0.0, 0.0)
    z = 1.959963984540054
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = (z / denom) * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total)
    return (
        round(max(0.0, center - half) * 100.0, 2),
        round(min(1.0, center + half) * 100.0, 2),
    )


def _f1_from_counts(tp: int, fp: int, fn: int) -> float:
    denom = 2 * tp + fp + fn
    return round((2.0 * tp) / denom, 4) if denom > 0 else 0.0


def _house_origin(house_id: str) -> str:
    if house_id.startswith("st-"):
        return "stroim"
    if house_id.startswith("ffh-"):
        return "ffh"
    return "sd"


def _slice_ids(
    all_ids: list[str], scores_by_method: dict[str, dict[str, dict]]
) -> dict[str, list[str]]:
    common = [
        hid for hid in all_ids
        if all(
            scores_by_method.get(m, {}).get(hid, {}).get("status") != "REFUSED"
            for m in scores_by_method
        )
    ]
    return {
        SliceKind.ALL64.value: list(all_ids),
        SliceKind.COMMON_VALID.value: common,
        SliceKind.STROIM_RF.value: [hid for hid in all_ids if _house_origin(hid) == "stroim"],
        SliceKind.FREEFARMHOUSE.value: [hid for hid in all_ids if _house_origin(hid) == "ffh"],
        SliceKind.SOLAR_DECATHLON.value: [hid for hid in all_ids if _house_origin(hid) == "sd"],
    }


def _parse_tables_in_lines(lines: list[str]) -> list[list[list[str]]]:
    tables: list[list[list[str]]] = []
    cur: list[list[str]] = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|"):
            cur.append([c.strip() for c in stripped.strip("|").split("|")])
        elif cur:
            if len(cur) >= 3:
                tables.append([cur[0], *cur[2:]])
            cur = []
    if len(cur) >= 3:
        tables.append([cur[0], *cur[2:]])
    return tables


def _split_gf730_blocks(section: str) -> list[tuple[str, str, list[str]]]:
    blocks: list[tuple[str, str, list[str]]] = []
    cur_mode = ""
    cur_slice = ""
    cur_lines: list[str] = []
    for line in section.splitlines():
        m = _BLOCK_RE.match(line.strip())
        if m:
            if cur_mode and cur_slice:
                blocks.append((cur_mode, cur_slice, cur_lines))
            cur_mode, cur_slice, cur_lines = m.group(1), m.group(2).strip(), []
        elif cur_mode:
            cur_lines.append(line)
    if cur_mode and cur_slice:
        blocks.append((cur_mode, cur_slice, cur_lines))
    return blocks


def _ingest_gf730_table(tbl: list[list[str]], slot: dict[str, dict[str, object]]) -> None:
    headers = tbl[0]
    for row in tbl[1:]:
        method = _LABEL_TO_METHOD.get(row[0]) if row else None
        if not method:
            continue
        rec = slot.setdefault(method, {})
        for col_name, cell in zip(headers[1:], row[1:], strict=False):
            spec = _GF730_COL_MAP.get(col_name)
            cm = _CI_RE.match(cell) if spec else None
            if spec and cm:
                field, digits = spec
                rec[field] = round(float(cm.group(1)), digits)
                rec[f"{field}_ci"] = [
                    round(float(cm.group(2)), digits),
                    round(float(cm.group(3)), digits),
                ]


def _parse_gf730_section(
    metrics_doc: str,
) -> tuple[
    dict[str, dict[str, dict[str, dict[str, object]]]],
    dict[str, dict[str, tuple[list[str], list[list[str]]]]],
]:
    """Разобрать блок `<!-- gf730 -->` из `docs/metrics-results.md`."""
    start = metrics_doc.find("<!-- gf730 -->")
    if start < 0:
        return {}, {}
    end = metrics_doc.find("<!-- /gf730 -->", start)
    section = metrics_doc[start:end] if end > start else metrics_doc[start:]

    metrics_out: dict[str, dict[str, dict[str, dict[str, object]]]] = {}
    paired_out: dict[str, dict[str, tuple[list[str], list[list[str]]]]] = {}
    for mode, slice_label, lines in _split_gf730_blocks(section):
        slice_key = _GF730_SLICE_MAP.get(slice_label)
        if not slice_key:
            continue
        diff_idx = next(
            (i for i, ln in enumerate(lines) if ln.strip().startswith("Разность ")),
            len(lines),
        )
        slot = metrics_out.setdefault(mode, {}).setdefault(slice_key, {})
        for tbl in _parse_tables_in_lines(lines[:diff_idx]):
            _ingest_gf730_table(tbl, slot)
        diff_tables = _parse_tables_in_lines(lines[diff_idx:])
        if diff_tables:
            paired_out.setdefault(mode, {})[slice_key] = (
                diff_tables[0][0],
                diff_tables[0][1:],
            )
    return metrics_out, paired_out


def _sum_triple(scores: dict[str, dict], ids: list[str], key: str) -> tuple[int, int, int]:
    tp = sum(int(scores.get(h, {}).get(key, [0, 0, 0])[0]) for h in ids)
    fp = sum(int(scores.get(h, {}).get(key, [0, 0, 0])[1]) for h in ids)
    fn = sum(int(scores.get(h, {}).get(key, [0, 0, 0])[2]) for h in ids)
    return tp, fp, fn


def _opt_round(
    stats: dict[str, object] | None, key: str, digits: int, enabled: bool
) -> float | None:
    if not (enabled and stats and key in stats):
        return None
    val = stats[key]
    return round(float(val), digits) if isinstance(val, (int, float)) else None


def _opt_ci(stats: dict[str, object] | None, key: str, enabled: bool) -> list[float] | None:
    if not (enabled and stats and key in stats):
        return None
    val = stats[key]
    if isinstance(val, list) and len(val) == 2 and all(isinstance(x, (int, float)) for x in val):
        return [float(val[0]), float(val[1])]
    return None


def _aggregate_method_slice(
    method: str,
    ids: list[str],
    scores: dict[str, dict],
    stats: dict[str, object] | None,
    mm_pair: list[int] | None,
    has_slice_stats: bool = False,
) -> dict[str, object]:
    passed = sum(1 for h in ids if scores.get(h, {}).get("status") == "PASS")
    failed = sum(1 for h in ids if scores.get(h, {}).get("status") == "FAIL")
    refused = sum(1 for h in ids if scores.get(h, {}).get("status") == "REFUSED")
    total = len(ids)
    ci_lo, ci_hi = _wilson_ci(passed, total)
    is_full = total == len(scores) and total > 0
    use_stats = has_slice_stats or is_full
    return {
        "method": method,
        "label": METHOD_LABELS.get(method, method),
        "is_reference": method not in NON_REF_METHODS,
        "total": total,
        "pass_count": passed,
        "fail_count": failed,
        "refused_count": refused,
        "pass_pct": round((passed / total) * 100.0, 2) if total else 0.0,
        "pass_ci_low": ci_lo,
        "pass_ci_high": ci_hi,
        "window_f1": _f1_from_counts(*_sum_triple(scores, ids, "window")),
        "upper_f1": _f1_from_counts(*_sum_triple(scores, ids, "upper")),
        "door_f1": _f1_from_counts(*_sum_triple(scores, ids, "door")),
        "windows": sum(len(scores.get(h, {}).get("sizes", [])) for h in ids),
        "panoramic": sum(int(scores.get(h, {}).get("pan", 0)) for h in ids),
        "slope": sum(int(scores.get(h, {}).get("slope", 0)) for h in ids),
        "unique_sizes_mm": mm_pair[0] if (is_full and mm_pair) else None,
        "on_floor": mm_pair[1] if (is_full and mm_pair) else None,
        "fid": _opt_round(stats, "fid", 3, use_stats),
        "fid_ci": _opt_ci(stats, "fid_ci", use_stats),
        "kid": _opt_round(stats, "kid", 6, use_stats),
        "kid_ci": _opt_ci(stats, "kid_ci", use_stats),
        "c2st": _opt_round(stats, "c2st", 3, use_stats),
        "c2st_ci": _opt_ci(stats, "c2st_ci", use_stats),
        "group_loo_c2st": _opt_round(stats, "group_loo_c2st", 3, use_stats),
        "group_loo_c2st_ci": _opt_ci(stats, "group_loo_c2st_ci", use_stats),
        "opening_fid": _opt_round(stats, "opening_fid", 3, use_stats),
        "opening_fid_ci": _opt_ci(stats, "opening_fid_ci", use_stats),
        "opening_kid": _opt_round(stats, "opening_kid", 6, use_stats),
        "opening_kid_ci": _opt_ci(stats, "opening_kid_ci", use_stats),
    }


def _best_methods(rows: list[dict[str, object]]) -> dict[str, list[str]]:
    candidates = [r for r in rows if not r["is_reference"]]
    if not candidates:
        return {}
    specs = (
        ("pass_pct", "max"),
        ("window_f1", "max"),
        ("upper_f1", "max"),
        ("door_f1", "max"),
        ("fid", "min"),
        ("kid", "min"),
        ("c2st", "half"),
        ("group_loo_c2st", "half"),
        ("opening_fid", "min"),
        ("opening_kid", "min"),
    )
    out: dict[str, list[str]] = {}
    for key, goal in specs:
        vals: list[tuple[str, float]] = []
        for r in candidates:
            raw_v = r[key]
            if isinstance(raw_v, (int, float)):
                vals.append((str(r["method"]), float(raw_v)))
        if not vals:
            continue
        if goal == "max":
            target = max(v for _, v in vals)
            out[key] = [m for m, v in vals if v == target]
        elif goal == "min":
            target = min(v for _, v in vals)
            out[key] = [m for m, v in vals if v == target]
        else:
            target = min(abs(v - 0.5) for _, v in vals)
            out[key] = [m for m, v in vals if abs(v - 0.5) == target]
    return out


def _method_house_record(
    final_dir: Path, mode: str, method: str, house_id: str, sc: dict
) -> dict[str, object]:
    w = sc.get("window", [0, 0, 0])
    d = sc.get("door", [0, 0, 0])
    refusal = sc.get("refusal")
    mdir = final_dir / mode / method
    return {
        "status": str(sc.get("status") or "UNKNOWN"),
        "window_f1": _f1_from_counts(int(w[0]), int(w[1]), int(w[2])),
        "door_f1": _f1_from_counts(int(d[0]), int(d[1]), int(d[2])),
        "fails": list(sc.get("fails") or []),
        "refusal_code": refusal.get("code") if isinstance(refusal, dict) else None,
        "refusal_text": refusal.get("text") if isinstance(refusal, dict) else None,
        "has_json": (mdir / f"{house_id}.json").is_file(),
        "has_svg": (mdir / f"{house_id}.svg").is_file(),
        "has_png": (mdir / f"{house_id}.png").is_file(),
    }


def _build_house_entry(
    house_id: str,
    final_dir: Path,
    scores_all: dict[str, dict[str, dict[str, dict]]],
) -> dict[str, object]:
    modes_out: dict[str, object] = {}
    for mode in MODES:
        per_method = {
            method: _method_house_record(
                final_dir, mode, method, house_id,
                scores_all[mode].get(method, {}).get(house_id, {}),
            )
            for method, _ in METHODS
        }
        gpt = per_method["gpt"]
        genplan = per_method["genplan"]
        grid = per_method["grid"]
        manual = per_method["manual"]
        gpt_wf1 = float(gpt["window_f1"]) if isinstance(gpt["window_f1"], (int, float)) else 0.0
        grid_wf1 = float(grid["window_f1"]) if isinstance(grid["window_f1"], (int, float)) else 0.0
        gpt_better = bool(
            gpt["status"] == "PASS"
            and (genplan["status"] != "PASS" or gpt_wf1 > grid_wf1)
        )
        modes_out[mode] = {
            "gpt_status": gpt["status"],
            "manual_status": manual["status"],
            "gpt_better": gpt_better,
            "gpt_refused": gpt["status"] == "REFUSED",
            "manual_fail": manual["status"] == "FAIL",
            "methods": per_method,
        }
    return {"id": house_id, "origin": _house_origin(house_id), "modes": modes_out}


def _has_opening_only_metrics(modes_summary: dict[str, dict[str, object]]) -> bool:
    for mode_data in modes_summary.values():
        slices = mode_data.get("slices")
        if not isinstance(slices, dict):
            continue
        for sl in slices.values():
            rows = sl.get("rows", []) if isinstance(sl, dict) else []
            if any(
                r.get("opening_fid") is not None or r.get("group_loo_c2st") is not None
                for r in rows
            ):
                return True
    return False


def _load_test64(
    final_dir: Path,
    metrics_doc: str = "",
) -> tuple[dict[str, object], list[dict[str, object]], list[dict[str, object]]]:
    mm_raw = _read_json(final_dir / "millimetres.json")
    mm = mm_raw if isinstance(mm_raw, dict) else {}
    opening_raw = _read_json(final_dir / "opening_only.json")
    opening_only = opening_raw if isinstance(opening_raw, dict) else {}
    gf730_metrics, gf730_paired = _parse_gf730_section(metrics_doc)

    scores_all: dict[str, dict[str, dict[str, dict]]] = {}
    stats_all: dict[str, dict[str, dict[str, object]]] = {}
    all_ids: list[str] = []
    for mode in MODES:
        scores_all[mode] = {}
        stats_all[mode] = {}
        for method, _ in METHODS:
            sc = _read_json(final_dir / "scores" / mode / f"{method}.json")
            if isinstance(sc, dict):
                scores_all[mode][method] = sc
                if not all_ids:
                    all_ids = sorted(sc.keys())
            st = _read_json(final_dir / "stats" / mode / f"{method}.json")
            merged_st: dict[str, object] = dict(st) if isinstance(st, dict) else {}
            extra = opening_only.get(mode, {}).get(method)
            if isinstance(extra, dict):
                merged_st.update(extra)
            stats_all[mode][method] = merged_st

    modes_summary: dict[str, dict[str, object]] = {}
    for mode in MODES:
        slices = _slice_ids(all_ids, scores_all[mode])
        slice_tables: dict[str, object] = {}
        for slice_name, ids in slices.items():
            slice_gf730 = gf730_metrics.get(mode, {}).get(slice_name, {})
            rows: list[dict[str, object]] = []
            for method, _ in METHODS:
                st_slice = slice_gf730.get(method)
                if st_slice:
                    row_stats = dict(stats_all[mode].get(method) or {})
                    row_stats.update(st_slice)
                else:
                    row_stats = stats_all[mode].get(method)
                rows.append(
                    _aggregate_method_slice(
                        method,
                        ids,
                        scores_all[mode].get(method, {}),
                        row_stats,
                        mm.get(mode, {}).get(method),
                        has_slice_stats=bool(st_slice),
                    )
                )
            p_headers, p_rows = gf730_paired.get(mode, {}).get(slice_name, ([], []))
            slice_tables[slice_name] = {
                "count": len(ids),
                "rows": rows,
                "best": _best_methods(rows),
                "paired_headers": p_headers,
                "paired_rows": p_rows,
            }
        modes_summary[mode] = {"slices": slice_tables}

    houses = [_build_house_entry(hid, final_dir, scores_all) for hid in all_ids]
    checks_catalog = _extract_checks_catalog(final_dir, all_ids)
    methods_meta = [
        {"id": m, "label": lbl, "is_reference": m not in NON_REF_METHODS}
        for m, lbl in METHODS
    ]
    test64 = {
        "available": bool(all_ids),
        "total_houses": len(all_ids),
        "methods": methods_meta,
        "has_opening_only": _has_opening_only_metrics(modes_summary),
        "modes": modes_summary,
    }
    return test64, houses, checks_catalog


def _extract_checks_catalog(final_dir: Path, all_ids: list[str]) -> list[dict[str, object]]:
    if not all_ids:
        return []
    sample_rep = _read_json(final_dir / "reports" / "blind" / "gpt" / f"{all_ids[0]}.json")
    if not isinstance(sample_rep, dict) or not isinstance(sample_rep.get("checks"), dict):
        return []
    out: list[dict[str, object]] = []
    for cid, meta in sample_rep["checks"].items():
        if not isinstance(meta, dict):
            continue
        is_hard = bool(meta.get("hard"))
        is_info = meta.get("status") == "INFO" and not is_hard
        tier = "hard" if is_hard else ("info" if is_info else "soft")
        out.append({
            "id": str(cid),
            "tier": tier,
            "hard": is_hard,
            "title": str(meta.get("title") or cid),
            "group": str(meta.get("group") or ""),
            "unit": str(meta.get("unit") or ""),
        })
    return out


def _parse_md_table(doc_text: str, heading_marker: str) -> list[list[str]]:
    idx = doc_text.find(heading_marker)
    if idx < 0:
        return []
    lines = doc_text[idx:].splitlines()
    rows: list[list[str]] = []
    in_table = False
    for line in lines[1:]:
        stripped = line.strip()
        if stripped.startswith("|"):
            in_table = True
            rows.append([c.strip() for c in stripped.strip("|").split("|")])
        elif in_table:
            break
    return [rows[0], *rows[2:]] if len(rows) >= 3 else []


def _table_section(
    houses: list[dict[str, object]], table: list[list[str]], **extra: object
) -> dict[str, object]:
    return {
        "available": bool(houses),
        "summary_headers": table[0] if table else [],
        "summary_rows": table[1:] if len(table) >= 2 else [],
        "houses": houses,
        **extra,
    }


def _build_blender12(blender_dir: Path, fb_doc: str) -> dict[str, object]:
    table = _parse_md_table(fb_doc, "### Развёртки Blender")
    houses: list[dict[str, object]] = []
    b_dir = blender_dir / "blender"
    g_dir = blender_dir / "gpt"
    if b_dir.is_dir():
        for p in sorted(b_dir.glob("*.json")):
            hid = p.stem
            parts = hid.split("-")
            houses.append({
                "id": hid,
                "width_m": int(parts[0]) if len(parts) >= 4 and parts[0].isdigit() else 0,
                "depth_m": int(parts[1]) if len(parts) >= 4 and parts[1].isdigit() else 0,
                "floors": int(parts[2]) if len(parts) >= 4 and parts[2].isdigit() else 1,
                "roof": parts[3].lower() if len(parts) >= 4 else "",
                "has_blender": p.is_file(),
                "has_gpt": (g_dir / f"{hid}.json").is_file(),
            })
    return _table_section(houses, table, total=len(houses) or 12)


def _photo_cond_entry(hid: str, cond: str, sc: dict) -> dict[str, object]:
    return {
        "image_url": f"/api/lab/metrics/photo/{hid}-{cond}.png",
        "clipscore": round(float(sc["clipscore"]), 4) if "clipscore" in sc else None,
        "aesthetic": round(float(sc["aesthetic"]), 4) if "aesthetic" in sc else None,
        "pick_probability": (
            round(float(sc["pick_probability"]), 4) if "pick_probability" in sc else None
        ),
        "hpsv2": round(float(sc["hpsv2"]), 4) if "hpsv2" in sc else None,
    }


def _build_photo3(photo_dir: Path, fb_doc: str) -> dict[str, object]:
    table = _parse_md_table(fb_doc, "### Фото-домен · пилот на dev")
    scores_raw = _read_json(photo_dir / "scores.json")
    prompts_raw = _read_json(photo_dir / "prompts.json")
    scores = scores_raw if isinstance(scores_raw, dict) else {}
    prompts = prompts_raw if isinstance(prompts_raw, dict) else {}
    houses = [
        {
            "id": hid,
            "prompt": str(prompt),
            "plan_mask_url": f"/api/lab/metrics/photo/{hid}-plan.png",
            "gpt_mask_url": f"/api/lab/metrics/photo/{hid}-vector.png",
            "conditions": {
                cond: _photo_cond_entry(hid, cond, scores.get(f"{hid}-{cond}", {}))
                for cond in ("sdxl", "control", "gpt")
            },
        }
        for hid, prompt in sorted(prompts.items())
    ]
    return _table_section(houses, table)


def _build_diffusion(fb_doc: str) -> dict[str, object]:
    fail_table = _parse_md_table(fb_doc, "### Почему не прошли")
    return {
        "fail_headers": fail_table[0] if fail_table else [],
        "fail_rows": fail_table[1:] if len(fail_table) >= 2 else [],
        "methods": ["owl", "owl-snap", "seg", "seg-snap", "svgseg", "svgseg-snap"],
    }


def _clean_md(cell: str) -> str:
    return re.sub(r"\*\*([^*]+)\*\*", r"\1", cell).replace("`", "")


def _clean_rows(table: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    if not table:
        return [], []
    headers = [_clean_md(h) for h in table[0]]
    rows = [[_clean_md(c) for c in r] for r in table[1:]]
    return headers, rows


def _build_step1_e2e(metrics_doc: str, e2e_doc: str) -> tuple[dict[str, object], dict[str, object]]:
    exam_h, exam_r = _clean_rows(_parse_md_table(metrics_doc, "## 1. Шаг 1"))
    text_h, text_r = _clean_rows(_parse_md_table(metrics_doc, "## 4. Соответствие тексту"))
    step1 = {
        "exam_headers": exam_h,
        "exam_rows": exam_r,
        "text_headers": text_h,
        "text_rows": text_r,
    }

    cases_toml = REPO_ROOT / "tools" / "e2e_pilot_cases.toml"
    raw_cases = (
        tomllib.loads(cases_toml.read_text(encoding="utf-8"))["cases"]
        if cases_toml.is_file()
        else []
    )
    gpu_table = _parse_md_table(e2e_doc, "### Результаты GPU-прогона")
    if gpu_table:
        e2e_table = gpu_table
        e2e_runner = "gpu"
    else:
        e2e_table = _parse_md_table(e2e_doc, "## 2. Результаты сквозного прогона")
        e2e_runner = "cpu"
    by_id = {row[0].strip("`"): row for row in e2e_table[1:] if row}

    cases: list[dict[str, object]] = []
    for item in raw_cases:
        cid = str(item["id"])
        row = by_id.get(cid, [])
        fb_status = _clean_md(row[6]) if len(row) > 6 else "—"
        cases.append({
            "id": cid,
            "plan": str(item["plan"]),
            "footprint": str(item["footprint"]),
            "prompt": str(item["prompt"]),
            "sides_openings": row[3] if len(row) > 3 else "—",
            "spec_summary": _clean_md(row[4]) if len(row) > 4 else "—",
            "validator": row[5] if len(row) > 5 else "—",
            "facadebench": fb_status,
            "passed": fb_status.startswith("PASS"),
            "time_s": row[7] if len(row) > 7 else "—",
        })
    return step1, {
        "runner": e2e_runner,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["passed"]),
        "cases": cases,
    }


def _build_facadebench_2afc(
    final_dir: Path,
    fb_doc: str,
    checks_catalog: list[dict[str, object]],
) -> tuple[dict[str, object], dict[str, object]]:
    sens_h, sens_r = _clean_rows(_parse_md_table(fb_doc, "### Чувствительность PASS"))
    def_h, def_r = _clean_rows(_parse_md_table(fb_doc, "### Чувствительность `FacadeBench 0.2.1`"))
    facadebench = {
        "profile": "facadebench/0.2.1",
        "total_checks": len(checks_catalog) or 47,
        "checks": checks_catalog,
        "pass_sensitivity_headers": sens_h,
        "pass_sensitivity_rows": sens_r,
        "defects_headers": def_h,
        "defects_rows": def_r,
    }

    p24 = _read_json(final_dir / "panel24.json")
    p32 = _read_json(final_dir / "panel32.json")
    votes_summary = _read_json(final_dir / "2afc_summary.json")
    if isinstance(votes_summary, dict) and votes_summary.get("status") == "ready":
        two_afc = dict(votes_summary)
    else:
        two_afc = {
            "status": "awaiting_votes",
            "panel24_pairs": len(p24) if isinstance(p24, list) else 144,
            "panel32_pairs": len(p32) if isinstance(p32, list) else 192,
            "davidson_bt": [],
            "non_raster_roc_auc": None,
            "krippendorff_alpha": None,
            "itt_vs_conditional": [],
            "note": (
                "Пары 2AFC собраны; после завершения разметки людьми сводка Davidson BT, "
                "non-raster ROC-AUC, α Криппендорфа и ITT vs conditional подхватятся "
                "автоматически из 2afc_summary.json."
            ),
        }
    return facadebench, two_afc


def build_hub(
    *,
    final_dir: Path = DEFAULT_FINAL,
    blender_dir: Path = DEFAULT_BLENDER,
    photo_dir: Path = DEFAULT_PHOTO,
) -> dict[str, object]:
    """Собрать полный канонический словарь `metrics_hub`."""
    metrics_doc = (REPO_ROOT / "docs" / "metrics-results.md").read_text(encoding="utf-8")
    fb_doc = (REPO_ROOT / "docs" / "facadebench-baselines.md").read_text(encoding="utf-8")
    e2e_doc = (REPO_ROOT / "docs" / "e2e-pilot.md").read_text(encoding="utf-8")

    test64, houses, checks_catalog = _load_test64(final_dir, metrics_doc)
    step1, e2e17 = _build_step1_e2e(metrics_doc, e2e_doc)
    facadebench, two_afc = _build_facadebench_2afc(final_dir, fb_doc, checks_catalog)
    return {
        "schema_version": 1,
        "test64": test64,
        "houses": houses,
        "blender12": _build_blender12(blender_dir, fb_doc),
        "diffusion": _build_diffusion(fb_doc),
        "photo3": _build_photo3(photo_dir, fb_doc),
        "step1": step1,
        "e2e17": e2e17,
        "facadebench": facadebench,
        "two_afc": two_afc,
    }


def selftest() -> int:
    lo, hi = _wilson_ci(57, 64)
    if not (78.0 < lo < 89.0 < hi < 96.0):
        return 1
    if _f1_from_counts(2, 1, 1) != 0.6667:
        return 1
    if (_house_origin("st-123"), _house_origin("ffh-a"), _house_origin("sd-b")) != (
        "stroim", "ffh", "sd"
    ):
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build canonical metrics_hub.json for Lab")
    parser.add_argument(
        "--final-dir", type=Path,
        default=Path(os.environ.get("GENFACADE_METRICS_FINAL_DIR", str(DEFAULT_FINAL))),
    )
    parser.add_argument(
        "--blender-dir", type=Path,
        default=Path(os.environ.get("GENFACADE_METRICS_BLENDER_DIR", str(DEFAULT_BLENDER))),
    )
    parser.add_argument(
        "--photo-dir", type=Path,
        default=Path(os.environ.get("GENFACADE_METRICS_PHOTO_DIR", str(DEFAULT_PHOTO))),
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    hub = build_hub(
        final_dir=args.final_dir,
        blender_dir=args.blender_dir,
        photo_dir=args.photo_dir,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(hub, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    print(f"wrote {args.out} ({args.out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
