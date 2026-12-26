"""Метрики round-trip и строгий split-gate чтения train (gf#862, Блок 1)."""

import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import median
from typing import Any
from xml.etree import ElementTree

from genfacade.schema import ElementClass, OpeningKind, Sample, Source, Split
from tools.hybrid.gf862.grid.codec import decode_house, encode_house, snap_grid
from tools.hybrid.gf862.grid.render import render_walls
from tools.hybrid.gf862.grid.schema import FLOOR_HEIGHT_M, HEAD_EXCEPTION_M, AxisMode

TRACKED_CLASSES = frozenset({ElementClass.WINDOW, ElementClass.DOOR, ElementClass.GARAGE_DOOR})
ROUNDTRIP_PASS_M = 0.05
MODE2_TOL_M = 1e-8
SPLIT_HEADER_RE = re.compile(r'"split"\s*:\s*"([^"]+)"')
PEEK_CHUNK_BYTES = 4096


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _peek_split(path: Path) -> str | None:
    """Читает метку split по заголовку файла до вызова json.loads."""
    tail = ""
    with path.open("r", encoding="utf-8") as handle:
        while True:
            chunk = handle.read(PEEK_CHUNK_BYTES)
            if not chunk:
                return None
            window = tail + chunk
            match = SPLIT_HEADER_RE.search(window)
            if match is not None:
                return match.group(1)
            tail = window[-128:]


def read_train_sample(path: Path) -> Sample:
    """Проверяет split == 'train' до json.loads; test/val никогда не парсятся."""
    split_val = _peek_split(path)
    if split_val != Split.TRAIN.value:
        raise PermissionError(f"Refusing non-train split {split_val!r} in {path.name}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("split") != Split.TRAIN.value:
        raise PermissionError(f"Refusing non-train split in {path.name}")
    return Sample.model_validate(raw)


def _quantile_linear(values: list[float], frac: float) -> float:
    """Линейный квантиль (аналог numpy.quantile(..., method='linear'))."""
    if not values:
        return 0.0
    ordered = sorted(values)
    pos = frac * (len(ordered) - 1)
    lo = int(math.floor(pos))
    hi = min(len(ordered) - 1, lo + 1)
    weight = pos - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * weight, 6)


def _morphology_of(sample: Sample) -> str:
    sides = len(sample.sheet.facades)
    if sides == 4:
        return f"rect_{sample.sheet.spec.floors}F"
    return f"poly{sides}_{sample.sheet.spec.floors}F"


def _hard_control_map(sample: Sample) -> dict[tuple[int, str], dict[str, float]]:
    """Жёсткий контроль: один общий верх окон на этаж дома с шагом 50 мм."""
    heights = sample.sheet.spec.floor_heights_m
    default_fh = float(median(heights)) if heights else FLOOR_HEIGHT_M
    heads_by_floor: dict[int, list[float]] = {}
    items: list[tuple[int, int, Any]] = []
    for facade in sample.sheet.facades:
        s_idx = facade.side.index
        for elem in facade.elements:
            if elem.cls not in TRACKED_CLASSES:
                continue
            fl = (
                elem.floor
                if elem.floor is not None
                else max(0, int((elem.y_m + 1e-6) / default_fh))
            )
            items.append((s_idx, fl, elem))
            if elem.cls is ElementClass.WINDOW:
                heads_by_floor.setdefault(fl, []).append(elem.y_m + elem.h_m)
    common_head = {fl: snap_grid(float(median(hs))) for fl, hs in heads_by_floor.items()}
    result: dict[tuple[int, str], dict[str, float]] = {}
    for s_idx, fl, elem in items:
        x_q = snap_grid(elem.x_m)
        w_q = snap_grid(elem.w_m)
        y_q = snap_grid(elem.y_m)
        if elem.cls is ElementClass.WINDOW:
            head_q = common_head.get(fl, snap_grid(elem.y_m + elem.h_m))
        else:
            head_q = snap_grid(elem.y_m + elem.h_m)
        h_q = round(head_q - y_q, 6)
        err = round(
            max(
                abs(elem.x_m - x_q),
                abs(elem.y_m - y_q),
                abs(elem.w_m - w_q),
                abs(elem.h_m - h_q),
                abs((elem.y_m + elem.h_m) - head_q),
            ),
            6,
        )
        result[(s_idx, elem.id)] = {
            "x": x_q,
            "y": y_q,
            "w": w_q,
            "h": h_q,
            "head": head_q,
            "max_err_m": err,
        }
    return result


