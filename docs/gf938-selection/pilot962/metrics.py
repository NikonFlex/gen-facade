"""Evaluation and per-house metrics for pilot #962 using archived gf#941 criteria."""

from __future__ import annotations

from tools.gf941.contracts import (
    CIE_OUTDOOR_LUX,
    FRAME_WIDTH_M,
    GLASS_TRANSMISSION,
    LIVING_MIN_LUX,
    OTHER_MIN_LUX,
    ULX_PER_LUX,
    OpeningSpec,
    ShapeKind,
)
from tools.gf941.daylight import compute_house_daylight
from tools.gf941.panel_eval import evaluate_attempt, geometry_signature
from tools.gf941_variable.criteria import find_variable_triple

BORDERLINE_BAND_ULX = 10 * ULX_PER_LUX
FINE_STEP_M = 0.05
TIME_BUDGET_S = 0.50
DARK_PREFIX = "dark_room:"


def _room_thresholds_ulx(house: dict) -> dict[str, int]:
    return {
        str(r["id"]): (LIVING_MIN_LUX if r["use"] == "living" else OTHER_MIN_LUX) * ULX_PER_LUX
        for r in house["rooms_detail"]
    }


def _is_borderline(rooms_ulx: dict[str, int], thresholds_ulx: dict[str, int]) -> bool:
    for rid, val in rooms_ulx.items():
        thresh = thresholds_ulx.get(rid)
        if thresh is not None and abs(int(val) - int(thresh)) <= BORDERLINE_BAND_ULX:
            return True
    return False


def _deserialize_windows(raw_windows: list[dict]) -> list[OpeningSpec]:
    return [OpeningSpec(**{**w, "shape": ShapeKind(str(w["shape"]))}) for w in raw_windows]


def _refine_daylight(house: dict, wins: list[OpeningSpec], ev: dict) -> tuple[bool, dict, dict]:
    dl_fine = compute_house_daylight(
        house,
        wins,
        step_m=FINE_STEP_M,
        outdoor_lux=CIE_OUTDOOR_LUX,
        transmission=GLASS_TRANSMISSION,
        frame_width_m=FRAME_WIDTH_M,
    )
    ok = bool(ev["cov_ok"]) and all(dl_fine.room_pass.values())
    return ok, dl_fine.rooms_ulx, dl_fine.room_pass


def _replace_dark_reasons(reasons: list[str], room_pass: dict[str, bool]) -> list[str]:
    base = [r for r in reasons if not str(r).startswith(DARK_PREFIX)]
    dark = [f"{DARK_PREFIX}{rid}" for rid, passed in sorted(room_pass.items()) if not passed]
    return base + dark


def evaluate(house: dict, wins: list[OpeningSpec], belts: list[float]) -> dict:
    """Evaluate one attempt with artifact checks and 5 cm daylight refinement near thresholds."""
    ev = evaluate_attempt(house, wins, belts, verify_artifacts=True)
    fine_checked = False
    fine_rooms_ulx: dict[str, int] | None = None
    fine_room_pass: dict[str, bool] | None = None
    fine_light_ok = bool(ev["light_ok"])
    reasons = list(ev["reasons"])
    rooms_ulx = ev["rooms_ulx"]
    room_pass = ev["room_pass"]
    # Protocol #961: refine the whole house at 5 cm when cov_ok and any room is within +-10 lux.
    if ev["cov_ok"] and rooms_ulx and _is_borderline(rooms_ulx, _room_thresholds_ulx(house)):
        fine_checked = True
        fine_light_ok, fine_rooms_ulx, fine_room_pass = _refine_daylight(house, wins, ev)
        rooms_ulx = fine_rooms_ulx
        room_pass = fine_room_pass
        reasons = _replace_dark_reasons(reasons, fine_room_pass)
    return {
        "ok": fine_light_ok,
        "geom_ok": bool(ev["geom_ok"]),
        "artifact_ok": bool(ev["artifact_ok"]),
        "align_ok": bool(ev["align_ok"]),
        "cov_ok": bool(ev["cov_ok"]),
        "light_ok": fine_light_ok,
        "reasons": reasons,
        "rooms_ulx": rooms_ulx,
        "room_pass": room_pass,
        "coarse_light_ok": bool(ev["light_ok"]),
        "coarse_rooms_ulx": ev["rooms_ulx"],
        "coarse_room_pass": ev["room_pass"],
        "fine_checked": fine_checked,
        "fine_rooms_ulx": fine_rooms_ulx,
        "fine_light_ok": fine_light_ok,
    }


def _completed_prefix(ordered: list[dict]) -> int:
    elapsed = 0.0
    completed = 0
    for row in ordered:
        elapsed += float(row["gen_s"]) + float(row["check_s"])
        if elapsed > TIME_BUDGET_S:
            break
        completed += 1
    return completed


def stats(rows: list[dict]) -> dict:
    """Compute per-house, per-method summary metrics preserving attempt-order indices."""
    ordered = sorted(rows, key=lambda r: int(r["attempt"]))
    wlist = [_deserialize_windows(r["windows"]) for r in ordered]
    eligible = [bool(r["eval"]["ok"]) for r in ordered]
    completed = _completed_prefix(ordered)
    time_eligible = [eligible[i] and i < completed for i in range(len(ordered))]
    unique = len({geometry_signature(w) for w, ok in zip(wlist, eligible, strict=True) if ok})
    seconds = float(sum(float(r["gen_s"]) + float(r["check_s"]) for r in ordered))
    return {
        "one": any(eligible),
        "triple": find_variable_triple(wlist, eligible),
        "unique": unique,
        "time_one": any(time_eligible),
        "time_triple": find_variable_triple(wlist, time_eligible),
        "completed": completed,
        "seconds": seconds,
    }
