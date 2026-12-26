"""Детерминированный верификатор генерации Блоков 2/3/6 (gf#862)."""

import math
from enum import StrEnum
from itertools import combinations
from typing import Any

EPS = 1e-7
FLOOR_HEIGHT_M = 3.0
GRID_STEP_M = 0.05
GRID_TOL_M = 1e-6
EDGE_MARGIN_M = 0.15
PIER_MIN_M = 0.20
HEAD_SPREAD_MAX_M = 0.10
CORNER_BELT_MAX_M = 0.10
AXIS_ALIGN_MAX_M = 0.15
AXIS_COMPAT_GAP_M = 0.1500001
MAX_WINDOWS_PER_ROW = 2
CATALOG_MAX_SIZES = 3
WIDE_MIN_WIDTH_M = 2.4
OCCUPIED_MIN_AREA_M2 = 0.8
LIGHT_SPAN_MIN_W_M = 0.9
UNLABELLED_MIN_LIT_WALLS = 2
UNLABELLED_MIN_GLAZING_RATIO = 0.05
DIFF_ADDR_THRESHOLD_M = 0.30
DIFF_WIDTH_JUMP_M = 1.0
DIFF_MIN_ADDRESSES = 2


class WindowShape(StrEnum):
    """Поддерживаемые формы окон верификатора."""

    RECT = "rect"
    ROUND = "round"
    ARCH = "arch"
    SLOPE = "slope"


SHAPE_AREA_FACTOR: dict[WindowShape, float] = {
    WindowShape.RECT: 1.0,
    WindowShape.ROUND: math.pi / 4.0,
    WindowShape.ARCH: 0.9,
    WindowShape.SLOPE: 0.8,
}

OCCUPIED_USES = frozenset({"living", "kitchen", "bedroom"})


class ErrorCode(StrEnum):
    """Коды нарушений детерминированного верификатора."""

    EMPTY = "empty"
    WALL_COUNT = "wall_count"
    WALL_LENGTH = "wall_length"
    BAD_ROW = "bad_row"
    BAD_SHAPE = "bad_shape"
    BAD_FLOOR = "bad_floor"
    BAD_SIZE = "bad_size"
    WALL_BOUNDS = "wall_bounds"
    EDGE_MARGIN = "edge_margin"
    FLOOR_BOUNDS = "floor_bounds"
    SPAN_BOUNDS = "span_bounds"
    DOOR_OVERLAP = "door_overlap"
    ROW_COUNT = "row_count"
    OVERLAP = "overlap"
    PIER = "pier"
    HEAD_SPREAD = "head_spread"
    CORNER_BELT = "corner_belt"
    AXIS_ALIGN = "axis_align"
    ROOM_LIGHT = "room_light"
    LIT_WALLS = "lit_walls"
    GLAZING_RATIO = "glazing_ratio"


GEO_CODES = frozenset(
    {
        ErrorCode.EMPTY,
        ErrorCode.WALL_COUNT,
        ErrorCode.WALL_LENGTH,
        ErrorCode.BAD_ROW,
        ErrorCode.BAD_SHAPE,
        ErrorCode.BAD_FLOOR,
        ErrorCode.BAD_SIZE,
        ErrorCode.WALL_BOUNDS,
        ErrorCode.EDGE_MARGIN,
        ErrorCode.FLOOR_BOUNDS,
        ErrorCode.SPAN_BOUNDS,
        ErrorCode.DOOR_OVERLAP,
        ErrorCode.ROW_COUNT,
        ErrorCode.OVERLAP,
        ErrorCode.PIER,
    }
)
STRUCTURE_CODES = frozenset(
    {
        ErrorCode.HEAD_SPREAD,
        ErrorCode.CORNER_BELT,
        ErrorCode.AXIS_ALIGN,
    }
)
BRIEF_CODES = frozenset(
    {
        ErrorCode.ROOM_LIGHT,
        ErrorCode.LIT_WALLS,
        ErrorCode.GLAZING_RATIO,
    }
)


def _add_error(errors: list[dict[str, Any]], code: ErrorCode, rows: list[int]) -> None:
    clean_rows = sorted({int(r) for r in rows})
    if not clean_rows:
        clean_rows = [0]
    errors.append({"code": code.value, "rows": clean_rows})


def _build_span_index(plan: dict[str, Any]) -> tuple[dict[int, tuple[int, int, dict]], list[int]]:
    walls = plan["walls"]
    header_rows = list(range(len(walls)))
    row_to_span: dict[int, tuple[int, int, dict]] = {}
    cur = len(walls)
    for w_idx, p_wall in enumerate(walls):
        for s_idx, span in enumerate(p_wall.get("spans", [])):
            row_to_span[cur] = (w_idx, s_idx, span)
            cur += 1
    return row_to_span, header_rows