def _match_multiset(
    expected: list[tuple[int, float, float]],
    actual: list[tuple[int, float, float, bool]],
    tol: float = MODE2_TOL_M,
) -> tuple[list[dict[str, Any]], int, int]:
    """Сопоставляет (side, x, width) с учётом кратностей и точности 1e-8."""
    used: set[int] = set()
    pairs: list[dict[str, Any]] = []
    missing = 0
    for side_idx, ex_x, ex_w in expected:
        found_idx: int | None = None
        for a_idx, (a_side, a_x, a_w, _) in enumerate(actual):
            if a_idx in used or a_side != side_idx:
                continue
            if abs(a_x - ex_x) <= tol and abs(a_w - ex_w) <= tol:
                found_idx = a_idx
                break
        if found_idx is None:
            missing += 1
            pairs.append(
                {
                    "expected": {"side": side_idx, "x": ex_x, "w": ex_w},
                    "actual": None,
                    "matched": False,
                }
            )
            continue
        used.add(found_idx)
        a_side, a_x, a_w, added = actual[found_idx]
        pairs.append(
            {
                "expected": {"side": side_idx, "x": ex_x, "w": ex_w},
                "actual": {
                    "side": a_side,
                    "x": a_x,
                    "w": a_w,
                    "added_from_plan": added,
                },
                "dx": abs(a_x - ex_x),
                "dw": abs(a_w - ex_w),
                "matched": True,
            }
        )
    extra = len(actual) - len(used)
    return pairs, missing, extra


def _parse_svg_openings(svg_text: str) -> list[tuple[int, float, float, bool]]:
    # SVG порождён собственным render_walls() в этом же процессе.
    root = ElementTree.fromstring(svg_text)  # noqa: S314
    found: list[tuple[int, float, float, bool]] = []
    for elem in root.iter():
        if "data-wall" not in elem.attrib:
            continue
        wall_idx = int(elem.attrib["data-wall"])
        for child in elem.iter():
            if "data-x" in child.attrib and "data-w" in child.attrib:
                found.append(
                    (wall_idx, float(child.attrib["data-x"]), float(child.attrib["data-w"]), False)
                )
    return found


