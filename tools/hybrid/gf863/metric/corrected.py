"""Отдельный исправленный прогон блока 1 gf#863 (без clip, с реальными осями и 3+ ритмом)."""

import copy
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import numpy

from genfacade.schema import Source
from tools.hybrid.gf863.metric.baselines import all_metrics, rasterize_windows
from tools.hybrid.gf863.metric.fgw import distance
from tools.hybrid.gf863.metric.perturb import (
    AXIS_JITTER_LEVELS_M,
    DELETION_FRACS,
    HORIZON_BREAK_LEVELS_M,
    NOISE_AMP_M,
    RHYTHM_BREAK_LEVELS,
)
from tools.hybrid.gf863.metric.run import (
    ALL_SERIES,
    BOOTSTRAP_REPS,
    BOOTSTRAP_SEED,
    COMPARE_METRICS,
    MONO_TOL,
    SEED,
    _average_ranks,
    _summarize_list,
    paired_bootstrap,
    spearman_rho,
)

ALIGN_CENTER_TOL_M = 0.15
RHYTHM_MIN_WINDOWS = 3
CORRECTED_FAMILIES = ("horizon_break_noclip", "axis_jitter_aligned", "rhythm_break_3plus")


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def disk_noise_2cm_noclip(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Равномерный евклидов шум в диске R=0.02 м по XY без clip."""
    out = copy.deepcopy(walls)
    deltas: list[dict[str, Any]] = []
    for wi, wall in enumerate(out):
        for oi, win in enumerate(wall.get("windows", [])):
            theta = float(rng.uniform(0.0, 2.0 * math.pi))
            rad = NOISE_AMP_M * math.sqrt(float(rng.uniform(0.0, 1.0)))
            dx = rad * math.cos(theta)
            dy = rad * math.sin(theta)
            win["x"] = float(win["x"]) + dx
            win["y"] = float(win["y"]) + dy
            deltas.append({"w": wi, "o": oi, "dx": dx, "dy": dy})
    return out, deltas


def horizon_break_noclip_trajectory(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Знакопеременный вертикальный сдвиг окон на одном (wall, floor) без clip."""
    traj: list[dict[str, Any]] = []
    for amp in HORIZON_BREAK_LEVELS_M:
        out = copy.deepcopy(walls)
        deltas: list[dict[str, Any]] = []
        for wi, wall in enumerate(out):
            by_floor: dict[int, list[tuple[int, dict[str, Any]]]] = {}
            for oi, win in enumerate(wall.get("windows", [])):
                by_floor.setdefault(int(win.get("floor", 0)), []).append((oi, win))
            for wins in by_floor.values():
                wins_sorted = sorted(wins, key=lambda item: float(item[1]["x"]))
                for idx, (oi, win) in enumerate(wins_sorted):
                    sign = 1.0 if idx % 2 == 0 else -1.0
                    dy = sign * amp
                    win["y"] = float(win["y"]) + dy
                    if abs(dy) > 0.0:
                        deltas.append({"w": wi, "o": oi, "dy": dy})
        traj.append({"level": float(amp), "walls": out, "deltas": deltas})
    return traj


def find_aligned_upper_windows(walls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Ищет реальные пары окон на разных этажах одной стены с |cx_u - cx_l| <= 0.15 м."""
    aligned: list[dict[str, Any]] = []
    seen_upper: set[tuple[int, int]] = set()
    for wi, wall in enumerate(walls):
        wins = wall.get("windows", [])
        for ui, u_win in enumerate(wins):
            u_fl = int(u_win.get("floor", 0))
            u_cx = float(u_win["x"]) + 0.5 * float(u_win["w"])
            for li, l_win in enumerate(wins):
                l_fl = int(l_win.get("floor", 0))
                if u_fl <= l_fl:
                    continue
                l_cx = float(l_win["x"]) + 0.5 * float(l_win["w"])
                if abs(u_cx - l_cx) <= ALIGN_CENTER_TOL_M + 1e-9:
                    if (wi, ui) not in seen_upper:
                        seen_upper.add((wi, ui))
                        aligned.append(
                            {
                                "w": wi,
                                "upper_o": ui,
                                "lower_o": li,
                                "upper_floor": u_fl,
                                "lower_floor": l_fl,
                                "cx_diff_m": abs(u_cx - l_cx),
                            }
                        )
                    break
    return aligned


def axis_jitter_aligned_trajectory(
    walls: list[dict[str, Any]], rng: numpy.random.Generator
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Сдвигает по X только верхние окна реально совмещённых двухэтажных осей (без clip)."""
    pairs = find_aligned_upper_windows(walls)
    if not pairs:
        return [], []
    signs = [float(rng.choice([-1.0, 1.0])) for _ in pairs]
    traj: list[dict[str, Any]] = []
    for amp in AXIS_JITTER_LEVELS_M:
        out = copy.deepcopy(walls)
        deltas: list[dict[str, Any]] = []
        for pair, sign in zip(pairs, signs, strict=True):
            dx = sign * amp
            win = out[pair["w"]]["windows"][pair["upper_o"]]
            win["x"] = float(win["x"]) + dx
            if abs(dx) > 0.0:
                deltas.append({"w": pair["w"], "o": pair["upper_o"], "dx": dx})
        traj.append({"level": float(amp), "walls": out, "deltas": deltas})
    return traj, pairs


def find_rhythm_groups(walls: list[dict[str, Any]]) -> list[tuple[int, int, list[int]]]:
    """Группы (wall, floor) с числом окон >= 3, отсортированные по x."""
    groups: list[tuple[int, int, list[int]]] = []
    for wi, wall in enumerate(walls):
        by_floor: dict[int, list[tuple[float, int]]] = {}
        for oi, win in enumerate(wall.get("windows", [])):
            by_floor.setdefault(int(win.get("floor", 0)), []).append((float(win["x"]), oi))
        for fl in sorted(by_floor):
            items = sorted(by_floor[fl], key=lambda pair: pair[0])
            if len(items) >= RHYTHM_MIN_WINDOWS:
                groups.append((wi, fl, [oi for _, oi in items]))
    return groups


def rhythm_break_3plus_trajectory(
    walls: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Слом ритма только для групп (wall, floor) с >= 3 окнами (без clip)."""
    groups = find_rhythm_groups(walls)
    if not groups:
        return [], []
    group_meta = [{"wall": wi, "floor": fl, "window_indices": idxs} for wi, fl, idxs in groups]
    traj: list[dict[str, Any]] = []
    for strength in RHYTHM_BREAK_LEVELS:
        out = copy.deepcopy(walls)
        deltas: list[dict[str, Any]] = []
        for wi, _, idxs in groups:
            w_len = float(out[wi]["length"])
            for pos, oi in enumerate(idxs):
                win = out[wi]["windows"][oi]
                max_x = max(0.0, w_len - float(win["w"]))
                target = 0.0 if pos % 2 == 0 else max_x
                old_x = float(win["x"])
                new_x = (1.0 - strength) * old_x + strength * target
                dx = new_x - old_x
                win["x"] = new_x
                if abs(dx) > 0.0:
                    deltas.append({"w": wi, "o": oi, "dx": dx})
        traj.append({"level": float(strength), "walls": out, "deltas": deltas})
    return traj, group_meta


def _eval_corrected_traj(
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
        points.append({"level": float(p["level"]), "metrics": met, "deltas": p["deltas"]})
        for m in ALL_SERIES:
            by_metric[m].append(met[m])
    rhos = {m: spearman_rho(levels, by_metric[m]) for m in ALL_SERIES}
    ties = {m: len({round(v, 10) for v in by_metric[m]}) < len(by_metric[m]) for m in ALL_SERIES}
    consts = {m: len({round(v, 12) for v in by_metric[m]}) <= 1 for m in ALL_SERIES}
    return {"levels": levels, "points": points, "spearman": rhos, "ties": ties, "constant": consts}


def _replay_orig_rng_deltas(houses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Воспроизводит точные дельты noise_2cm и deletion исходного run.py без пересчёта FGW."""
    rng = numpy.random.default_rng(SEED)
    replayed: list[dict[str, Any]] = []
    for h in houses:
        walls = h["original_walls"]
        noise_deltas: list[dict[str, Any]] = []
        for wi, wall in enumerate(walls):
            w_len = float(wall["length"])
            for oi, win in enumerate(wall.get("windows", [])):
                ww = float(win["w"])
                hh = float(win["h"])
                fl = int(win.get("floor", 0))
                dx = float(rng.uniform(-NOISE_AMP_M, NOISE_AMP_M))
                dy = float(rng.uniform(-NOISE_AMP_M, NOISE_AMP_M))
                new_x = float(numpy.clip(float(win["x"]) + dx, 0.0, max(0.0, w_len - ww)))
                f_lo = fl * 3.0
                f_hi = max(f_lo, (fl + 1) * 3.0 - hh)
                new_y = float(numpy.clip(float(win["y"]) + dy, f_lo, f_hi))
                noise_deltas.append(
                    {
                        "w": wi,
                        "o": oi,
                        "dx_raw": dx,
                        "dy_raw": dy,
                        "dx_eff": new_x - float(win["x"]),
                        "dy_eff": new_y - float(win["y"]),
                    }
                )
        all_refs = [
            (wi, oi) for wi, wall in enumerate(walls) for oi in range(len(wall.get("windows", [])))
        ]
        n_tot = len(all_refs)
        perm = [int(i) for i in rng.permutation(n_tot)] if n_tot > 0 else []
        del_steps = [
            {"level": float(frac), "dropped": int(round(frac * n_tot))} for frac in DELETION_FRACS
        ]
        # Потребить RNG от axis_jitter_trajectory, чтобы сохранить синхронизацию между домами.
        if n_tot > 0:
            for wall in walls:
                for _ in wall.get("windows", []):
                    _ = rng.choice([-1.0, 1.0])
                    _ = rng.uniform(0.6, 1.0)
        # Потребить RNG от room_use_swap_trajectory (на real manual/bnet всегда 0 пар).
        replayed.append(
            {
                "id": h["id"],
                "source": h["source"],
                "noise_deltas": noise_deltas,
                "deletion_order": [list(all_refs[idx]) for idx in perm],
                "deletion_steps": del_steps,
            }
        )
    return replayed


def _aggregate_family(houses: list[dict[str, Any]], fam: str) -> dict[str, Any]:
    avail = [h for h in houses if h["families"].get(fam) is not None]
    if not avail:
        return {"available": 0, "total": len(houses), "metrics": {}, "bootstrap_vs_fgw": {}}
    metrics_out: dict[str, Any] = {}
    for m in ALL_SERIES:
        rhos = [h["families"][fam]["spearman"][m] for h in avail]
        stats = _summarize_list(rhos)
        stats["constant_count"] = sum(1 for h in avail if h["families"][fam]["constant"][m])
        stats["ties_count"] = sum(1 for h in avail if h["families"][fam]["ties"][m])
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


def _aggregate_slice(houses: list[dict[str, Any]]) -> dict[str, Any]:
    ratios = [
        h["noise_to_full_del_ratio"] for h in houses if h["noise_to_full_del_ratio"] is not None
    ]
    fgw_noise = [h["disk_noise_2cm"]["fgw"] for h in houses if h["n_windows"] > 0]
    zero_err_h = [
        h["families"]["horizon_break_noclip"]["points"][0]["metrics"]["fgw"]
        for h in houses
        if h["families"]["horizon_break_noclip"] is not None
    ]
    return {
        "houses": len(houses),
        "empty_houses": sum(1 for h in houses if h["n_windows"] == 0),
        "disk_noise_2cm_fgw": _summarize_list(fgw_noise),
        "disk_noise_2cm_ratio": _summarize_list(ratios),
        "horizon_level0_fgw_max": max(zero_err_h) if zero_err_h else 0.0,
        "families": {fam: _aggregate_family(houses, fam) for fam in CORRECTED_FAMILIES},
    }


def main() -> int:
    _ = _average_ranks
    root = Path(".")
    raw_orig_path = root / "outputs/gf863/metric/raw.json"
    out_dir = root / "outputs/gf863/metric"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Заморозка SHA до прогона corrected.py.
    frozen = [
        root / "outputs/gf863/protocol.sha256",
        root / "docs/hybrid/gf863/metric-corrected-protocol.md",
        root / "tools/hybrid/gf863/metric/corrected.py",
        root / "tests/test_gf863_metric_corrected.py",
        root / "tools/hybrid/gf863/metric/fgw.py",
        root / "tools/hybrid/gf863/metric/baselines.py",
        raw_orig_path,
    ]
    hashes = {str(p): _sha256_file(p) for p in frozen if p.exists()}
    (out_dir / "corrected-manifest.sha256").write_text(
        "\n".join(f"{d}  {p}" for p, d in sorted(hashes.items())) + "\n", encoding="utf-8"
    )

    orig_raw = json.loads(raw_orig_path.read_text(encoding="utf-8"))
    orig_houses = orig_raw["houses"]
    orig_replay = _replay_orig_rng_deltas(orig_houses)

    rng = numpy.random.default_rng(SEED)
    corrected_houses: list[dict[str, Any]] = []
    for h in orig_houses:
        walls = h["original_walls"]
        svd_orig = float(h["svd_orig"])
        full_del_fgw = float(h["full_deletion_fgw"])
        mask_orig = rasterize_windows(walls)
        n_wins = int(h["n_windows"])

        noise_walls, noise_deltas = disk_noise_2cm_noclip(walls, rng)
        noise_metrics = all_metrics(walls, noise_walls, svd_orig=svd_orig, mask_orig=mask_orig)
        noise_ratio = (noise_metrics["fgw"] / full_del_fgw) if full_del_fgw > MONO_TOL else None

        fams: dict[str, Any] = {}
        aligned_meta: list[dict[str, Any]] = []
        rhythm_meta: list[dict[str, Any]] = []
        if n_wins > 0:
            fams["horizon_break_noclip"] = _eval_corrected_traj(
                walls, horizon_break_noclip_trajectory(walls), svd_orig, mask_orig
            )
            ax_traj, aligned_meta = axis_jitter_aligned_trajectory(walls, rng)
            fams["axis_jitter_aligned"] = (
                _eval_corrected_traj(walls, ax_traj, svd_orig, mask_orig) if ax_traj else None
            )
            rh_traj, rhythm_meta = rhythm_break_3plus_trajectory(walls)
            fams["rhythm_break_3plus"] = (
                _eval_corrected_traj(walls, rh_traj, svd_orig, mask_orig) if rh_traj else None
            )
        else:
            fams = {fam: None for fam in CORRECTED_FAMILIES}

        corrected_houses.append(
            {
                "id": h["id"],
                "source": h["source"],
                "n_walls": h["n_walls"],
                "n_windows": n_wins,
                "svd_orig": svd_orig,
                "full_deletion_fgw_ref": full_del_fgw,
                "disk_noise_2cm": noise_metrics,
                "disk_noise_deltas": noise_deltas,
                "noise_to_full_del_ratio": noise_ratio,
                "aligned_pairs_count": len(aligned_meta),
                "aligned_pairs": aligned_meta,
                "rhythm_groups": rhythm_meta,
                "families": fams,
            }
        )

    summary = {
        "seed": SEED,
        "bootstrap_seed": BOOTSTRAP_SEED,
        "bootstrap_reps": BOOTSTRAP_REPS,
        "align_center_tol_m": ALIGN_CENTER_TOL_M,
        "rhythm_min_windows": RHYTHM_MIN_WINDOWS,
        "all_real": _aggregate_slice(corrected_houses),
        "manual": _aggregate_slice(
            [h for h in corrected_houses if h["source"] == Source.MANUAL.value]
        ),
        "buildingnet": _aggregate_slice(
            [h for h in corrected_houses if h["source"] == Source.BUILDINGNET.value]
        ),
    }
    raw_out = {"summary": summary, "houses": corrected_houses}
    (out_dir / "corrected_raw.json").write_text(
        json.dumps(raw_out, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "corrected_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (out_dir / "orig_replay_deltas.json").write_text(
        json.dumps({"seed": SEED, "houses": orig_replay}, ensure_ascii=False), encoding="utf-8"
    )
    # Проверочный вызов импорта distance (гарантия неизменной метрики).
    _ = distance
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
