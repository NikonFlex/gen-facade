"""Типизированный 14-канальный вектор контрпримера из повреждённой геометрии (gf#863 Блок 4)."""

import statistics
from typing import Any

from tools.hybrid.gf862.core import drawing, verifier
from tools.hybrid.gf862.core.verifier import (
    EDGE_MARGIN_M,
    FLOOR_HEIGHT_M,
    OCCUPIED_MIN_AREA_M2,
    OCCUPIED_USES,
    PIER_MIN_M,
    UNLABELLED_MIN_GLAZING_RATIO,
    UNLABELLED_MIN_LIT_WALLS,
    ErrorCode,
)

CEGAR_DIM = 14
CH_ROOM_LIGHT = 0
CH_LIT_WALLS = 1
CH_GLAZING = 2
CH_HEAD_SIGNED = 3
CH_CORNER_SIGNED = 4
CH_AXIS_SIGNED = 5
CH_PIER = 6
CH_OVERLAP = 7
CH_SPAN_LEFT = 8
CH_SPAN_RIGHT = 9
CH_DOOR_OVERLAP = 10
CH_FLOOR_SIGNED = 11
CH_EDGE_WALL = 12
CH_IN_CAUSE = 13

CEGAR_CHANNELS = (
    "room_light_deficit",
    "lit_walls_deficit",
    "glazing_ratio_deficit",
    "head_drift_signed",
    "corner_belt_signed",
    "axis_shift_signed",
    "pier_gap_deficit",
    "overlap_depth",
    "span_oob_left",
    "span_oob_right",
    "door_overlap_depth",
    "floor_oob_signed",
    "edge_or_wall_deficit",
    "in_cause",
)


def _clamp(val: float, limit: float = 4.0) -> float:
    return max(-limit, min(limit, val))