def verify_mode2_e2e(
    sample: Sample,
    decoded_walls: list[dict[str, Any]],
    svg_text: str,
) -> dict[str, Any]:
    """Сквозная проверка Режима 2: plan -> primitive -> decode_house -> SVG (1e-8)."""
    exp_wins: list[tuple[int, float, float]] = []
    exp_doors: list[tuple[int, float, float]] = []
    if sample.plan is not None:
        for side in sample.plan.sides:
            for op in side.openings:
                if not op.external:
                    continue
                target = (side.index, op.x_m, op.width_m)
                if op.kind is OpeningKind.WINDOW:
                    exp_wins.append(target)
                else:
                    exp_doors.append(target)

    dec_wins: list[tuple[int, float, float, bool]] = []
    dec_doors: list[tuple[int, float, float, bool]] = []
    for dec_wall in decoded_walls:
        s_idx = int(dec_wall["side_index"])
        for opening in dec_wall["openings"]:
            item = (
                s_idx,
                float(opening["x"]),
                float(opening["w"]),
                bool(opening.get("added_from_plan")),
            )
            if opening["kind"] == OpeningKind.WINDOW.value:
                dec_wins.append(item)
            else:
                dec_doors.append(item)

    win_pairs, win_missing, win_extra = _match_multiset(exp_wins, dec_wins)
    door_pairs, door_missing, door_extra = _match_multiset(exp_doors, dec_doors)

    svg_items = _parse_svg_openings(svg_text)
    svg_side_by_pos = {i: decoded_walls[i]["side_index"] for i in range(len(decoded_walls))}
    svg_remapped = [(svg_side_by_pos.get(w, w), x, wd, False) for w, x, wd, _ in svg_items]
    svg_all_pairs, svg_missing, _ = _match_multiset([*exp_wins, *exp_doors], svg_remapped)
    svg_win_pairs, svg_win_missing, _ = _match_multiset(exp_wins, svg_remapped)
    return {
        "id": sample.id,
        "source": sample.source.value,
        "windows_expected": len(exp_wins),
        "windows_matched_decode": len(exp_wins) - win_missing,
        "windows_matched_svg": len(exp_wins) - svg_win_missing,
        "windows_added_from_plan": sum(
            1 for p in win_pairs if p["matched"] and p["actual"] and p["actual"]["added_from_plan"]
        ),
        "windows_missing": win_missing,
        "windows_extra_non_plan": win_extra,
        "doors_expected": len(exp_doors),
        "doors_matched_decode": len(exp_doors) - door_missing,
        "doors_added_from_plan": sum(
            1 for p in door_pairs if p["matched"] and p["actual"] and p["actual"]["added_from_plan"]
        ),
        "doors_missing": door_missing,
        "doors_extra_non_plan": door_extra,
        "svg_all_missing": svg_missing,
        "svg_all_expected": len(exp_wins) + len(exp_doors),
        "svg_all_matched": len(svg_all_pairs) - svg_missing,
        "window_pairs": win_pairs,
        "door_pairs": door_pairs,
    }


def _aggregate_mode2_e2e(records: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "houses": len(records),
        "windows_expected": sum(r["windows_expected"] for r in records),
        "windows_matched_decode": sum(r["windows_matched_decode"] for r in records),
        "windows_matched_svg": sum(r["windows_matched_svg"] for r in records),
        "windows_added_from_plan": sum(r["windows_added_from_plan"] for r in records),
        "windows_missing": sum(r["windows_missing"] for r in records),
        "doors_expected": sum(r["doors_expected"] for r in records),
        "doors_matched_decode": sum(r["doors_matched_decode"] for r in records),
        "doors_added_from_plan": sum(r["doors_added_from_plan"] for r in records),
        "doors_missing": sum(r["doors_missing"] for r in records),
        "svg_all_expected": sum(r["svg_all_expected"] for r in records),
        "svg_all_matched": sum(r["svg_all_matched"] for r in records),
        "svg_all_missing": sum(r["svg_all_missing"] for r in records),
    }


def _compare_opening(
    side_index: int,
    orig: Any,
    dec: dict[str, Any],
    hard: dict[str, float],
) -> dict[str, Any]:
    orig_head = round(orig.y_m + orig.h_m, 6)
    dx = abs(orig.x_m - float(dec["x"]))
    dy = abs(orig.y_m - float(dec["y"]))
    dw = abs(orig.w_m - float(dec["w"]))
    dh = abs(orig.h_m - float(dec["h"]))
    d_head = abs(orig_head - float(dec["head"]))
    max_err = max(dx, dy, dw, dh, d_head)
    head_res = float(dec["head_residual_m"])
    return {
        "side": side_index,
        "id": orig.id,
        "kind": dec["kind"],
        "orig": {
            "x": round(orig.x_m, 6),
            "y": round(orig.y_m, 6),
            "w": round(orig.w_m, 6),
            "h": round(orig.h_m, 6),
            "head": orig_head,
        },
        "flex": {
            "x": round(float(dec["x"]), 6),
            "y": round(float(dec["y"]), 6),
            "w": round(float(dec["w"]), 6),
            "h": round(float(dec["h"]), 6),
            "head": round(float(dec["head"]), 6),
        },
        "hard": {
            "x": hard["x"],
            "y": hard["y"],
            "w": hard["w"],
            "h": hard["h"],
            "head": hard["head"],
        },
        "dx": round(dx, 6),
        "dy": round(dy, 6),
        "dw": round(dw, 6),
        "dh": round(dh, 6),
        "d_head": round(d_head, 6),
        "max_err_m": round(max_err, 6),
        "hard_max_err_m": hard["max_err_m"],
        "head_residual_m": head_res,
        "is_head_exception": abs(head_res) > HEAD_EXCEPTION_M,
        "fixed_from_plan": bool(dec["fixed_from_plan"]),
    }


