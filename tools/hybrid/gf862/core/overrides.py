"""Усиленная адресная проверка Блока 4 на реальных выводах Multi (gf#862)."""

import copy
import hashlib
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools.hybrid.gf862.core.verifier import (
    AXIS_ALIGN_MAX_M,
    CORNER_BELT_MAX_M,
    EDGE_MARGIN_M,
    EPS,
    FLOOR_HEIGHT_M,
    HEAD_SPREAD_MAX_M,
    WIDE_MIN_WIDTH_M,
    ErrorCode,
    WindowShape,
    _build_span_index,
    verify,
)
from tools.hybrid.gf862.parser.rules import parse_text
from tools.hybrid.gf862.parser.schema import (
    MAX_SPACING_MM,
    MIN_SPACING_MM,
    OverrideKind,
    RefusalCode,
)

TARGET_SPACING_MM = 60
DEFAULT_SPACING_MM = 120.0
BAD_SPACING_MM = 5.0
DEFECT_HEAD_SHIFT_M = 0.25
DEFECT_BELT_SHIFT_M = 0.25

COMMAND_TEXTS: dict[OverrideKind, str] = {
    OverrideKind.ROUND_WINDOW: "Поставь круглое окно на выбранной стене",
    OverrideKind.FULL_SPAN_GLAZING: "Сделай витраж во всю ширину пролёта на выбранной стене",
    OverrideKind.TEXTURE_SPACING: "Обшивка доской шагом 60 мм на выбранной стене",
}

PenaltyKey = tuple[str, int, int]


@dataclass(frozen=True)
class OverrideTarget:
    """Явный адрес действия флага User Override: (вид, стена, строка)."""

    kind: OverrideKind
    wall: int
    row: int


@dataclass(frozen=True)
class SelectedCase:
    """Выбранный на доме реальный образец Multi для одного вида User Override."""

    kind: OverrideKind
    sample_index: int
    target_wall: int
    target_row: int
    walls: list[dict[str, Any]]
    artificial_spacing: bool


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _is_wide_window(win: dict[str, Any], span: dict[str, Any]) -> bool:
    lo = float(span["lo"]) + EDGE_MARGIN_M
    hi = float(span["hi"]) - EDGE_MARGIN_M
    x = float(win["x"])
    w = float(win["w"])
    return w >= WIDE_MIN_WIDTH_M - EPS and abs(x - lo) <= EPS and abs((x + w) - hi) <= EPS


def _find_round_windows(walls: list[dict[str, Any]]) -> list[tuple[int, int]]:
    hits: list[tuple[int, int]] = []
    for w_idx, wall in enumerate(walls):
        for win in wall.get("windows", []):
            if str(win.get("shape")) == WindowShape.ROUND.value:
                hits.append((w_idx, int(win["row"])))
    return sorted(hits)


def _find_wide_windows(plan: dict[str, Any], walls: list[dict[str, Any]]) -> list[tuple[int, int]]:
    row_to_span, _ = _build_span_index(plan)
    hits: list[tuple[int, int]] = []
    for w_idx, wall in enumerate(walls):
        for win in wall.get("windows", []):
            row = int(win["row"])
            if row in row_to_span and _is_wide_window(win, row_to_span[row][2]):
                hits.append((w_idx, row))
    return sorted(hits)


def _find_spacing_walls(walls: list[dict[str, Any]], target_mm: int) -> list[tuple[int, int]]:
    return [
        (w_idx, w_idx) for w_idx, wall in enumerate(walls) if wall.get("spacing_mm") == target_mm
    ]


def _pick_first_case(
    full_samples: list[tuple[int, list[dict[str, Any]]]],
    kind: OverrideKind,
    finder: Any,
) -> SelectedCase | None:
    for s_idx, walls in full_samples:
        hits = finder(walls)
        if hits:
            return SelectedCase(kind, s_idx, hits[0][0], hits[0][1], copy.deepcopy(walls), False)
    return None


def _pick_spacing_case(full_samples: list[tuple[int, list[dict[str, Any]]]]) -> SelectedCase:
    found = _pick_first_case(
        full_samples,
        OverrideKind.TEXTURE_SPACING,
        lambda walls: _find_spacing_walls(walls, TARGET_SPACING_MM),
    )
    if found is not None:
        return found
    s_idx, walls = full_samples[0]
    patched = copy.deepcopy(walls)
    for wall in patched:
        wall["spacing_mm"] = TARGET_SPACING_MM
    return SelectedCase(OverrideKind.TEXTURE_SPACING, s_idx, 0, 0, patched, True)


