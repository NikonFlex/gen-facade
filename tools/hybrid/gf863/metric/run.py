"""Прогон блока 1 gf#863: FGW против SVD-2026 и простых бейзлайнов (только train)."""

import hashlib
import json
import math
import time
from pathlib import Path
from statistics import median
from typing import Any

import numpy

from genfacade.schema import ElementClass, Sample, Source
from tools.hybrid.gf862.core import drawing, targets
from tools.hybrid.gf862.grid.roundtrip import _collect_train_files, read_train_sample
from tools.hybrid.gf863.metric.baselines import (
    RASTER_SIZE,
    SVD_K_MAX,
    all_metrics,
    rasterize_windows,
    svd_regularity,
    window_count,
)
from tools.hybrid.gf863.metric.fgw import (
    FGW_ALPHA,
    FLOOR_HEIGHT_M,
    OVAL_SHAPE_ALIAS,
    SINKHORN_EPS,
    WALL_MASS_SHARE,
    WINDOW_MASS_SHARE,
    OpeningShape,
    RoomFunction,
    distance,
    fgw_details,
)
from tools.hybrid.gf863.metric.perturb import (
    LIVING_USES,
    apply_noise_2cm,
    axis_jitter_trajectory,
    cyclic_shift,
    deletion_trajectory,
    horizon_break_trajectory,
    rhythm_break_trajectory,
    room_use_swap_trajectory,
)

SEED = 8631
BOOTSTRAP_SEED = 863
BOOTSTRAP_REPS = 10_000
MONO_TOL = 1e-8
COMPARE_METRICS = ("fgw", "svd_abs_diff", "window_count_diff", "glazing_ratio_diff", "raster_l1")
ALL_SERIES = (*COMPARE_METRICS, "svd_raw")
FAMILIES = ("axis_jitter", "horizon_break", "rhythm_break", "room_use_swap")
LEVEL_KEY = "level"
WALLS_KEY = "walls"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _average_ranks(vals: list[float]) -> numpy.ndarray:
    order = numpy.argsort(vals, kind="mergesort")
    ranks = numpy.empty(len(vals), dtype=numpy.float64)
    i = 0
    while i < len(vals):
        j = i
        while j + 1 < len(vals) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        avg = 0.5 * (i + j) + 1.0
        ranks[order[i : j + 1]] = avg
        i = j + 1
    return ranks


def spearman_rho(xs: list[float], ys: list[float]) -> float:
    """Спирмен с усреднением рангов связок; для константного ряда возвращает 0.0."""
    if len(xs) < 2 or len(xs) != len(ys):
        return 0.0
    if len(set(xs)) <= 1 or len(set(ys)) <= 1:
        return 0.0
    rx = _average_ranks(xs)
    ry = _average_ranks(ys)
    rx = rx - rx.mean()
    ry = ry - ry.mean()
    denom = float(math.sqrt(float(numpy.sum(rx * rx) * numpy.sum(ry * ry))))
    if denom <= 1e-15:
        return 0.0
    return float(numpy.sum(rx * ry) / denom)


def paired_bootstrap(
    a: list[float], b: list[float], reps: int = BOOTSTRAP_REPS, seed: int = BOOTSTRAP_SEED
) -> dict[str, Any]:
    """Парный bootstrap разности (a - b) по домам: mean, linear q025/q975, wins/losses/ties."""
    if not a or len(a) != len(b):
        return {"n": 0, "mean_diff": 0.0, "lo": 0.0, "hi": 0.0, "wins": 0, "losses": 0, "ties": 0}
    arr_a = numpy.asarray(a, dtype=numpy.float64)
    arr_b = numpy.asarray(b, dtype=numpy.float64)
    diff = arr_a - arr_b
    n = len(diff)
    rng = numpy.random.default_rng(seed)
    idx = rng.integers(0, n, size=(reps, n))
    boot_means = diff[idx].mean(axis=1)
    lo, hi = numpy.quantile(boot_means, [0.025, 0.975], method="linear")
    return {
        "n": int(n),
        "mean_diff": float(diff.mean()),
        "lo": float(lo),
        "hi": float(hi),
        "wins": int(numpy.sum(diff > MONO_TOL)),
        "losses": int(numpy.sum(diff < -MONO_TOL)),
        "ties": int(numpy.sum(numpy.abs(diff) <= MONO_TOL)),
    }