def _window_area(win: dict[str, Any]) -> float:
    try:
        shape = WindowShape(str(win["shape"]))
    except ValueError:
        return 0.0
    w = float(win["w"])
    h = float(win["h"])
    if not (math.isfinite(w) and math.isfinite(h) and w > 0.0 and h > 0.0):
        return 0.0
    return SHAPE_AREA_FACTOR[shape] * w * h


def _on_5cm_grid(val: float) -> bool:
    return abs(val / GRID_STEP_M - round(val / GRID_STEP_M)) <= GRID_TOL_M


def _check_window_bounds(
    geom: tuple[float, float, float, float, int],
    row: int,
    p_wall: dict[str, Any],
    span: dict[str, Any],
    errors: list[dict[str, Any]],
) -> bool:
    x, y, w, h, floor = geom
    ok = True
    wall_len = float(p_wall["length"])
    if x < -EPS or x + w > wall_len + EPS:
        _add_error(errors, ErrorCode.WALL_BOUNDS, [row])
        ok = False
    elif x < EDGE_MARGIN_M - EPS or x + w > wall_len - EDGE_MARGIN_M + EPS:
        _add_error(errors, ErrorCode.EDGE_MARGIN, [row])
        ok = False
    if y < floor * FLOOR_HEIGHT_M - EPS or y + h > (floor + 1) * FLOOR_HEIGHT_M + EPS:
        _add_error(errors, ErrorCode.FLOOR_BOUNDS, [row])
        ok = False
    if (
        x < float(span["lo"]) + EDGE_MARGIN_M - EPS
        or x + w > float(span["hi"]) - EDGE_MARGIN_M + EPS
    ):
        _add_error(errors, ErrorCode.SPAN_BOUNDS, [row])
        ok = False
    return ok


def _check_door_overlap(
    x: float,
    w: float,
    row: int,
    doors: list[Any],
    errors: list[dict[str, Any]],
) -> bool:
    ok = True
    for door in doors:
        d_x, d_w = float(door[0]), float(door[1])
        if x < d_x + d_w - EPS and x + w > d_x + EPS:
            _add_error(errors, ErrorCode.DOOR_OVERLAP, [row])
            ok = False
    return ok


def _check_single_window(
    win: dict[str, Any],
    w_idx: int,
    p_wall: dict[str, Any],
    row_to_span: dict[int, tuple[int, int, dict]],
    errors: list[dict[str, Any]],
) -> bool:
    raw_row = win.get("row", w_idx)
    row = int(raw_row) if isinstance(raw_row, int) and raw_row >= 0 else w_idx
    if row not in row_to_span or row_to_span[row][0] != w_idx:
        _add_error(errors, ErrorCode.BAD_ROW, [row if row >= 0 else w_idx])
        return False
    _, _, span = row_to_span[row]
    try:
        WindowShape(str(win["shape"]))
    except ValueError:
        _add_error(errors, ErrorCode.BAD_SHAPE, [row])
        return False
    x, y, w, h = float(win["x"]), float(win["y"]), float(win["w"]), float(win["h"])
    floor = win.get("floor")
    if not all(math.isfinite(v) for v in (x, y, w, h)) or w <= 0.0 or h <= 0.0:
        _add_error(errors, ErrorCode.BAD_SIZE, [row])
        return False
    if not isinstance(floor, int) or floor != int(span["f"]):
        _add_error(errors, ErrorCode.BAD_FLOOR, [row])
        return False
    ok = _check_window_bounds((x, y, w, h, floor), row, p_wall, span, errors)
    if floor == 0:
        ok = _check_door_overlap(x, w, row, p_wall.get("doors", []), errors) and ok
    return ok


def _check_wall_pairs_and_rows(
    walls: list[dict[str, Any]],
    errors: list[dict[str, Any]],
) -> None:
    by_row: dict[int, int] = {}
    for w_idx, wall in enumerate(walls):
        by_floor: dict[int, list[dict[str, Any]]] = {}
        for win in wall.get("windows", []):
            row = int(win.get("row", w_idx))
            by_row[row] = by_row.get(row, 0) + 1
            if isinstance(win.get("floor"), int):
                by_floor.setdefault(win["floor"], []).append(win)
        for wins in by_floor.values():
            ordered = sorted(wins, key=lambda o: float(o["x"]))
            for left, right in zip(ordered, ordered[1:], strict=False):
                gap = float(right["x"]) - (float(left["x"]) + float(left["w"]))
                rows = [int(left.get("row", w_idx)), int(right.get("row", w_idx))]
                if gap < -EPS:
                    _add_error(errors, ErrorCode.OVERLAP, rows)
                elif gap < PIER_MIN_M - EPS:
                    _add_error(errors, ErrorCode.PIER, rows)
    for row, count in by_row.items():
        if count > MAX_WINDOWS_PER_ROW:
            _add_error(errors, ErrorCode.ROW_COUNT, [row])