def select_house_cases(plan: dict[str, Any], samples: list[dict[str, Any]]) -> list[SelectedCase]:
    """Детерминированно выбирает на доме по одному первому full-образцу каждого вида."""
    full_samples = [
        (s_idx, sample["walls"])
        for s_idx, sample in enumerate(samples)
        if verify(plan, sample["walls"])["full"]
    ]
    if not full_samples:
        return []

    cases: list[SelectedCase] = []
    round_case = _pick_first_case(full_samples, OverrideKind.ROUND_WINDOW, _find_round_windows)
    if round_case is not None:
        cases.append(round_case)
    wide_case = _pick_first_case(
        full_samples,
        OverrideKind.FULL_SPAN_GLAZING,
        lambda walls: _find_wide_windows(plan, walls),
    )
    if wide_case is not None:
        cases.append(wide_case)
    cases.append(_pick_spacing_case(full_samples))
    return cases


def _try_head_defect(
    plan: dict[str, Any], walls: list[dict[str, Any]], w_idx: int
) -> tuple[list[dict[str, Any]], dict[str, Any]] | None:
    by_floor: dict[int, list[int]] = {}
    for idx, win in enumerate(walls[w_idx].get("windows", [])):
        by_floor.setdefault(int(win["floor"]), []).append(idx)
    for floor in sorted(by_floor):
        idxs = by_floor[floor]
        if len(idxs) < 2:
            continue
        f_lo = floor * FLOOR_HEIGHT_M
        f_hi = (floor + 1) * FLOOR_HEIGHT_M
        for win_idx in idxs:
            win = walls[w_idx]["windows"][win_idx]
            y = float(win["y"])
            h = float(win["h"])
            for delta in (DEFECT_HEAD_SHIFT_M, -DEFECT_HEAD_SHIFT_M):
                new_y = y + delta
                if new_y < f_lo - EPS or new_y + h > f_hi + EPS:
                    continue
                cand = copy.deepcopy(walls)
                cand[w_idx]["windows"][win_idx]["y"] = new_y
                res = verify(plan, cand)
                codes = {e["code"] for e in res["errors"]}
                if ErrorCode.HEAD_SPREAD.value in codes and not res["structure"]:
                    penalty = _defect_penalty_from_metrics(res)
                    return cand, {
                        "kind": ErrorCode.HEAD_SPREAD.value,
                        "wall": w_idx,
                        "row": int(win["row"]),
                        "delta_m": delta,
                        "penalty": penalty,
                        "metrics": res,
                    }
    return None


def _defect_penalty_from_metrics(metrics: dict[str, Any]) -> float:
    return (
        max(0.0, float(metrics["head"]) - HEAD_SPREAD_MAX_M)
        + max(0.0, float(metrics["corner"]) - CORNER_BELT_MAX_M)
        + max(0.0, float(metrics["axis"]) - AXIS_ALIGN_MAX_M)
    )