def evaluate_roundtrip(sample: Sample, *, mode2: bool = False) -> dict[str, Any]:
    """Считает точность round-trip по ВСЕМ окнам и дверям дома (срез без остатков — отдельно)."""
    grid = encode_house(sample, mode2=mode2)
    decoded_walls = decode_house(grid)
    hard_map = _hard_control_map(sample)
    rows: list[dict[str, Any]] = []
    losses = 0
    windows_count = 0
    doors_count = 0

    for facade, dec_wall in zip(sample.sheet.facades, decoded_walls, strict=True):
        s_idx = facade.side.index
        dec_by_id = {o["id"]: o for o in dec_wall["openings"]}
        for elem in facade.elements:
            if elem.cls not in TRACKED_CLASSES:
                continue
            if elem.cls is ElementClass.WINDOW:
                windows_count += 1
            else:
                doors_count += 1
            dec = dec_by_id.get(elem.id)
            if dec is None:
                losses += 1
                continue
            rows.append(_compare_opening(s_idx, elem, dec, hard_map[(s_idx, elem.id)]))

    # Основной расчёт — по ВСЕМ проёмам без исключения остатков.
    all_errs = [r["max_err_m"] for r in rows]
    no_res_errs = [r["max_err_m"] for r in rows if not r["is_head_exception"]]
    hard_errs = [r["hard_max_err_m"] for r in rows]
    head_exceptions = sum(1 for r in rows if r["is_head_exception"])
    mode2_rows = [r for r in rows if r["fixed_from_plan"]]
    axis_counts = {m.value: 0 for m in AxisMode}
    spans_wide = 0
    shapes: dict[str, int] = {}
    for wall in grid.walls:
        axis_counts[wall.axis_mode.value] += 1
        for prim in wall.primitives:
            if prim.span_end > prim.span_start:
                spans_wide += 1
            shapes[prim.shape.value] = shapes.get(prim.shape.value, 0) + 1

    empty = (windows_count + doors_count) == 0
    p95_all = _quantile_linear(all_errs, 0.95)
    p95_no_res = _quantile_linear(no_res_errs, 0.95)
    house_ok = (not empty) and losses == 0 and p95_all <= ROUNDTRIP_PASS_M + 1e-9
    house_ok_no_res = (not empty) and losses == 0 and p95_no_res <= ROUNDTRIP_PASS_M + 1e-9
    svg_text = render_walls(decoded_walls) if mode2 else ""
    mode2_e2e = verify_mode2_e2e(sample, decoded_walls, svg_text) if mode2 else None
    mode2_plan_total = (
        mode2_e2e["windows_expected"] + mode2_e2e["doors_expected"] if mode2_e2e else 0
    )
    mode2_plan_preserved = (
        mode2_e2e["windows_matched_decode"] + mode2_e2e["doors_matched_decode"] if mode2_e2e else 0
    )
    return {
        "id": sample.id,
        "source": sample.source.value,
        "morphology": _morphology_of(sample),
        "floors": sample.sheet.spec.floors,
        "openings_total": windows_count + doors_count,
        "windows": windows_count,
        "doors": doors_count,
        "losses": losses,
        "p50_err_m": _quantile_linear(all_errs, 0.50),
        "p95_err_m": p95_all,
        "max_err_m": round(max(all_errs), 6) if all_errs else 0.0,
        "no_residual_p50_err_m": _quantile_linear(no_res_errs, 0.50),
        "no_residual_p95_err_m": p95_no_res,
        "no_residual_max_err_m": round(max(no_res_errs), 6) if no_res_errs else 0.0,
        "hard_p95_err_m": _quantile_linear(hard_errs, 0.95),
        "hard_max_err_m": round(max(hard_errs), 6) if hard_errs else 0.0,
        "house_ok": house_ok,
        "house_ok_no_residual": house_ok_no_res,
        "empty": empty,
        "head_exceptions": head_exceptions,
        "axis_modes": axis_counts,
        "spans_wide": spans_wide,
        "shapes": shapes,
        "elevation_groups": len(grid.elevation_groups),
        "mode2_plan_total": mode2_plan_total,
        "mode2_plan_preserved": mode2_plan_preserved,
        "mode2_matched": len(mode2_rows),
        "mode2_max_dx_m": round(max((r["dx"] for r in mode2_rows), default=0.0), 6),
        "mode2_max_dw_m": round(max((r["dw"] for r in mode2_rows), default=0.0), 6),
        "mode2_e2e": mode2_e2e,
        "openings": rows,
        "decoded_walls": decoded_walls,
    }