def _check_head_spread(walls: list[dict[str, Any]], errors: list[dict[str, Any]]) -> float:
    head_max = 0.0
    for w_idx, wall in enumerate(walls):
        by_floor: dict[int, list[dict[str, Any]]] = {}
        for win in wall.get("windows", []):
            if isinstance(win.get("floor"), int):
                by_floor.setdefault(win["floor"], []).append(win)
        for wins in by_floor.values():
            if len(wins) < 2:
                continue
            heads = [float(o["y"]) + float(o["h"]) for o in wins]
            spread = max(heads) - min(heads)
            head_max = max(head_max, spread)
            if spread > HEAD_SPREAD_MAX_M + EPS:
                _add_error(errors, ErrorCode.HEAD_SPREAD, [int(o.get("row", w_idx)) for o in wins])
    return head_max


def _check_corner_belt(walls: list[dict[str, Any]], errors: list[dict[str, Any]]) -> float:
    n_walls = len(walls)
    if n_walls < 2:
        return 0.0
    corner_max = 0.0
    for i in range(n_walls):
        j = (i + 1) % n_walls
        diff = abs(float(walls[i]["belt"]) - float(walls[j]["belt"]))
        corner_max = max(corner_max, diff)
        if diff > CORNER_BELT_MAX_M + EPS:
            _add_error(errors, ErrorCode.CORNER_BELT, [i, j])
    return corner_max


def _span_pair_error(
    lower_wins: list[dict[str, Any]],
    upper_wins: list[dict[str, Any]],
) -> float | None:
    if not lower_wins or len(lower_wins) != len(upper_wins):
        return None
    l_sorted = sorted(lower_wins, key=lambda o: float(o["x"]) + float(o["w"]) / 2.0)
    u_sorted = sorted(upper_wins, key=lambda o: float(o["x"]) + float(o["w"]) / 2.0)
    return max(
        abs((float(a["x"]) + float(a["w"]) / 2.0) - (float(b["x"]) + float(b["w"]) / 2.0))
        for a, b in zip(l_sorted, u_sorted, strict=True)
    )


def _check_axis_alignment(
    walls: list[dict[str, Any]],
    row_to_span: dict[int, tuple[int, int, dict]],
    errors: list[dict[str, Any]],
) -> tuple[float, int]:
    wins_by_row: dict[int, list[dict[str, Any]]] = {}
    for w_idx, wall in enumerate(walls):
        for win in wall.get("windows", []):
            wins_by_row.setdefault(int(win.get("row", w_idx)), []).append(win)
    spans_by_wall: dict[int, list[tuple[int, dict]]] = {}
    for row_idx, (w_idx, _, span) in row_to_span.items():
        spans_by_wall.setdefault(w_idx, []).append((row_idx, span))
    axis_max = 0.0
    axis_pairs = 0
    for w_spans in spans_by_wall.values():
        lower = [(r, s) for r, s in w_spans if int(s["f"]) == 0]
        upper = [(r, s) for r, s in w_spans if int(s["f"]) == 1]
        for r0, s0 in lower:
            for r1, s1 in upper:
                same_lo = abs(float(s0["lo"]) - float(s1["lo"])) <= EPS
                same_hi = abs(float(s0["hi"]) - float(s1["hi"])) <= EPS
                if not (same_lo and same_hi):
                    continue
                pair_err = _span_pair_error(wins_by_row.get(r0, []), wins_by_row.get(r1, []))
                if pair_err is None:
                    continue
                axis_pairs += 1
                axis_max = max(axis_max, pair_err)
                if pair_err > AXIS_ALIGN_MAX_M + EPS:
                    _add_error(errors, ErrorCode.AXIS_ALIGN, [r0, r1])
    return axis_max, axis_pairs


def _check_structure(
    walls: list[dict[str, Any]],
    row_to_span: dict[int, tuple[int, int, dict]],
    errors: list[dict[str, Any]],
) -> tuple[float, float, float, int]:
    head_max = _check_head_spread(walls, errors)
    corner_max = _check_corner_belt(walls, errors)
    axis_max, axis_pairs = _check_axis_alignment(walls, row_to_span, errors)
    return head_max, corner_max, axis_max, axis_pairs