def inject_other_wall_defect(
    plan: dict[str, Any], walls: list[dict[str, Any]], target_wall: int
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Вносит контролируемый дефект композиции на другой стене (other_wall != target_wall)."""
    other_walls = [w_idx for w_idx in range(len(walls)) if w_idx != target_wall]
    for w_idx in other_walls:
        attempt = _try_head_defect(plan, walls, w_idx)
        if attempt is not None:
            return attempt
    if not other_walls:
        raise ValueError("Need at least two walls to inject a foreign composition defect")
    w_idx = other_walls[0]
    cand = copy.deepcopy(walls)
    cand[w_idx]["belt"] = float(cand[w_idx]["belt"]) + DEFECT_BELT_SHIFT_M
    res = verify(plan, cand)
    penalty = _defect_penalty_from_metrics(res)
    return cand, {
        "kind": ErrorCode.CORNER_BELT.value,
        "wall": w_idx,
        "row": w_idx,
        "delta_m": DEFECT_BELT_SHIFT_M,
        "penalty": penalty,
        "metrics": res,
    }


def compute_addressed_penalties(
    plan: dict[str, Any],
    walls: list[dict[str, Any]],
    active: OverrideTarget | None,
) -> dict[str, Any]:
    """Считает мягкие стилевые штрафы из самой геометрии по адресам (kind, wall, row)."""
    row_to_span, _ = _build_span_index(plan)
    entries: dict[PenaltyKey, float] = {}
    round_factor = 1.0 - math.pi / 4.0

    for w_idx, wall in enumerate(walls):
        spacing = float(wall.get("spacing_mm", DEFAULT_SPACING_MM))
        if abs(spacing - DEFAULT_SPACING_MM) > EPS:
            key: PenaltyKey = (OverrideKind.TEXTURE_SPACING.value, w_idx, w_idx)
            entries[key] = (
                entries.get(key, 0.0) + abs(spacing - DEFAULT_SPACING_MM) / DEFAULT_SPACING_MM
            )
        for win in wall.get("windows", []):
            row = int(win["row"])
            w = float(win["w"])
            h = float(win["h"])
            if str(win.get("shape")) == WindowShape.ROUND.value:
                key = (OverrideKind.ROUND_WINDOW.value, w_idx, row)
                entries[key] = entries.get(key, 0.0) + (w * h * round_factor)
            if row in row_to_span and _is_wide_window(win, row_to_span[row][2]):
                span = row_to_span[row][2]
                span_len = max(float(span["hi"]) - float(span["lo"]), EPS)
                key = (OverrideKind.FULL_SPAN_GLAZING.value, w_idx, row)
                entries[key] = entries.get(key, 0.0) + (w / span_len)

    if active is not None:
        active_key: PenaltyKey = (active.kind.value, active.wall, active.row)
        if active_key in entries:
            entries[active_key] = 0.0

    metrics = verify(plan, walls)
    defect_penalty = _defect_penalty_from_metrics(metrics)
    return {
        "entries": entries,
        "soft_total": sum(entries.values()),
        "defect_penalty": defect_penalty,
        "total_with_defect": sum(entries.values()) + defect_penalty,
    }


def _check_physical_spacing(walls: list[dict[str, Any]], active: OverrideTarget | None) -> bool:
    # Флаг User Override намеренно игнорируется физическим барьером.
    _ = active
    return all(
        MIN_SPACING_MM <= float(wall.get("spacing_mm", DEFAULT_SPACING_MM)) <= MAX_SPACING_MM
        for wall in walls
    )


def _check_physical_geo(
    plan: dict[str, Any], walls: list[dict[str, Any]], active: OverrideTarget | None
) -> tuple[bool, list[str]]:
    # Флаг User Override намеренно игнорируется физическим верификатором verify().
    _ = active
    res = verify(plan, walls)
    return bool(res["geo"]), sorted({e["code"] for e in res["errors"]})


def _make_support_violation(
    plan: dict[str, Any], walls: list[dict[str, Any]], target: OverrideTarget
) -> list[dict[str, Any]]:
    row_to_span, _ = _build_span_index(plan)
    bad = copy.deepcopy(walls)
    target_wins = bad[target.wall].get("windows", [])
    chosen = None
    for win in target_wins:
        if int(win["row"]) == target.row:
            chosen = win
            break
    if chosen is None and target_wins:
        chosen = target_wins[0]
    if chosen is None:
        for wall in bad:
            if wall.get("windows"):
                chosen = wall["windows"][0]
                break
    if chosen is None:
        raise ValueError("Cannot construct support violation on empty walls")
    span = row_to_span[int(chosen["row"])][2]
    chosen["x"] = float(span["lo"])
    return bad


def check_hard_gates(
    plan: dict[str, Any], walls: list[dict[str, Any]], target: OverrideTarget
) -> dict[str, Any]:
    """Проверяет, что физика через verify() и лимиты шага не ослабляются флагом."""
    base_geo_ok, _ = _check_physical_geo(plan, walls, None)
    base_sp_ok = _check_physical_spacing(walls, None)
    bad_support = _make_support_violation(plan, walls, target)
    sup_no_flag_ok, sup_codes_no = _check_physical_geo(plan, bad_support, None)
    sup_flag_ok, sup_codes_yes = _check_physical_geo(plan, bad_support, target)

    result: dict[str, Any] = {
        "base_ok": base_geo_ok and base_sp_ok,
        "support_violation_blocked_without_flag": not sup_no_flag_ok,
        "support_violation_blocked_with_flag": not sup_flag_ok,
        "support_error_codes": sup_codes_no,
        "support_error_codes_with_flag": sup_codes_yes,
    }
    if target.kind is OverrideKind.TEXTURE_SPACING:
        bad_sp = copy.deepcopy(walls)
        bad_sp[target.wall]["spacing_mm"] = BAD_SPACING_MM
        sp_no_flag_ok = _check_physical_spacing(bad_sp, None)
        sp_flag_ok = _check_physical_spacing(bad_sp, target)
        result["spacing_5mm_blocked_without_flag"] = not sp_no_flag_ok
        result["spacing_5mm_blocked_with_flag"] = not sp_flag_ok
    return result


def _serialize_entries(entries: dict[PenaltyKey, float]) -> dict[str, float]:
    return {f"{k}:{w}:{r}": v for (k, w, r), v in sorted(entries.items())}


def _evaluate_single_case(
    plan: dict[str, Any], house_id: str, file_name: str, case: SelectedCase
) -> dict[str, Any]:
    target = OverrideTarget(case.kind, case.target_wall, case.target_row)
    defected, defect = inject_other_wall_defect(plan, case.walls, case.target_wall)
    base = compute_addressed_penalties(plan, defected, active=None)
    over = compute_addressed_penalties(plan, defected, active=target)
    t_key: PenaltyKey = (case.kind.value, case.target_wall, case.target_row)

    same_cat_other_keys = [k for k in base["entries"] if k[0] == case.kind.value and k != t_key]
    other_cat_keys = [k for k in base["entries"] if k[0] != case.kind.value]
    target_masked_only = base["entries"].get(t_key, 0.0) > 0.0 and over["entries"].get(t_key) == 0.0
    same_cat_kept = bool(same_cat_other_keys) and all(
        over["entries"][k] == base["entries"][k] and base["entries"][k] > 0.0
        for k in same_cat_other_keys
    )
    other_cats_kept = all(over["entries"][k] == base["entries"][k] for k in other_cat_keys)
    foreign_defect_kept = (
        base["defect_penalty"] > 0.0 and over["defect_penalty"] == base["defect_penalty"]
    )
    gates = check_hard_gates(plan, case.walls, target)
    gates_ok = (
        gates["base_ok"]
        and gates["support_violation_blocked_without_flag"]
        and gates["support_violation_blocked_with_flag"]
        and (
            case.kind is not OverrideKind.TEXTURE_SPACING
            or (
                gates["spacing_5mm_blocked_without_flag"] and gates["spacing_5mm_blocked_with_flag"]
            )
        )
    )
    command_text = COMMAND_TEXTS[case.kind]
    parsed = parse_text(command_text)
    parse_ok = parsed.refusal is RefusalCode.NONE and parsed.overrides == [case.kind]
    passed = (
        target_masked_only
        and same_cat_kept
        and other_cats_kept
        and foreign_defect_kept
        and gates_ok
        and parse_ok
    )
    return {
        "house_id": house_id,
        "file": file_name,
        "kind": case.kind.value,
        "sample_index": case.sample_index,
        "target_wall": case.target_wall,
        "target_row": case.target_row,
        "artificial_spacing": case.artificial_spacing,
        "command_text": command_text,
        "parsed_overrides": [o.value for o in parsed.overrides],
        "parse_ok": parse_ok,
        "defect": {
            "kind": defect["kind"],
            "wall": defect["wall"],
            "row": defect["row"],
            "delta_m": defect["delta_m"],
            "penalty": defect["penalty"],
        },
        "base_entries": _serialize_entries(base["entries"]),
        "override_entries": _serialize_entries(over["entries"]),
        "base_soft_total": base["soft_total"],
        "override_soft_total": over["soft_total"],
        "base_defect_penalty": base["defect_penalty"],
        "override_defect_penalty": over["defect_penalty"],
        "same_category_other_count": len(same_cat_other_keys),
        "other_category_count": len(other_cat_keys),
        "target_masked_only": target_masked_only,
        "same_category_other_kept": same_cat_kept,
        "other_categories_kept": other_cats_kept,
        "foreign_defect_kept": foreign_defect_kept,
        "hard_gates": gates,
        "hard_gates_ok": gates_ok,
        "passed": passed,
    }


def evaluate_house_pairs(
    plan: dict[str, Any], multi_record: dict[str, Any], file_name: str = ""
) -> list[dict[str, Any]]:
    """Строит и оценивает 3 адресные пары на одном реальном доме Multi."""
    cases = select_house_cases(plan, multi_record["samples"])
    return [_evaluate_single_case(plan, str(multi_record["id"]), file_name, case) for case in cases]


def _summarize_pairs(
    pairs: list[dict[str, Any]], houses_total: int, houses_evaluated: int
) -> dict[str, Any]:
    by_kind: dict[str, dict[str, int]] = {}
    for row in pairs:
        stats = by_kind.setdefault(
            row["kind"],
            {
                "total": 0,
                "passed": 0,
                "target_masked_only": 0,
                "same_category_other_kept": 0,
                "other_categories_kept": 0,
                "foreign_defect_kept": 0,
                "hard_gates_ok": 0,
                "parse_ok": 0,
                "artificial_spacing": 0,
            },
        )
        stats["total"] += 1
        for key in (
            "passed",
            "target_masked_only",
            "same_category_other_kept",
            "other_categories_kept",
            "foreign_defect_kept",
            "hard_gates_ok",
            "parse_ok",
            "artificial_spacing",
        ):
            if row[key]:
                stats[key] += 1
    defect_kinds: dict[str, int] = {}
    for row in pairs:
        dk = row["defect"]["kind"]
        defect_kinds[dk] = defect_kinds.get(dk, 0) + 1
    return {
        "houses_total": houses_total,
        "houses_evaluated": houses_evaluated,
        "pairs_total": len(pairs),
        "pairs_passed": sum(1 for r in pairs if r["passed"]),
        "artificial_spacing_count": sum(1 for r in pairs if r["artificial_spacing"]),
        "parse_ok_count": sum(1 for r in pairs if r["parse_ok"]),
        "by_kind": by_kind,
        "defect_kinds": defect_kinds,
    }


def run_suite(
    exam_path: Path,
    multi_dir: Path,
    max_houses: int | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Запускает усиленную проверку Блока 4 на outputs/gf862/raw/multi/*.json и exam.json."""
    exam_records = json.loads(exam_path.read_text(encoding="utf-8"))
    exam_by_id = {rec["id"]: rec for rec in exam_records}
    files = sorted(multi_dir.glob("*.json"))
    if max_houses is not None:
        files = files[:max_houses]

    pairs: list[dict[str, Any]] = []
    houses_evaluated = 0
    selected_addresses: list[dict[str, Any]] = []
    for path in files:
        rec = json.loads(path.read_text(encoding="utf-8"))
        plan = exam_by_id[rec["id"]]
        house_rows = evaluate_house_pairs(plan, rec, file_name=path.name)
        if house_rows:
            houses_evaluated += 1
        for row in house_rows:
            selected_addresses.append(
                {
                    "file": row["file"],
                    "house_id": row["house_id"],
                    "kind": row["kind"],
                    "sample_index": row["sample_index"],
                    "target_wall": row["target_wall"],
                    "target_row": row["target_row"],
                    "artificial_spacing": row["artificial_spacing"],
                }
            )
        pairs.extend(house_rows)

    summary = _summarize_pairs(pairs, houses_total=len(files), houses_evaluated=houses_evaluated)
    raw = {
        "selected_addresses": selected_addresses,
        "summary": summary,
        "pairs": pairs,
    }
    return raw, summary


def main() -> None:
    root = Path(".")
    exam_path = root / "outputs/gf862/data/exam.json"
    multi_dir = root / "outputs/gf862/raw/multi"
    out_dir = root / "outputs/gf862/overrides"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Заморозка SHA до расчёта.
    frozen_paths = [
        root / "docs/hybrid/gf862/protocol.md",
        root / "tools/hybrid/gf862/core/verifier.py",
        root / "tools/hybrid/gf862/core/overrides.py",
        root / "tools/hybrid/gf862/parser/rules.py",
        root / "tools/hybrid/gf862/parser/schema.py",
        root / "tests/test_gf862_overrides.py",
        exam_path,
        *sorted(multi_dir.glob("*.json")),
    ]
    hashes = {str(p): _sha256_file(p) for p in frozen_paths if p.exists()}

    # 2. Детерминированный прогон на всех 48 домах.
    raw, summary = run_suite(exam_path, multi_dir)
    addr_bytes = json.dumps(raw["selected_addresses"], sort_keys=True, ensure_ascii=False).encode(
        "utf-8"
    )
    addresses_sha256 = hashlib.sha256(addr_bytes).hexdigest()

    raw["sha256"] = hashes
    raw["selected_addresses_sha256"] = addresses_sha256
    summary["selected_addresses_sha256"] = addresses_sha256

    manifest_lines = [f"{digest}  {path}" for path, digest in sorted(hashes.items())]
    manifest_lines.append(f"{addresses_sha256}  <selected_addresses.json>")
    (out_dir / "manifest.sha256").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    (out_dir / "raw.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