def aggregate_roundtrip(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Сводит per-house отчёты в summary.json (основной расчёт — все проёмы)."""
    all_errs = [o["max_err_m"] for rec in records for o in rec["openings"]]
    no_res_errs = [
        o["max_err_m"] for rec in records for o in rec["openings"] if not o["is_head_exception"]
    ]
    hard_errs = [o["hard_max_err_m"] for rec in records for o in rec["openings"]]
    axis_totals = {m.value: 0 for m in AxisMode}
    by_morph: dict[str, dict[str, int]] = {}
    for rec in records:
        for mode, count in rec["axis_modes"].items():
            axis_totals[mode] += count
        m_key = rec.get("morphology", "unknown")
        bucket = by_morph.setdefault(m_key, {"houses": 0, "openings": 0, "exceptions": 0})
        bucket["houses"] += 1
        bucket["openings"] += rec["openings_total"]
        bucket["exceptions"] += rec["head_exceptions"]
    openings_total = sum(r["openings_total"] for r in records)
    head_exceptions = sum(r["head_exceptions"] for r in records)
    return {
        "houses": len(records),
        "houses_ok": sum(1 for r in records if r.get("house_ok")),
        "houses_ok_no_residual": sum(1 for r in records if r.get("house_ok_no_residual")),
        "houses_empty": sum(1 for r in records if r.get("empty")),
        "openings_total": openings_total,
        "windows": sum(r["windows"] for r in records),
        "doors": sum(r["doors"] for r in records),
        "losses": sum(r["losses"] for r in records),
        "head_exceptions": head_exceptions,
        "head_exception_share": round(head_exceptions / openings_total, 6)
        if openings_total
        else 0.0,
        "p50_err_m": _quantile_linear(all_errs, 0.50),
        "p95_err_m": _quantile_linear(all_errs, 0.95),
        "max_err_m": round(max(all_errs), 6) if all_errs else 0.0,
        "no_residual_p50_err_m": _quantile_linear(no_res_errs, 0.50),
        "no_residual_p95_err_m": _quantile_linear(no_res_errs, 0.95),
        "no_residual_max_err_m": round(max(no_res_errs), 6) if no_res_errs else 0.0,
        "hard_control_p50_err_m": _quantile_linear(hard_errs, 0.50),
        "hard_control_p95_err_m": _quantile_linear(hard_errs, 0.95),
        "hard_control_max_err_m": round(max(hard_errs), 6) if hard_errs else 0.0,
        "axis_modes": axis_totals,
        "spans_wide": sum(r["spans_wide"] for r in records),
        "mode2_plan_total": sum(r.get("mode2_plan_total", 0) for r in records),
        "mode2_plan_preserved": sum(r.get("mode2_plan_preserved", 0) for r in records),
        "mode2_matched": sum(r["mode2_matched"] for r in records),
        "mode2_max_dx_m": round(max((r["mode2_max_dx_m"] for r in records), default=0.0), 6),
        "mode2_max_dw_m": round(max((r["mode2_max_dw_m"] for r in records), default=0.0), 6),
        "by_morphology": by_morph,
    }


def _collect_train_files(directory: Path, limit: int | None) -> list[Path]:
    found: list[Path] = []
    for path in sorted(directory.glob("*.json")):
        if path.name.startswith("_"):
            continue
        if _peek_split(path) == Split.TRAIN.value:
            found.append(path)
        if limit is not None and len(found) >= limit:
            break
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="gf#862 Block 1 round-trip CLI (train only)")
    parser.add_argument("--manual-dir", type=Path, required=True)
    parser.add_argument("--buildingnet-dir", type=Path, required=True)
    parser.add_argument("--buildingnet-limit", type=int, default=100)
    parser.add_argument("--out", type=Path, default=Path("outputs/gf862/grid"))
    parser.add_argument("--sample-svgs", type=int, default=6)
    args = parser.parse_args(argv)

    args.out.mkdir(parents=True, exist_ok=True)
    svg_dir = args.out / "svg"
    svg_dir.mkdir(parents=True, exist_ok=True)

    def _trim(rec: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in rec.items() if k not in ("decoded_walls", "mode2_e2e")}

    code_hashes = {p.name: _sha256_file(p) for p in sorted(Path(__file__).parent.glob("*.py"))}
    manual_paths = _collect_train_files(args.manual_dir, None)
    bnet_paths = _collect_train_files(args.buildingnet_dir, args.buildingnet_limit)
    records: list[dict[str, Any]] = []
    mode2_records: list[dict[str, Any]] = []
    mode2_manual: list[dict[str, Any]] = []
    mode2_bnet: list[dict[str, Any]] = []
    refusals: list[dict[str, str]] = []
    svg_counts = {Source.MANUAL: 0, Source.BUILDINGNET: 0}

    for path in [*manual_paths, *bnet_paths]:
        try:
            sample = read_train_sample(path)
            rec = evaluate_roundtrip(sample, mode2=False)
        except Exception as exc:  # noqa: BLE001
            refusals.append({"file": path.name, "error": str(exc)})
            continue
        src = sample.source
        if src in svg_counts and svg_counts[src] < max(1, args.sample_svgs // 2):
            svg_text = render_walls(rec["decoded_walls"])
            (svg_dir / f"{sample.id}.svg").write_text(svg_text, encoding="utf-8")
            svg_counts[src] += 1
        records.append(rec)
        if sample.plan is not None:
            m2 = evaluate_roundtrip(sample, mode2=True)
            mode2_records.append(m2)
            if src is Source.MANUAL:
                mode2_manual.append(m2)
            elif src is Source.BUILDINGNET:
                mode2_bnet.append(m2)

    e2e_all = [r["mode2_e2e"] for r in mode2_records if r["mode2_e2e"] is not None]
    e2e_manual = [r["mode2_e2e"] for r in mode2_manual if r["mode2_e2e"] is not None]
    e2e_bnet = [r["mode2_e2e"] for r in mode2_bnet if r["mode2_e2e"] is not None]
    summary = {
        "code_sha256": code_hashes,
        "manual_files": len(manual_paths),
        "buildingnet_files": len(bnet_paths),
        "refusals": refusals,
        "manual": aggregate_roundtrip([r for r in records if r["source"] == Source.MANUAL.value]),
        "buildingnet": aggregate_roundtrip(
            [r for r in records if r["source"] == Source.BUILDINGNET.value]
        ),
        "all": aggregate_roundtrip(records),
        "mode2_e2e": {
            "all": _aggregate_mode2_e2e(e2e_all),
            "manual": _aggregate_mode2_e2e(e2e_manual),
            "buildingnet": _aggregate_mode2_e2e(e2e_bnet),
        },
    }
    (args.out / "raw.json").write_text(
        json.dumps([_trim(r) for r in records], indent=2) + "\n", encoding="utf-8"
    )
    (args.out / "mode2_raw.json").write_text(json.dumps(e2e_all, indent=2) + "\n", encoding="utf-8")
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
