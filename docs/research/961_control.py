"""Standalone control check of gf#941 variable meters before pilot #962."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

ARCHIVE = Path("/root/dev/gen-facade/tmp/wt-lume-research")
if str(ARCHIVE) not in sys.path:
    sys.path.insert(0, str(ARCHIVE))

from tools.gf941.contracts import (  # noqa: E402
    CIE_OUTDOOR_LUX,
    EPS,
    FRAME_WIDTH_M,
    GLASS_TRANSMISSION,
    LIGHT_USES,
    MAX_STEP_M,
    SENSOR_HEIGHT_M,
    ULX_PER_LUX,
    ModelKey,
    OpeningSpec,
    ShapeKind,
)
from tools.gf941.daylight import compute_house_daylight, run_closure_control  # noqa: E402
from tools.gf941.loader import DEFAULT_PILOT_ROOT, load_model_strict  # noqa: E402
from tools.gf941.panel_eval import evaluate_attempt  # noqa: E402
from tools.gf941_rank.sampling import draw_rank_variant  # noqa: E402
from tools.gf941_variable.criteria import find_variable_triple  # noqa: E402
from tools.gf941_variable.method_v import draw_variable_v  # noqa: E402
from tools.gf941_variable.seeds import ATTEMPTS_PER_HOUSE  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = REPO_ROOT / "tmp/selection/outputs/gf862/models"
EVIDENCE_PATH = ARCHIVE / "outputs/gf941/g8620024-v1/evidence.json"
FROZEN_DIR = ARCHIVE / "outputs/gf941-variable/frozen"
PANEL_DIR = ARCHIVE / "outputs/gf941-variable/panel-run-1"
MANIFEST_PATH = FROZEN_DIR / "manifest.json"
MANIFEST_SHA_PATH = FROZEN_DIR / "manifest.sha256"
SEEDS_PATH = FROZEN_DIR / "seeds_table.json"
SEEDS_SHA_PATH = FROZEN_DIR / "seeds_table.sha256"
ATTEMPTS_PATH = PANEL_DIR / "attempts.jsonl.gz"
ATTEMPTS_EXPECTED_SHA256 = "7b951411fd273265f88a2e9a8f092221391157e53143966966b8e69b170bc6c1"
HOUSES_SUMMARY_PATH = PANEL_DIR / "houses_summary.json"
RAW_SUMMARY_PATH = PANEL_DIR / "raw_summary.json"
METHODS = ("C", "V")
NICHE_WIDE = 2
PILOT_SLOTS_PER_K = 6
TARGET_ATTEMPT = 1
TARGET_METHOD = "V"
MODEL_METHOD = "C"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_sha_pair(data_path: Path, sha_path: Path) -> tuple[str, bool]:
    expected = sha_path.read_text(encoding="utf-8").strip().split()[0]
    actual = _sha256_file(data_path)
    return actual, actual == expected


def _check_hashes() -> dict[str, object]:
    manifest_sha, manifest_ok = _verify_sha_pair(MANIFEST_PATH, MANIFEST_SHA_PATH)
    seeds_sha, seeds_ok = _verify_sha_pair(SEEDS_PATH, SEEDS_SHA_PATH)
    raw = json.loads(RAW_SUMMARY_PATH.read_text(encoding="utf-8"))
    attempts_sha = _sha256_file(ATTEMPTS_PATH)
    attempts_ok = attempts_sha == ATTEMPTS_EXPECTED_SHA256
    summary_match = (
        manifest_sha == raw["manifest_sha256"] and seeds_sha == raw["seeds_table_sha256"]
    )
    ok = manifest_ok and seeds_ok and summary_match and attempts_ok
    return {
        "ok": ok,
        "manifest_sha256": manifest_sha,
        "manifest_sha_ok": manifest_ok,
        "seeds_table_sha256": seeds_sha,
        "seeds_table_sha_ok": seeds_ok,
        "raw_summary_match": summary_match,
        "attempts_jsonl_gz_sha256": attempts_sha,
        "attempts_sha_ok": attempts_ok,
    }


def _check_weights_sha() -> dict[str, object]:
    evidence = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    shas = evidence["shas"]
    results: dict[str, bool] = {}
    for key in ModelKey:
        rel = f"outputs/gf862/models/{key.value}.pt"
        path = MODELS_DIR / f"{key.value}.pt"
        results[key.value] = path.is_file() and _sha256_file(path) == shas[rel]
    return {"ok": all(results.values()), "weights_dir": str(MODELS_DIR), "matched": results}


def _check_panel_coverage(
    houses: list[dict], seed_rows: list[dict]
) -> tuple[dict[str, object], dict | None, dict | None]:
    last_id = str(houses[-1]["id"])
    expected_seeds = {
        (str(r["house_id"]), int(r["attempt"])): int(r["seed"]) for r in seed_rows
    }
    seen: dict[tuple[str, str], list[int]] = {}
    seed_mismatches = 0
    last_v1: dict | None = None
    last_c1: dict | None = None
    with gzip.open(ATTEMPTS_PATH, "rt", encoding="utf-8") as handle:
        for line in handle:
            rec = json.loads(line)
            hid = str(rec["house_id"])
            method = str(rec["method"])
            att = int(rec["attempt"])
            seen.setdefault((hid, method), []).append(att)
            if expected_seeds.get((hid, att)) != int(rec["seed"]):
                seed_mismatches += 1
            if hid == last_id and att == TARGET_ATTEMPT:
                if method == TARGET_METHOD:
                    last_v1 = rec
                elif method == MODEL_METHOD:
                    last_c1 = rec
    wanted = list(ATTEMPTS_PER_HOUSE)
    incomplete = [
        f"{h['id']}:{m}"
        for h in houses
        for m in METHODS
        if sorted(seen.get((str(h["id"]), m), [])) != wanted
    ]
    dev_ok = bool(houses) and DEFAULT_PILOT_ROOT.is_dir()
    ok = (
        dev_ok
        and not incomplete
        and seed_mismatches == 0
        and last_v1 is not None
        and last_c1 is not None
    )
    report = {
        "ok": ok,
        "dev_available": dev_ok,
        "pilot_root": str(DEFAULT_PILOT_ROOT),
        "houses": len(houses),
        "expected_attempts_per_method": wanted,
        "incomplete_pairs": incomplete[:10],
        "incomplete_count": len(incomplete),
        "seed_mismatches": seed_mismatches,
        "last_house_id": last_id,
    }
    return report, last_v1, last_c1


def _serialize_windows(wins: list[OpeningSpec]) -> list[dict]:
    return [{**asdict(w), "shape": w.shape.value} for w in wins]


def _check_replay_last_house(
    house: dict, archived: dict
) -> tuple[dict[str, object], list[OpeningSpec]]:
    seed = int(archived["seed"])
    _, wins, belts, _ = draw_variable_v(
        house, seed, niche=NICHE_WIDE, pilot_root=DEFAULT_PILOT_ROOT
    )
    actual_wins = _serialize_windows(wins)
    wins_match = actual_wins == archived["windows"]
    ev = evaluate_attempt(house, wins, belts, verify_artifacts=True)
    eval_match = ev == archived["eval"]
    report = {
        "ok": wins_match and eval_match,
        "house_id": str(house["id"]),
        "attempt": TARGET_ATTEMPT,
        "seed": seed,
        "window_count": len(wins),
        "windows_match": wins_match,
        "eval_match": eval_match,
    }
    return report, wins


def _make_op(row: int, use: str, x: float, width: float) -> OpeningSpec:
    return OpeningSpec(f"c{row}_{x}", 0, row, "1-1", use, 0, x, 0.7, width, 1.8, ShapeKind.RECT)


def _check_triple_controls(sample_house: dict) -> dict[str, object]:
    empty_ev = evaluate_attempt(sample_house, [], [], verify_artifacts=False)
    empty_rejected = (
        not empty_ev["cov_ok"]
        and not empty_ev["light_ok"]
        and any(str(r).startswith("missing_room:") for r in empty_ev["reasons"])
    )
    same = [_make_op(4, "living", 0.5, 1.8)]
    same_triple_none = find_variable_triple([same, same, same], [True, True, True]) is None
    pos_0: list[OpeningSpec] = []
    pos_1 = [_make_op(4, "living", 1.0, 1.8)]
    pos_2 = [_make_op(4, "living", 0.2, 1.2), _make_op(4, "living", 2.0, 1.2)]
    pos_triple = find_variable_triple([pos_0, pos_1, pos_2], [True, True, True])
    pos_ok = pos_triple == [0, 1, 2]
    return {
        "ok": empty_rejected and same_triple_none and pos_ok,
        "empty_rejected": empty_rejected,
        "empty_reasons": empty_ev["reasons"],
        "same_triple_is_none": same_triple_none,
        "positive_triple": pos_triple,
        "positive_ok": pos_ok,
    }


def _segments_cross(
    p0: tuple[float, float],
    p1: tuple[float, float],
    q0: tuple[float, float],
    q1: tuple[float, float],
) -> bool:
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ex, ey = q1[0] - q0[0], q1[1] - q0[1]
    det = dx * ey - dy * ex
    if abs(det) < 1e-12:
        return False
    t = ((q0[0] - p0[0]) * ey - (q0[1] - p0[1]) * ex) / det
    u = ((q0[0] - p0[0]) * dy - (q0[1] - p0[1]) * dx) / det
    return EPS < t < 1.0 - EPS and -EPS <= u <= 1.0 + EPS


def _ray_hits_aabb(
    origin: tuple[float, float, float],
    direction: tuple[float, float, float],
    nb: dict,
) -> bool:
    x0, y0, x1, y1 = (float(v) for v in nb["bounds"])
    lo_hi = ((x0, x1), (y0, y1), (0.0, float(nb["top"])))
    t_near, t_far = EPS, math.inf
    for o, d, (lo, hi) in zip(origin, direction, lo_hi, strict=True):
        if abs(d) < 1e-12:
            if o < lo or o > hi:
                return False
            continue
        t0, t1 = (lo - o) / d, (hi - o) / d
        t_near = max(t_near, min(t0, t1))
        t_far = min(t_far, max(t0, t1))
        if t_far <= t_near:
            return False
    return True


def _indep_opening_ulx(house: dict, room: dict, win: OpeningSpec) -> int:
    ring = house["ring"]
    ax, ay = float(ring[win.wall][0]), float(ring[win.wall][1])
    bx, by = float(ring[(win.wall + 1) % len(ring)][0]), float(ring[(win.wall + 1) % len(ring)][1])
    wall_len = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / wall_len, (by - ay) / wall_len
    nx_w, ny_w = (by - ay) / wall_len, (ax - bx) / wall_len
    rx, ry = float(room["center"][0]), float(room["center"][1])
    dist = (ax - rx) * nx_w + (ay - ry) * ny_w
    if dist <= EPS:
        return 0
    gw, gh = win.w - 2.0 * FRAME_WIDTH_M, win.h - 2.0 * FRAME_WIDTH_M
    nx, ny = max(1, math.ceil(gw / MAX_STEP_M)), max(1, math.ceil(gh / MAX_STEP_M))
    dx, dy = gw / nx, gh / ny
    scale = dx * dy * float(CIE_OUTDOOR_LUX) * float(GLASS_TRANSMISSION) * float(ULX_PER_LUX)
    total = 0
    for i in range(nx):
        px = ax + ux * (win.x + FRAME_WIDTH_M + (i + 0.5) * dx)
        py = ay + uy * (win.x + FRAME_WIDTH_M + (i + 0.5) * dx)
        if any(
            _segments_cross((rx, ry), (px, py), tuple(p["a"]), tuple(p["b"]))
            for p in house.get("partitions", [])
        ):
            continue
        total += _indep_column_ulx(
            house.get("neighbours", []), (px, py), (rx, ry), (win, ny, dy, dist, scale)
        )
    return total


def _indep_column_ulx(
    neighbours: list[dict],
    p_win: tuple[float, float],
    p_room: tuple[float, float],
    params: tuple[OpeningSpec, int, float, float, float],
) -> int:
    win, ny, dy, dist, scale = params
    vx, vy = p_win[0] - p_room[0], p_win[1] - p_room[1]
    subtotal = 0
    for j in range(ny):
        z = win.y + FRAME_WIDTH_M + (j + 0.5) * dy
        dz = z - SENSOR_HEIGHT_M
        if dz <= EPS:
            continue
        if any(_ray_hits_aabb((p_win[0], p_win[1], z), (vx, vy, dz), nb) for nb in neighbours):
            continue
        r2 = vx * vx + vy * vy + dz * dz
        radiance = 3.0 * (1.0 + 2.0 * (dz / math.sqrt(r2))) / (7.0 * math.pi)
        subtotal += round(radiance * dz * dist / (r2 * r2) * scale)
    return subtotal


def _check_daylight_independent(house: dict, wins: list[OpeningSpec]) -> dict[str, object]:
    ref = compute_house_daylight(house, wins, step_m=MAX_STEP_M)
    indep = {
        str(r["id"]): sum(_indep_opening_ulx(house, r, w) for w in wins)
        for r in house["rooms_detail"]
        if r["use"] in LIGHT_USES
    }
    max_diff = max((abs(ref.rooms_ulx[k] - indep[k]) for k in ref.rooms_ulx), default=0)
    lit_id = next(
        (
            wid
            for per in ref.by_opening_ulx.values()
            for wid, val in per.items()
            if val > 0
        ),
        None,
    )
    closure_ok = False
    if lit_id is not None:
        closure_ok = run_closure_control(house, wins, target_opening_id=lit_id).ok
    return {
        "ok": max_diff == 0 and closure_ok,
        "rooms_ref_ulx": ref.rooms_ulx,
        "rooms_indep_ulx": indep,
        "max_abs_diff_ulx": max_diff,
        "closure_opening_id": lit_id,
        "closure_ok": closure_ok,
    }


def _check_replay_last_house_c(house: dict, archived: dict) -> dict[str, object]:
    model = load_model_strict(MODELS_DIR / "multi.pt", ModelKey.MULTI.value, DEFAULT_PILOT_ROOT)
    seed = int(archived["seed"])
    _, wins, belts, _ = draw_rank_variant(
        model, house, seed=seed, mode=MODEL_METHOD, niche=NICHE_WIDE, pilot_root=DEFAULT_PILOT_ROOT
    )
    wins_match = _serialize_windows(wins) == archived["windows"]
    ev = evaluate_attempt(house, wins, belts, verify_artifacts=True)
    eval_match = ev == archived["eval"]
    return {
        "ok": wins_match and eval_match,
        "house_id": str(house["id"]),
        "attempt": TARGET_ATTEMPT,
        "seed": seed,
        "window_count": len(wins),
        "windows_match": wins_match,
        "eval_match": eval_match,
    }


def _deserialize_windows(raw_wins: list[dict]) -> list[OpeningSpec]:
    return [OpeningSpec(**{**w, "shape": ShapeKind(str(w["shape"]))}) for w in raw_wins]


def _load_v_attempts(house_id: str) -> list[dict]:
    recs: list[dict] = []
    with gzip.open(ATTEMPTS_PATH, "rt", encoding="utf-8") as handle:
        for line in handle:
            rec = json.loads(line)
            if str(rec["house_id"]) == house_id and str(rec["method"]) == TARGET_METHOD:
                recs.append(rec)
    recs.sort(key=lambda r: int(r["attempt"]))
    return recs


def _eval_v_summary_row(summary_row: dict) -> dict[str, object]:
    hid = str(summary_row["house_id"])
    recs = _load_v_attempts(hid)
    wlist = [_deserialize_windows(r["windows"]) for r in recs]
    light_ok = [bool(r["eval"]["light_ok"]) for r in recs]
    raw_triple = find_variable_triple(wlist, [True] * len(wlist))
    light_triple = find_variable_triple(wlist, light_ok)
    raw_match = raw_triple == summary_row["var_raw_triple"]
    light_match = light_triple == summary_row["var_light_triple"]
    return {
        "ok": len(recs) == len(ATTEMPTS_PER_HOUSE) and raw_match and light_match,
        "house_id": hid,
        "var_raw_triple": raw_triple,
        "var_raw_match": raw_match,
        "var_light_triple": light_triple,
        "var_light_match": light_match,
    }


def _check_real_triple_v(last_id: str) -> dict[str, object]:
    rows = json.loads(HOUSES_SUMMARY_PATH.read_text(encoding="utf-8"))
    v_rows = [r for r in rows if str(r["method"]) == TARGET_METHOD]
    target_row = next(r for r in v_rows if str(r["house_id"]) == last_id)
    last_check = _eval_v_summary_row(target_row)
    extra_check: dict[str, object] | None = None
    if target_row["var_light_triple"] is None:
        pos_row = next(
            (
                r
                for r in v_rows
                if int(r["slot_idx"]) >= PILOT_SLOTS_PER_K and r["var_light_triple"] is not None
            ),
            None,
        )
        if pos_row is not None:
            extra_check = _eval_v_summary_row(pos_row)
    extra_ok = True if extra_check is None else bool(extra_check["ok"])
    return {
        "ok": bool(last_check["ok"]) and extra_ok,
        "last_house": last_check,
        "extra_positive": extra_check,
    }


def main() -> int:
    hashes = _check_hashes()
    weights = _check_weights_sha()
    houses = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    seed_rows = json.loads(SEEDS_PATH.read_text(encoding="utf-8"))
    coverage, last_v1, last_c1 = _check_panel_coverage(houses, seed_rows)
    if last_v1 is None or last_c1 is None:
        result = {"ok": False, "hashes": hashes, "weights": weights, "coverage": coverage}
        print(json.dumps(result, ensure_ascii=False))
        return 1
    last_house = houses[-1]
    replay, wins = _check_replay_last_house(last_house, last_v1)
    replay_c = _check_replay_last_house_c(last_house, last_c1)
    triples = _check_triple_controls(last_house)
    real_triple_v = _check_real_triple_v(str(last_house["id"]))
    daylight = _check_daylight_independent(last_house, wins)
    all_ok = all(
        bool(sec["ok"])
        for sec in (hashes, weights, coverage, replay, replay_c, triples, real_triple_v, daylight)
    )
    result = {
        "ok": all_ok,
        "hashes": hashes,
        "weights": weights,
        "coverage": coverage,
        "replay_last_house_v1": replay,
        "replay_last_house_c1": replay_c,
        "triple_controls": triples,
        "real_triple_v": real_triple_v,
        "daylight_independent": daylight,
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