def _sum_room_glazing(
    walls: list[dict[str, Any]],
    row_to_span: dict[int, tuple[int, int, dict]],
) -> tuple[dict[str, float], float, int]:
    room_area: dict[str, float] = {}
    total_area = 0.0
    lit_walls = 0
    for wall in walls:
        w_list = wall.get("windows", [])
        if w_list:
            lit_walls += 1
        for win in w_list:
            area = _window_area(win)
            total_area += area
            row_idx = int(win.get("row", -1))
            if row_idx in row_to_span:
                span = row_to_span[row_idx][2]
                if str(span.get("use", "")) in OCCUPIED_USES:
                    room_id = str(span["room"])
                    room_area[room_id] = room_area.get(room_id, 0.0) + area
    return room_area, total_area, lit_walls


def _check_brief(
    walls: list[dict[str, Any]],
    row_to_span: dict[int, tuple[int, int, dict]],
    header_rows: list[int],
    errors: list[dict[str, Any]],
) -> None:
    room_rows: dict[str, list[tuple[int, float]]] = {}
    for row_idx, (_, _, span) in row_to_span.items():
        if str(span.get("use", "")) in OCCUPIED_USES:
            span_w = float(span["hi"]) - float(span["lo"])
            room_rows.setdefault(str(span["room"]), []).append((row_idx, span_w))
    room_area, total_area, lit_walls = _sum_room_glazing(walls, row_to_span)
    if room_rows:
        for room_id, entries in sorted(room_rows.items()):
            if room_area.get(room_id, 0.0) >= OCCUPIED_MIN_AREA_M2 - EPS:
                continue
            wide_rows = [r for r, sw in entries if sw >= LIGHT_SPAN_MIN_W_M - EPS]
            target_rows = wide_rows if wide_rows else [r for r, _ in entries]
            _add_error(errors, ErrorCode.ROOM_LIGHT, target_rows)
        return
    if lit_walls < UNLABELLED_MIN_LIT_WALLS:
        _add_error(errors, ErrorCode.LIT_WALLS, header_rows)
    total_wall_area = sum(float(w["length"]) * int(w["floors"]) * FLOOR_HEIGHT_M for w in walls)
    ratio = total_area / total_wall_area if total_wall_area > 0.0 else 0.0
    if ratio < UNLABELLED_MIN_GLAZING_RATIO - EPS:
        _add_error(errors, ErrorCode.GLAZING_RATIO, header_rows)


def _catalog_flags(
    walls: list[dict[str, Any]],
    row_to_span: dict[int, tuple[int, int, dict]],
) -> tuple[bool, bool, bool, bool, bool]:
    sizes: set[tuple[int, int]] = set()
    shaped = False
    wide = False
    off_grid = False
    incompatible = False

    for wall in walls:
        wins = wall.get("windows", [])
        for win in wins:
            x, y, w, h = float(win["x"]), float(win["y"]), float(win["w"]), float(win["h"])
            if str(win["shape"]) != WindowShape.RECT.value:
                shaped = True
            if not all(_on_5cm_grid(v) for v in (x, w, y, y + h)):
                off_grid = True
            sizes.add((round(w * 20.0), round(h * 20.0)))
            row_idx = int(win.get("row", -1))
            if row_idx in row_to_span:
                span = row_to_span[row_idx][2]
                lo = float(span["lo"]) + EDGE_MARGIN_M
                hi = float(span["hi"]) - EDGE_MARGIN_M
                if w >= WIDE_MIN_WIDTH_M - EPS and abs(x - lo) <= EPS and abs((x + w) - hi) <= EPS:
                    wide = True
        ordered = sorted(wins, key=lambda o: float(o["x"]) + float(o["w"]) / 2.0)
        for a, b in zip(ordered, ordered[1:], strict=False):
            ca = float(a["x"]) + float(a["w"]) / 2.0
            cb = float(b["x"]) + float(b["w"]) / 2.0
            gap = cb - ca
            if gap <= AXIS_COMPAT_GAP_M and (gap > EPS or abs(float(b["w"]) - float(a["w"])) > EPS):
                incompatible = True

    more3 = len(sizes) > CATALOG_MAX_SIZES
    return wide, more3, shaped, off_grid, incompatible