def _sample_to_walls(sample: Sample) -> list[dict[str, Any]]:
    heights = sample.sheet.spec.floor_heights_m
    default_fh = float(median(heights)) if heights else FLOOR_HEIGHT_M
    n_floors = max(1, int(sample.sheet.spec.floors))
    walls: list[dict[str, Any]] = []
    for facade in sample.sheet.facades:
        wins: list[dict[str, Any]] = []
        for elem in facade.elements:
            if elem.cls is not ElementClass.WINDOW:
                continue
            fl = (
                max(0, int(elem.floor) - 1)
                if elem.floor is not None
                else max(0, int((elem.y_m + 1e-6) / default_fh))
            )
            variant_kind = elem.variant.get("kind") if isinstance(elem.variant, dict) else None
            shape = str(variant_kind or OpeningShape.RECT.value).lower()
            if shape == OVAL_SHAPE_ALIAS:
                shape = OpeningShape.ROUND.value
            wins.append(
                {
                    "x": round(float(elem.x_m), 6),
                    "y": round(float(elem.y_m), 6),
                    "w": round(float(elem.w_m), 6),
                    "h": round(float(elem.h_m), 6),
                    "shape": shape,
                    "floor": fl,
                    "row": int(facade.side.index),
                    "use": RoomFunction.UNKNOWN.value,
                }
            )
        walls.append(
            {
                "length": round(float(facade.side.length_m), 6),
                "floors": n_floors,
                "windows": wins,
            }
        )
    return walls


