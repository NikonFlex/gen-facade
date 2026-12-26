"""Геометрические признаки, независимая физика и trust region (gf#862 Блок 5)."""

import math
from statistics import mean, pstdev
from typing import Any

import torch

from .data import FacadeGeom, OpeningGeom, OpeningKind, WallGeom

FEATURE_DIM = 20
IDX_SILL_STD = 11
IDX_HEAD_STD = 12
HARD_MIN_GAP_M = 0.20
MIN_WIN_W_M = 0.40
MAX_WIN_W_M = 4.00
MIN_WIN_H_M = 0.50
MAX_WIN_H_M = 3.20
MIN_GLAZING_RATIO = 0.06
MAX_GLAZING_RATIO = 0.70


def _cv(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = mean(vals)
    return pstdev(vals) / m if abs(m) > 1e-6 else 0.0


def _std(vals: list[float]) -> float:
    return pstdev(vals) if len(vals) >= 2 else 0.0


def _wall_gaps(wall: WallGeom) -> tuple[list[float], int, float]:
    ordered = sorted(wall.openings, key=lambda o: (o.floor, o.x_m))
    gaps: list[float] = []
    collisions = 0
    depth = 0.0
    for idx in range(len(ordered) - 1):
        a, b = ordered[idx], ordered[idx + 1]
        if a.floor != b.floor:
            continue
        gap = b.x_m - (a.x_m + a.w_m)
        gaps.append(gap)
        if gap < -1e-6:
            collisions += 1
            depth += abs(gap)
    return gaps, collisions, depth


def _symmetry_error(wall: WallGeom) -> float:
    if not wall.openings or wall.length_m <= 1e-6:
        return 0.0
    centers = sorted((o.x_m + o.w_m / 2.0) / wall.length_m for o in wall.openings)
    return mean(abs(c - (1.0 - r)) for c, r in zip(centers, reversed(centers), strict=True))


def _floor_alignment(walls: list[WallGeom]) -> float:
    errors: list[float] = []
    for wall in walls:
        f1 = [o.x_m + o.w_m / 2.0 for o in wall.openings if o.floor == 1]
        f2 = [o.x_m + o.w_m / 2.0 for o in wall.openings if o.floor >= 2]
        if f1 and f2:
            errors.extend(min(abs(x - y) for y in f1) for x in f2)
    return mean(errors) if errors else 0.0


def _oob_count(wall: WallGeom) -> int:
    count = 0
    for o in wall.openings:
        if o.x_m < -1e-6 or o.x_m + o.w_m > wall.length_m + 1e-6:
            count += 1
        elif o.y_m < -1e-6 or o.y_m + o.h_m > wall.height_m + 1e-6:
            count += 1
    return count


def extract_features(geom: FacadeGeom) -> torch.Tensor:
    """Извлекает 20 масштабно-инвариантных признаков гармонии фасада."""
    all_ops = [o for w in geom.walls for o in w.openings]
    wins = [o for o in all_ops if o.cls == OpeningKind.WINDOW]
    wall_area = sum(max(w.length_m * w.height_m, 1e-6) for w in geom.walls)
    win_area = sum(o.w_m * o.h_m for o in wins)
    glazing_ratio = win_area / max(wall_area, 1e-6)
    gaps: list[float] = []
    collisions = 0
    coll_depth = 0.0
    oob = 0
    edge_bad = 0
    for wall in geom.walls:
        wg, wc, wd = _wall_gaps(wall)
        gaps.extend(wg)
        collisions += wc
        coll_depth += wd
        oob += _oob_count(wall)
        edge_bad += sum(
            1 for o in wall.openings if o.x_m < 0.15 or o.x_m + o.w_m > wall.length_m - 0.15
        )
    centers_rel = [
        (o.x_m + o.w_m / 2.0) / max(w.length_m, 1e-6) for w in geom.walls for o in w.openings
    ]
    com_offset = abs(mean(centers_rel) - 0.5) if centers_rel else 0.5
    sym_err = mean(_symmetry_error(w) for w in geom.walls) if geom.walls else 0.0
    sill_stds: list[float] = []
    head_stds: list[float] = []
    for wall in geom.walls:
        by_floor: dict[int, list[OpeningGeom]] = {}
        for o in wall.openings:
            if o.cls == OpeningKind.WINDOW:
                by_floor.setdefault(o.floor, []).append(o)
        for group in by_floor.values():
            if len(group) >= 2:
                sill_stds.append(_std([o.y_m for o in group]))
                head_stds.append(_std([o.y_m + o.h_m for o in group]))
    sill_std = max(sill_stds) if sill_stds else 0.0
    head_std = max(head_stds) if head_stds else 0.0
    aspects = [o.h_m / max(o.w_m, 1e-6) for o in wins]
    aspect_extreme = sum(1 for a in aspects if a < 0.4 or a > 3.2) / max(len(aspects), 1)
    empty_walls = sum(1 for w in geom.walls if not w.openings) / max(len(geom.walls), 1)
    min_gap = min(gaps) if gaps else 1.0
    mean_gap = mean(gaps) if gaps else 1.0
    std_gap = _std(gaps)
    vec = [
        glazing_ratio,
        len(all_ops) / max(len(geom.walls) * 4.0, 1.0),
        len(wins) / max(len(all_ops), 1.0),
        com_offset,
        sym_err,
        min(max(min_gap, -1.0), 3.0),
        min(max(mean_gap, -1.0), 5.0),
        min(std_gap, 3.0),
        float(edge_bad) / max(len(all_ops), 1.0),
        _cv([o.w_m for o in wins]),
        _cv([o.h_m for o in wins]),
        sill_std,
        head_std,
        _floor_alignment(geom.walls),
        float(collisions),
        coll_depth,
        float(oob),
        aspect_extreme,
        empty_walls,
        max(0.0, 1.0 - glazing_ratio),
    ]
    return torch.tensor(vec, dtype=torch.float32)


def _wall_physics(wall: WallGeom) -> tuple[list[str], float]:
    violations: list[str] = []
    if _oob_count(wall) > 0:
        violations.append(f"w{wall.index}_out_of_bounds")
    gaps, collisions, _ = _wall_gaps(wall)
    if collisions > 0:
        violations.append(f"w{wall.index}_collision")
    if any(g < HARD_MIN_GAP_M for g in gaps):
        violations.append(f"w{wall.index}_narrow_pier")
    win_area = 0.0
    for o in wall.openings:
        if o.cls != OpeningKind.WINDOW:
            continue
        win_area += o.w_m * o.h_m
        if o.w_m < MIN_WIN_W_M or o.w_m > MAX_WIN_W_M:
            violations.append(f"w{wall.index}_{o.opening_id}_width")
        if o.h_m < MIN_WIN_H_M or o.h_m > MAX_WIN_H_M:
            violations.append(f"w{wall.index}_{o.opening_id}_height")
    return violations, win_area


def check_physics(geom: FacadeGeom) -> dict[str, Any]:
    """Независимый детерминированный физический фильтр (не использует веса критика)."""
    violations: list[str] = []
    total_area = sum(max(w.length_m * w.height_m, 1e-6) for w in geom.walls)
    win_area = 0.0
    non_empty = 0
    for wall in geom.walls:
        if wall.openings:
            non_empty += 1
        wv, wa = _wall_physics(wall)
        violations.extend(wv)
        win_area += wa
    ratio = win_area / max(total_area, 1e-6)
    if ratio < MIN_GLAZING_RATIO or ratio > MAX_GLAZING_RATIO:
        violations.append("glazing_ratio")
    if non_empty == 0:
        violations.append("all_walls_empty")
    return {"ok": not violations, "violations": violations, "glazing_ratio": round(ratio, 4)}


def trust_distance(candidate: FacadeGeom, base: FacadeGeom) -> float:
    """Нормализованное расстояние от кандидата до базового фасада для trust region."""
    base_map = {(w.index, o.opening_id): o for w in base.walls for o in w.openings}
    cand_map = {(w.index, o.opening_id): o for w in candidate.walls for o in w.openings}
    shared = sorted(set(base_map) & set(cand_map))
    if not base_map:
        return 0.0
    deltas: list[float] = []
    for key in shared:
        a, b = base_map[key], cand_map[key]
        d = (
            abs(a.x_m - b.x_m) + abs(a.y_m - b.y_m) + abs(a.w_m - b.w_m) + abs(a.h_m - b.h_m)
        ) / 2.0
        deltas.append(d)
    missing = len(set(base_map) - set(cand_map)) + len(set(cand_map) - set(base_map))
    total = sum(deltas) + missing * 1.0
    dist = total / len(base_map)
    return round(dist if math.isfinite(dist) else 99.0, 5)