def _windows_by_row(walls: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    by_row: dict[int, list[dict[str, Any]]] = {}
    for w_idx, wall in enumerate(walls):
        for win in wall.get("windows", []):
            by_row.setdefault(int(win.get("row", w_idx)), []).append(win)
    return by_row


def _set_channel_max(vec: list[list[float]], rows: list[int], ch: int, val: float) -> None:
    for r in rows:
        if 0 <= r < len(vec):
            vec[r][ch] = max(vec[r][ch], val)


def _fill_room_light(
    errors: list[dict[str, Any]],
    row_to_span: dict[int, tuple[int, int, dict[str, Any]]],
    room_area: dict[str, float],
    vec: list[list[float]],
) -> None:
    for err in errors:
        if err["code"] != ErrorCode.ROOM_LIGHT.value:
            continue
        rooms = {
            str(row_to_span[r][2]["room"])
            for r in err["rows"]
            if r in row_to_span and str(row_to_span[r][2].get("use", "")) in OCCUPIED_USES
        }
        deficit = max(
            (max(0.0, OCCUPIED_MIN_AREA_M2 - room_area.get(rid, 0.0)) for rid in rooms),
            default=OCCUPIED_MIN_AREA_M2,
        )
        _set_channel_max(vec, err["rows"], CH_ROOM_LIGHT, _clamp(deficit / 2.0))


def _fill_brief_deficits(
    plan: dict[str, Any],
    walls: list[dict[str, Any]],
    errors: list[dict[str, Any]],
    vec: list[list[float]],
) -> None:
    row_to_span, header_rows = verifier._build_span_index(plan)
    room_area, total_area, lit_walls = verifier._sum_room_glazing(walls, row_to_span)
    error_codes = {e["code"] for e in errors}
    if ErrorCode.ROOM_LIGHT.value in error_codes:
        _fill_room_light(errors, row_to_span, room_area, vec)
    if ErrorCode.LIT_WALLS.value in error_codes:
        lit_def = _clamp(max(0.0, float(UNLABELLED_MIN_LIT_WALLS - lit_walls)) / 2.0)
        _set_channel_max(vec, header_rows, CH_LIT_WALLS, lit_def)
    if ErrorCode.GLAZING_RATIO.value in error_codes:
        wall_area = sum(float(w["length"]) * int(w["floors"]) * FLOOR_HEIGHT_M for w in walls)
        ratio = total_area / wall_area if wall_area > 0.0 else 0.0
        glaz_def = _clamp(
            max(0.0, UNLABELLED_MIN_GLAZING_RATIO - ratio) / UNLABELLED_MIN_GLAZING_RATIO
        )
        _set_channel_max(vec, header_rows, CH_GLAZING, glaz_def)


def _record_wall_head_drift(
    w_idx: int,
    wins: list[dict[str, Any]],
    vec: list[list[float]],
) -> None:
    if len(wins) < 2:
        return
    heads = [float(o["y"]) + float(o["h"]) for o in wins]
    if max(heads) - min(heads) <= verifier.HEAD_SPREAD_MAX_M + verifier.EPS:
        return
    ref = float(statistics.median(heads))
    for o in wins:
        r = int(o.get("row", w_idx))
        if 0 <= r < len(vec):
            delta = (ref - (float(o["y"]) + float(o["h"]))) / 0.5
            if abs(delta) > abs(vec[r][CH_HEAD_SIGNED]):
                vec[r][CH_HEAD_SIGNED] = _clamp(delta)


def _fill_head_drift(walls: list[dict[str, Any]], vec: list[list[float]]) -> None:
    for w_idx, wall in enumerate(walls):
        by_floor: dict[int, list[dict[str, Any]]] = {}
        for win in wall.get("windows", []):
            if isinstance(win.get("floor"), int):
                by_floor.setdefault(win["floor"], []).append(win)
        for wins in by_floor.values():
            _record_wall_head_drift(w_idx, wins, vec)


def _fill_corner_belt(walls: list[dict[str, Any]], vec: list[list[float]]) -> None:
    n_walls = len(walls)
    if n_walls < 2:
        return
    for i in range(n_walls):
        adj_mean = 0.5 * (
            float(walls[(i - 1) % n_walls]["belt"]) + float(walls[(i + 1) % n_walls]["belt"])
        )
        diff = adj_mean - float(walls[i]["belt"])
        if abs(diff) > verifier.CORNER_BELT_MAX_M / 2.0 and i < len(vec):
            vec[i][CH_CORNER_SIGNED] = _clamp(diff / 0.5)


def _pair_axis_diff(
    w0: list[dict[str, Any]],
    w1: list[dict[str, Any]],
) -> float | None:
    if not w0 or len(w0) != len(w1):
        return None
    s0 = sorted(w0, key=lambda o: float(o["x"]) + float(o["w"]) / 2.0)
    s1 = sorted(w1, key=lambda o: float(o["x"]) + float(o["w"]) / 2.0)
    diffs = [
        (float(b["x"]) + float(b["w"]) / 2.0) - (float(a["x"]) + float(a["w"]) / 2.0)
        for a, b in zip(s0, s1, strict=True)
    ]
    return max(diffs, key=abs)


def _same_interval(s0: dict[str, Any], s1: dict[str, Any]) -> bool:
    return (
        abs(float(s0["lo"]) - float(s1["lo"])) <= verifier.EPS
        and abs(float(s0["hi"]) - float(s1["hi"])) <= verifier.EPS
    )


def _fill_axis_alignment(
    plan: dict[str, Any],
    walls: list[dict[str, Any]],
    vec: list[list[float]],
) -> None:
    row_to_span, _ = verifier._build_span_index(plan)
    by_row = _windows_by_row(walls)
    spans_by_wall: dict[int, list[tuple[int, dict[str, Any]]]] = {}
    for row_idx, (w_idx, _, span) in row_to_span.items():
        spans_by_wall.setdefault(w_idx, []).append((row_idx, span))
    for w_spans in spans_by_wall.values():
        lower = [(r, s) for r, s in w_spans if int(s["f"]) == 0]
        upper = [(r, s) for r, s in w_spans if int(s["f"]) == 1]
        for r0, s0 in lower:
            for r1, s1 in upper:
                if not _same_interval(s0, s1):
                    continue
                worst = _pair_axis_diff(by_row.get(r0, []), by_row.get(r1, []))
                if worst is None or abs(worst) <= verifier.AXIS_ALIGN_MAX_M + verifier.EPS:
                    continue
                if 0 <= r0 < len(vec):
                    vec[r0][CH_AXIS_SIGNED] = _clamp(worst)
                if 0 <= r1 < len(vec):
                    vec[r1][CH_AXIS_SIGNED] = _clamp(-worst)


def _fill_window_bounds(
    win: dict[str, Any],
    row: int,
    wall_len: float,
    span: dict[str, Any] | None,
    doors: list[Any],
    vec: list[list[float]],
) -> None:
    x, y, w, h = float(win["x"]), float(win["y"]), float(win["w"]), float(win["h"])
    floor = int(win.get("floor", 0))
    if span is not None:
        left_short = max(0.0, (float(span["lo"]) + EDGE_MARGIN_M) - x)
        right_short = max(0.0, (x + w) - (float(span["hi"]) - EDGE_MARGIN_M))
        vec[row][CH_SPAN_LEFT] = max(vec[row][CH_SPAN_LEFT], _clamp(left_short / 0.5))
        vec[row][CH_SPAN_RIGHT] = max(vec[row][CH_SPAN_RIGHT], _clamp(right_short / 0.5))
    edge_short = max(0.0, EDGE_MARGIN_M - x, (x + w) - (wall_len - EDGE_MARGIN_M))
    if edge_short > verifier.EPS:
        vec[row][CH_EDGE_WALL] = max(vec[row][CH_EDGE_WALL], _clamp(edge_short / 0.5))
    fl_lo, fl_hi = floor * FLOOR_HEIGHT_M, (floor + 1) * FLOOR_HEIGHT_M
    if y < fl_lo - verifier.EPS:
        vec[row][CH_FLOOR_SIGNED] = _clamp((fl_lo - y) / 0.5)
    elif y + h > fl_hi + verifier.EPS:
        vec[row][CH_FLOOR_SIGNED] = _clamp(-((y + h) - fl_hi) / 0.5)
    if floor == 0:
        for door in doors:
            d_x, d_w = float(door[0]), float(door[1])
            ov = min(x + w, d_x + d_w) - max(x, d_x)
            if ov > verifier.EPS:
                vec[row][CH_DOOR_OVERLAP] = max(vec[row][CH_DOOR_OVERLAP], _clamp(ov / 0.5))


def _fill_floor_pairs(w_idx: int, wins: list[dict[str, Any]], vec: list[list[float]]) -> None:
    ordered = sorted(wins, key=lambda o: float(o["x"]))
    for left, right in zip(ordered, ordered[1:], strict=False):
        gap = float(right["x"]) - (float(left["x"]) + float(left["w"]))
        rows = [int(left.get("row", w_idx)), int(right.get("row", w_idx))]
        if gap < -verifier.EPS:
            _set_channel_max(vec, rows, CH_OVERLAP, _clamp(abs(gap) / 0.5))
        elif gap < PIER_MIN_M - verifier.EPS:
            _set_channel_max(vec, rows, CH_PIER, _clamp((PIER_MIN_M - gap) / PIER_MIN_M))


def _fill_pair_and_bound_deficits(
    plan: dict[str, Any],
    walls: list[dict[str, Any]],
    vec: list[list[float]],
) -> None:
    row_to_span, _ = verifier._build_span_index(plan)
    for w_idx, (p_wall, wall) in enumerate(zip(plan["walls"], walls, strict=True)):
        wall_len = float(p_wall["length"])
        doors = p_wall.get("doors", [])
        by_floor: dict[int, list[dict[str, Any]]] = {}
        for win in wall.get("windows", []):
            r = int(win.get("row", w_idx))
            if not (0 <= r < len(vec)):
                continue
            by_floor.setdefault(int(win.get("floor", 0)), []).append(win)
            span = row_to_span[r][2] if r in row_to_span else None
            _fill_window_bounds(win, r, wall_len, span, doors, vec)
        for wins in by_floor.values():
            _fill_floor_pairs(w_idx, wins, vec)


def build_counterexample(
    plan: dict[str, Any],
    walls: list[dict[str, Any]],
    metrics: dict[str, Any],
    cause_rows: list[int],
) -> list[list[float]]:
    """Строит [n_rows, 14] вектор дефицитов и знаков строго из повреждённой геометрии."""
    n_rows = len(list(drawing.rows(plan)))
    vec = [[0.0] * CEGAR_DIM for _ in range(n_rows)]
    errors = list(metrics.get("errors", []))
    error_codes = {e["code"] for e in errors}
    _fill_brief_deficits(plan, walls, errors, vec)
    if ErrorCode.HEAD_SPREAD.value in error_codes:
        _fill_head_drift(walls, vec)
    if ErrorCode.CORNER_BELT.value in error_codes:
        _fill_corner_belt(walls, vec)
    _fill_axis_alignment(plan, walls, vec)
    _fill_pair_and_bound_deficits(plan, walls, vec)
    for r in cause_rows:
        if 0 <= r < n_rows:
            vec[r][CH_IN_CAUSE] = 1.0
    return vec