def _label_fresh_walls(rec: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    tokens = targets.teacher(rec, 0, False)
    walls = drawing.decode(rec, tokens, "multi")
    row_to_use: dict[int, str] = {}
    cur = len(rec["walls"])
    for wall in rec["walls"]:
        for span in wall["spans"]:
            row_to_use[cur] = str(span.get("use", RoomFunction.UNKNOWN.value))
            cur += 1
    seen: set[str] = set()
    for wall in walls:
        for win in wall["windows"]:
            u = row_to_use.get(int(win["row"]), RoomFunction.UNKNOWN.value)
            win["use"] = u
            seen.add(u)
    return walls, bool(seen & LIVING_USES) and (RoomFunction.BATH.value in seen)


def _load_fresh_labelled_houses(
    base_path: Path, limit: int = 24
) -> list[tuple[str, list[dict[str, Any]]]]:
    """Дополнительный срез размеченных fresh-домов из учебного пула GF862 (living + bath)."""
    if not base_path.exists():
        return []
    records = json.loads(base_path.read_text(encoding="utf-8"))
    found: list[tuple[str, list[dict[str, Any]]]] = []
    for rec in records:
        if rec.get("source") != "fresh":
            continue
        walls, ok = _label_fresh_walls(rec)
        if ok:
            found.append((str(rec["id"]), walls))
        if len(found) >= limit:
            break
    return found


def _compact_curve_point(
    level: float, metrics: dict[str, float], extra: dict[str, Any] | None = None
) -> dict[str, Any]:
    item: dict[str, Any] = {"level": level, "metrics": metrics}
    if extra:
        item.update(extra)
    return item


def _has_ties(vals: list[float]) -> bool:
    return len(set(round(v, 10) for v in vals)) < len(vals)


def _eval_trajectory(
    orig_walls: list[dict[str, Any]],
    traj: list[dict[str, Any]],
    svd_orig: float,
    mask_orig: numpy.ndarray,
) -> dict[str, Any]:
    levels = [float(p["level"]) for p in traj]
    points: list[dict[str, Any]] = []
    by_metric: dict[str, list[float]] = {m: [] for m in ALL_SERIES}
    for p in traj:
        met = all_metrics(orig_walls, p["walls"], svd_orig=svd_orig, mask_orig=mask_orig)
        extra = {k: v for k, v in p.items() if k not in {LEVEL_KEY, WALLS_KEY}}
        points.append(_compact_curve_point(float(p["level"]), met, extra))
        for m in ALL_SERIES:
            by_metric[m].append(met[m])
    rhos = {m: spearman_rho(levels, by_metric[m]) for m in ALL_SERIES}
    ties = {m: _has_ties(by_metric[m]) for m in ALL_SERIES}
    consts = {m: (len(set(round(v, 12) for v in by_metric[m])) <= 1) for m in ALL_SERIES}
    return {"levels": levels, "points": points, "spearman": rhos, "ties": ties, "constant": consts}


def _eval_single_house(
    house_id: str,
    source: str,
    walls: list[dict[str, Any]],
    rng: numpy.random.Generator,
) -> dict[str, Any]:
    mask_orig = rasterize_windows(walls)
    svd_orig = svd_regularity(walls, mask=mask_orig)
    n_wins = window_count(walls)

    t0 = time.perf_counter()
    self_det = fgw_details(walls, walls)
    self_ms = (time.perf_counter() - t0) * 1000.0

    shift_dists: list[float] = []
    for k in range(len(walls)):
        shift_dists.append(distance(cyclic_shift(walls, k), walls))

    noise_walls = apply_noise_2cm(walls, rng)
    noise_metrics = all_metrics(walls, noise_walls, svd_orig=svd_orig, mask_orig=mask_orig)

    del_traj = deletion_trajectory(walls, rng)
    del_eval = _eval_trajectory(walls, del_traj, svd_orig, mask_orig)
    fgw_del_vals = [pt["metrics"]["fgw"] for pt in del_eval["points"]]
    del_decreases = sum(
        1 for a, b in zip(fgw_del_vals, fgw_del_vals[1:], strict=False) if b < a - MONO_TOL
    )
    full_del_fgw = fgw_del_vals[-1] if fgw_del_vals else 0.0
    noise_ratio = (noise_metrics["fgw"] / full_del_fgw) if full_del_fgw > MONO_TOL else None

    families: dict[str, Any] = {}
    if n_wins > 0:
        families["axis_jitter"] = _eval_trajectory(
            walls, axis_jitter_trajectory(walls, rng), svd_orig, mask_orig
        )
        families["horizon_break"] = _eval_trajectory(
            walls, horizon_break_trajectory(walls, rng), svd_orig, mask_orig
        )
        families["rhythm_break"] = _eval_trajectory(
            walls, rhythm_break_trajectory(walls, rng), svd_orig, mask_orig
        )
    else:
        families["axis_jitter"] = None
        families["horizon_break"] = None
        families["rhythm_break"] = None

    swap_traj = room_use_swap_trajectory(walls, rng)
    families["room_use_swap"] = (
        _eval_trajectory(walls, swap_traj, svd_orig, mask_orig) if swap_traj else None
    )

    return {
        "id": house_id,
        "source": source,
        "n_walls": len(walls),
        "n_windows": n_wins,
        "svd_orig": svd_orig,
        "original_walls": walls,
        "self_fgw": self_det["distance"],
        "self_marginal_err": self_det["marginal_err"],
        "self_ms": self_ms,
        "cyclic_shift_max": max(shift_dists) if shift_dists else 0.0,
        "cyclic_shift_all": shift_dists,
        "noise_2cm": noise_metrics,
        "noise_to_full_del_ratio": noise_ratio,
        "deletion": del_eval,
        "deletion_decreases": del_decreases,
        "full_deletion_fgw": full_del_fgw,
        "families": families,
    }


def _summarize_list(vals: list[float]) -> dict[str, float]:
    if not vals:
        return {"n": 0, "mean": 0.0, "median": 0.0, "p25": 0.0, "p75": 0.0, "max": 0.0}
    arr = numpy.asarray(vals, dtype=numpy.float64)
    p25, p50, p75 = numpy.quantile(arr, [0.25, 0.50, 0.75], method="linear")
    return {
        "n": int(len(arr)),
        "mean": float(arr.mean()),
        "median": float(p50),
        "p25": float(p25),
        "p75": float(p75),
        "max": float(arr.max()),
    }


def _aggregate_family(houses: list[dict[str, Any]], fam: str) -> dict[str, Any]:
    avail = [h for h in houses if h["families"].get(fam) is not None]
    if not avail:
        return {"available": 0, "total": len(houses), "metrics": {}, "bootstrap_vs_fgw": {}}
    metrics_out: dict[str, Any] = {}
    for m in ALL_SERIES:
        rhos = [h["families"][fam]["spearman"][m] for h in avail]
        consts = sum(1 for h in avail if h["families"][fam]["constant"][m])
        ties = sum(1 for h in avail if h["families"][fam]["ties"][m])
        stats = _summarize_list(rhos)
        stats["constant_count"] = consts
        stats["ties_count"] = ties
        metrics_out[m] = stats
    fgw_rhos = [h["families"][fam]["spearman"]["fgw"] for h in avail]
    boot = {
        m: paired_bootstrap(fgw_rhos, [h["families"][fam]["spearman"][m] for h in avail])
        for m in COMPARE_METRICS
        if m != "fgw"
    }
    return {
        "available": len(avail),
        "total": len(houses),
        "metrics": metrics_out,
        "bootstrap_vs_fgw": boot,
    }


def _aggregate_deletion(houses: list[dict[str, Any]]) -> dict[str, Any]:
    non_empty = [h for h in houses if h["n_windows"] > 0]
    metrics_out = {
        m: _summarize_list([h["deletion"]["spearman"][m] for h in non_empty]) for m in ALL_SERIES
    }
    zero_svd_at_100 = sum(
        1 for h in non_empty if h["deletion"]["points"][-1]["metrics"]["svd_raw"] <= 1e-12
    )
    fgw_full_pos = sum(1 for h in non_empty if h["full_deletion_fgw"] > MONO_TOL)
    decreases_houses = sum(1 for h in non_empty if h["deletion_decreases"] > 0)
    decreases_steps = sum(h["deletion_decreases"] for h in non_empty)
    return {
        "available": len(non_empty),
        "total": len(houses),
        "metrics_spearman": metrics_out,
        "fgw_full_deletion_positive": fgw_full_pos,
        "fgw_monotonic_decreases_houses": decreases_houses,
        "fgw_monotonic_decreases_steps": decreases_steps,
        "svd_zero_at_100pct": zero_svd_at_100,
    }


def _aggregate_slice(
    houses: list[dict[str, Any]], sym_diffs: list[float], pair_ms: list[float]
) -> dict[str, Any]:
    noise_ratios = [
        h["noise_to_full_del_ratio"] for h in houses if h["noise_to_full_del_ratio"] is not None
    ]
    return {
        "houses": len(houses),
        "empty_houses": sum(1 for h in houses if h["n_windows"] == 0),
        "self_fgw": _summarize_list([h["self_fgw"] for h in houses]),
        "self_marginal_err": _summarize_list([h["self_marginal_err"] for h in houses]),
        "cyclic_shift_max": _summarize_list([h["cyclic_shift_max"] for h in houses]),
        "symmetry_diff": _summarize_list(sym_diffs),
        "timing_ms": _summarize_list(pair_ms),
        "noise_2cm_ratio": _summarize_list(noise_ratios),
        "deletion": _aggregate_deletion(houses),
        "families": {fam: _aggregate_family(houses, fam) for fam in FAMILIES},
    }


def main() -> int:
    root = Path(".")
    manual_dir = Path("/root/dev/gen-facade/data/samples/manual")
    bnet_dir = Path("/root/dev/gen-facade/data/samples/buildingnet")
    fresh_base = root / "outputs/gf862/data/base.json"
    out_dir = root / "outputs/gf863/metric"
    out_dir.mkdir(parents=True, exist_ok=True)

    manual_files = _collect_train_files(manual_dir, None)
    bnet_files = _collect_train_files(bnet_dir, 100)

    # Заморозка SHA до прогона.
    code_files = sorted(Path(__file__).parent.glob("*.py"))
    frozen = [
        root / "outputs/gf863/protocol.sha256",
        root / "docs/hybrid/gf863/protocol.md",
        root / "docs/hybrid/gf863/metric.md",
        root / "tests/test_gf863_metric.py",
        *code_files,
        *manual_files,
        *bnet_files,
    ]
    hashes = {str(p): _sha256_file(p) for p in frozen if p.exists()}

    rng = numpy.random.default_rng(SEED)
    houses: list[dict[str, Any]] = []
    refusals: list[dict[str, str]] = []
    for src_name, paths in (
        (Source.MANUAL.value, manual_files),
        (Source.BUILDINGNET.value, bnet_files),
    ):
        for p in paths:
            try:
                sample = read_train_sample(p)
                walls = _sample_to_walls(sample)
            except Exception as exc:  # noqa: BLE001
                refusals.append({"file": p.name, "source": src_name, "error": str(exc)})
                continue
            houses.append(_eval_single_house(sample.id, src_name, walls, rng))

    # Проверка симметрии и скорости на выборке пар.
    sym_diffs: list[float] = []
    pair_ms: list[float] = []
    n_pairs = min(25, len(houses) // 2)
    for i in range(n_pairs):
        wa = houses[i]["original_walls"]
        wb = houses[-1 - i]["original_walls"]
        t0 = time.perf_counter()
        dab = distance(wa, wb)
        pair_ms.append((time.perf_counter() - t0) * 1000.0)
        dba = distance(wb, wa)
        sym_diffs.append(abs(dab - dba))

    # Если в manual+BuildingNet нет домов с living+bath — дополнительный срез на fresh train.
    real_swap_avail = sum(1 for h in houses if h["families"]["room_use_swap"] is not None)
    fresh_houses: list[dict[str, Any]] = []
    if real_swap_avail == 0:
        for fid, fwalls in _load_fresh_labelled_houses(fresh_base, limit=24):
            fresh_houses.append(_eval_single_house(fid, "fresh", fwalls, rng))

    summary = {
        "seed": SEED,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_reps": BOOTSTRAP_REPS,
        "fgw_params": {
            "alpha": FGW_ALPHA,
            "wall_mass_share": WALL_MASS_SHARE,
            "window_mass_share": WINDOW_MASS_SHARE,
            "sinkhorn_eps": SINKHORN_EPS,
            "raster_size": RASTER_SIZE,
            "svd_k_max": SVD_K_MAX,
        },
        "refusals": refusals,
        "all_real": _aggregate_slice(houses, sym_diffs, pair_ms),
        "manual": _aggregate_slice(
            [h for h in houses if h["source"] == Source.MANUAL.value], [], []
        ),
        "buildingnet": _aggregate_slice(
            [h for h in houses if h["source"] == Source.BUILDINGNET.value], [], []
        ),
        "fresh_swap_supplement": _aggregate_slice(fresh_houses, [], []) if fresh_houses else None,
    }
    raw = {
        "summary": summary,
        "houses": houses,
        "fresh_swap_houses": fresh_houses,
    }
    manifest_lines = [f"{d}  {p}" for p, d in sorted(hashes.items())]
    (out_dir / "manifest.sha256").write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")
    (out_dir / "raw.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