def verify(plan: dict[str, Any], walls: list[dict[str, Any]]) -> dict[str, Any]:
    """Детерминированная проверка геометрии, структуры, брифа и флагов каталога."""
    errors: list[dict[str, Any]] = []
    row_to_span, header_rows = _build_span_index(plan)
    if len(walls) != len(plan["walls"]):
        _add_error(errors, ErrorCode.WALL_COUNT, header_rows)
        return {
            "geo": False,
            "structure": False,
            "valid": False,
            "brief": False,
            "full": False,
            "head": 0.0,
            "axis": 0.0,
            "corner": 0.0,
            "axisPairs": 0,
            "beyond": False,
            "wide": False,
            "more3": False,
            "shaped": False,
            "offGrid": False,
            "incompatible": False,
            "errors": errors,
        }

    total_windows = 0
    for w_idx, (p_wall, wall) in enumerate(zip(plan["walls"], walls, strict=True)):
        if abs(float(wall["length"]) - float(p_wall["length"])) > EPS:
            _add_error(errors, ErrorCode.WALL_LENGTH, [w_idx])
        for win in wall.get("windows", []):
            total_windows += 1
            _check_single_window(win, w_idx, p_wall, row_to_span, errors)

    if total_windows == 0:
        _add_error(errors, ErrorCode.EMPTY, header_rows)
    _check_wall_pairs_and_rows(walls, errors)
    head_max, corner_max, axis_max, axis_pairs = _check_structure(walls, row_to_span, errors)
    _check_brief(walls, row_to_span, header_rows, errors)
    wide, more3, shaped, off_grid, incompatible = _catalog_flags(walls, row_to_span)

    error_codes = {e["code"] for e in errors}
    geo = not any(c.value in error_codes for c in GEO_CODES)
    structure = not any(c.value in error_codes for c in STRUCTURE_CODES)
    valid = geo and structure
    brief = not any(c.value in error_codes for c in BRIEF_CODES)
    full = valid and brief
    return {
        "geo": geo,
        "structure": structure,
        "valid": valid,
        "brief": brief,
        "full": full,
        "head": head_max,
        "axis": axis_max,
        "corner": corner_max,
        "axisPairs": axis_pairs,
        "beyond": more3 or shaped or incompatible,
        "wide": wide,
        "more3": more3,
        "shaped": shaped,
        "offGrid": off_grid,
        "incompatible": incompatible,
        "errors": errors,
    }


def _windows_by_address(walls: list[dict[str, Any]]) -> dict[tuple[int, int], list[dict[str, Any]]]:
    groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for w_idx, wall in enumerate(walls):
        for win in wall.get("windows", []):
            key = (w_idx, int(win["floor"]))
            groups.setdefault(key, []).append(win)
    for wins in groups.values():
        wins.sort(
            key=lambda o: (
                float(o["x"]) + float(o["w"]) / 2.0,
                float(o["w"]),
                float(o["y"]),
                float(o["h"]),
                str(o["shape"]),
            )
        )
    return groups


def different(walls1: list[dict[str, Any]], walls2: list[dict[str, Any]]) -> bool:
    """Попарное архитектурное различие по protocol.md §2."""
    g1 = _windows_by_address(walls1)
    g2 = _windows_by_address(walls2)
    changed_addresses = 0
    for key in set(g1.keys()) | set(g2.keys()):
        a = g1.get(key, [])
        b = g2.get(key, [])
        if len(a) != len(b):
            return True
        addr_changed = False
        for wa, wb in zip(a, b, strict=True):
            dw = abs(float(wa["w"]) - float(wb["w"]))
            if dw >= DIFF_WIDTH_JUMP_M - EPS:
                return True
            ca = float(wa["x"]) + float(wa["w"]) / 2.0
            cb = float(wb["x"]) + float(wb["w"]) / 2.0
            if (
                str(wa["shape"]) != str(wb["shape"])
                or abs(ca - cb) >= DIFF_ADDR_THRESHOLD_M - EPS
                or dw >= DIFF_ADDR_THRESHOLD_M - EPS
            ):
                addr_changed = True
        if addr_changed:
            changed_addresses += 1
    return changed_addresses >= DIFF_MIN_ADDRESSES


def portfolio(samples: list[dict[str, Any]]) -> list[int]:
    """Индексы первой по порядку тройки/пары/одиночки попарно различных full-кандидатов."""
    full_ids = [idx for idx, s in enumerate(samples) if bool(s.get("metrics", {}).get("full"))]
    if not full_ids:
        return []
    for i, j, k in combinations(full_ids, 3):
        wi, wj, wk = samples[i]["walls"], samples[j]["walls"], samples[k]["walls"]
        if different(wi, wj) and different(wi, wk) and different(wj, wk):
            return [i, j, k]
    for i, j in combinations(full_ids, 2):
        if different(samples[i]["walls"], samples[j]["walls"]):
            return [i, j]
    return [full_ids[0]]
