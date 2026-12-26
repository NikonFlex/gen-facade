"""Оракул сертификатов, бесмутационный скоринг S_j и стратегии запросов."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise

import numpy

from tools.urgent0.geometry import IndexState, RayIndex, lights_map
from tools.urgent0.schema import (
    Certificate,
    CertScope,
    CertStatus,
    EvalMode,
    PolicyKind,
    RefusalCode,
    UrgentRefusal,
    compute_state_digest,
)


def _cand_feasible(
    cand_ok: bool,
    thresholds: tuple[tuple[str, int], ...],
    lights: dict[tuple[str, str], int],
    cid: str,
) -> bool:
    return cand_ok and all(lights[(cid, rid)] >= thr for rid, thr in thresholds)


def _pair_status(at_lo: bool, at_hi: bool) -> CertStatus:
    if at_hi and not at_lo:
        raise UrgentRefusal(RefusalCode.MONOTONICITY_BROKEN, "hi feasible while lo infeasible")
    if at_hi:
        return CertStatus.CERTIFIED_VALID
    if not at_lo:
        return CertStatus.CERTIFIED_INVALID
    return CertStatus.UNDECIDED_NEEDS_QUERY


def classify(index: RayIndex, state: IndexState, mode: EvalMode) -> Certificate:
    """Детерминированная классификация сертификата в текущей коробке."""
    if state.scene_hash != index.scene_hash:
        raise UrgentRefusal(RefusalCode.INDEX_STALE, "state hash does not match index")
    lit_lo = lights_map(state.room_light_lo)
    lit_hi = lights_map(state.room_light_hi)
    statuses: list[tuple[str, CertStatus]] = []
    witness: str | None = None
    for cand in sorted(index.scene.candidates, key=lambda item: item.candidate_id):
        cid = cand.candidate_id
        lo_ok = _cand_feasible(cand.fixed_ok, cand.room_thresholds_ulx, lit_lo, cid)
        hi_ok = _cand_feasible(cand.fixed_ok, cand.room_thresholds_ulx, lit_hi, cid)
        status = _pair_status(lo_ok, hi_ok)
        statuses.append((cid, status))
        if hi_ok and witness is None:
            witness = cid
    pool_lo = any(item is not CertStatus.CERTIFIED_INVALID for _, item in statuses)
    pool_hi = witness is not None
    if mode is EvalMode.FEASIBILITY_POOL:
        overall = _pair_status(pool_lo, pool_hi)
        scope = CertScope.FIXED_POOL
    else:
        overall = _overall_candidates([item for _, item in statuses])
        scope = CertScope.FIXED_CANDIDATE
        witness = None
    pairs = tuple((c, r, lit_hi[(c, r)], lit_lo[(c, r)]) for c, r in index.room_keys)
    return Certificate(
        mode=mode,
        scope=scope,
        status=overall,
        scene_hash=index.scene_hash,
        pool_hash=index.pool_hash,
        state_digest=compute_state_digest(index.scene_hash, state.bounds),
        candidate_statuses=tuple(statuses),
        witness_id=witness,
        room_lights_lo_hi=pairs,
    )


def _overall_candidates(statuses: list[CertStatus]) -> CertStatus:
    if any(item is CertStatus.CERTIFIED_INVALID for item in statuses):
        return CertStatus.CERTIFIED_INVALID
    if any(item is CertStatus.UNDECIDED_NEEDS_QUERY for item in statuses):
        return CertStatus.UNDECIDED_NEEDS_QUERY
    return CertStatus.CERTIFIED_VALID


@dataclass(frozen=True)
class _EvalSnapshot:
    lit_lo: dict[tuple[str, str], int]
    lit_hi: dict[tuple[str, str], int]
    mode: EvalMode


def _eval_with_deltas(
    index: RayIndex,
    snap: _EvalSnapshot,
    delta_l: dict[tuple[str, str], int],
    delta_u: dict[tuple[str, str], int],
) -> tuple[int, int]:
    undecided = 0
    width = 0
    has_valid_hi = False
    has_valid_lo = False
    for cand in index.scene.candidates:
        cid = cand.candidate_id
        lo_ok = cand.fixed_ok and all(
            snap.lit_lo[(cid, r)] + delta_l.get((cid, r), 0) >= thr
            for r, thr in cand.room_thresholds_ulx
        )
        hi_ok = cand.fixed_ok and all(
            snap.lit_hi[(cid, r)] + delta_u.get((cid, r), 0) >= thr
            for r, thr in cand.room_thresholds_ulx
        )
        has_valid_lo = has_valid_lo or lo_ok
        has_valid_hi = has_valid_hi or hi_ok
        if lo_ok and not hi_ok:
            undecided += 1
            width += sum(
                (snap.lit_lo[(cid, r)] + delta_l.get((cid, r), 0))
                - (snap.lit_hi[(cid, r)] + delta_u.get((cid, r), 0))
                for r, _ in cand.room_thresholds_ulx
            )
    if snap.mode is EvalMode.FEASIBILITY_POOL:
        pool_undec = 1 if (has_valid_lo and not has_valid_hi) else 0
        return pool_undec, (width if pool_undec else 0)
    return undecided, width


def _threshold_groups(
    index: RayIndex,
    nid: str,
    lo_mm: int,
    hi_mm: int,
) -> list[tuple[int, list[str]]]:
    grouped: dict[int, list[str]] = defaultdict(list)
    for thresh, rid in index.postings[nid]:
        if lo_mm < thresh <= hi_mm:
            grouped[thresh].append(rid)
    return sorted(grouped.items())


def _seed_delta_u(
    index: RayIndex,
    groups: list[tuple[int, list[str]]],
    blk_hi: dict[str, int],
) -> dict[tuple[str, str], int]:
    delta_u: dict[tuple[str, str], int] = {}
    for _, rids in groups:
        for rid in rids:
            if blk_hi[rid] == 1:
                ray = index.ray_map[rid]
                key = (ray.candidate_id, ray.room_id)
                delta_u[key] = delta_u.get(key, 0) + ray.weight_ulx
    return delta_u


def _advance_group_deltas(
    index: RayIndex,
    rids: list[str],
    blockers: tuple[dict[str, int], dict[str, int]],
    deltas: tuple[dict[tuple[str, str], int], dict[tuple[str, str], int]],
) -> None:
    blk_lo, blk_hi = blockers
    delta_l, delta_u = deltas
    for rid in rids:
        ray = index.ray_map[rid]
        key = (ray.candidate_id, ray.room_id)
        if blk_lo[rid] == 0:
            delta_l[key] = delta_l.get(key, 0) - ray.weight_ulx
        if blk_hi[rid] == 1:
            delta_u[key] = delta_u.get(key, 0) - ray.weight_ulx


def score_neighbor_exact(
    index: RayIndex,
    state: IndexState,
    neighbor_id: str,
    mode: EvalMode,
) -> tuple[int, int, int]:
    """Точный бесмутационный скоринг (num_G, num_H, M) по разбиению S_j."""
    bounds = {nid: (lo, hi) for nid, lo, hi in state.bounds}
    lo_mm, hi_mm = bounds[neighbor_id]
    mass = hi_mm - lo_mm + 1
    blk_lo, blk_hi = dict(state.blocker_lo), dict(state.blocker_hi)
    snap = _EvalSnapshot(lights_map(state.room_light_lo), lights_map(state.room_light_hi), mode)
    base_d, base_w = _eval_with_deltas(index, snap, {}, {})
    groups = _threshold_groups(index, neighbor_id, lo_mm, hi_mm)
    delta_l: dict[tuple[str, str], int] = {}
    delta_u = _seed_delta_u(index, groups, blk_hi)
    prev_s, sum_d, sum_w = lo_mm, 0, 0
    for thresh, rids in groups:
        cur_d, cur_w = _eval_with_deltas(index, snap, delta_l, delta_u)
        sum_d += (thresh - prev_s) * cur_d
        sum_w += (thresh - prev_s) * cur_w
        _advance_group_deltas(index, rids, (blk_lo, blk_hi), (delta_l, delta_u))
        prev_s = thresh
    cur_d, cur_w = _eval_with_deltas(index, snap, delta_l, delta_u)
    tail = hi_mm + 1 - prev_s
    return base_d * mass - (sum_d + tail * cur_d), base_w * mass - (sum_w + tail * cur_w), mass


def _dist_sq_point_segment(
    pt: tuple[int, int],
    seg_a: tuple[int, int],
    seg_b: tuple[int, int],
) -> float:
    px, py = pt
    ax, ay = seg_a
    bx, by = seg_b
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom == 0:
        return float((px - ax) ** 2 + (py - ay) ** 2)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    cx, cy = ax + t * dx, ay + t * dy
    return (px - cx) ** 2 + (py - cy) ** 2


def _neighbor_dist_sq(index: RayIndex, neighbor_id: str) -> float:
    site = index.scene.site
    if site.facade_segment_half_mm is None:
        seg_a = site.anchor_half_mm
        seg_b = site.anchor_half_mm
    else:
        seg_a, seg_b = site.facade_segment_half_mm
    nbr = next(item for item in index.scene.neighbors if item.neighbor_id == neighbor_id)
    best = float("inf")
    for poly in nbr.polygons:
        ring = [(p.x_mm * 2, p.y_mm * 2) for p in poly.outer]
        for a, b in pairwise(ring):
            best = min(best, _dist_sq_point_segment(a, seg_a, seg_b))
            best = min(best, _dist_sq_point_segment(seg_a, a, b))
            best = min(best, _dist_sq_point_segment(seg_b, a, b))
    return best


def _shadow_area_score(index: RayIndex, state: IndexState, nid: str) -> int:
    bounds = {item_id: (lo, hi) for item_id, lo, hi in state.bounds}
    lo_mm, hi_mm = bounds[nid]
    blk_lo = dict(state.blocker_lo)
    seen_rays: set[str] = set()
    total = 0
    for thresh, rid in index.postings[nid]:
        if lo_mm < thresh <= hi_mm and blk_lo[rid] == 0 and rid not in seen_rays:
            seen_rays.add(rid)
            total += index.ray_map[rid].area_mm2
    return total


def _pick_active(index: RayIndex, state: IndexState, unknown: list[str], mode: EvalMode) -> str:
    best_id = unknown[0]
    best_g, best_h, best_m = score_neighbor_exact(index, state, best_id, mode)
    for nid in unknown[1:]:
        g_val, h_val, m_val = score_neighbor_exact(index, state, nid, mode)
        lhs = (g_val * best_m, h_val * best_m)
        rhs = (best_g * m_val, best_h * m_val)
        if lhs > rhs:
            best_id, best_g, best_h, best_m = nid, g_val, h_val, m_val
    return best_id


def choose_next(
    index: RayIndex,
    state: IndexState,
    policy: PolicyKind,
    mode: EvalMode,
    order: tuple[str, ...] | None = None,
) -> str:
    """Выбирает следующий неизвестный ID соседа согласно политике."""
    bounds = {nid: (lo, hi) for nid, lo, hi in state.bounds}
    unknown = sorted(nid for nid, (lo, hi) in bounds.items() if lo < hi)
    if not unknown:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "no unknown neighbors left")
    if policy is PolicyKind.ACTIVE_HEIGHT_QUERY:
        return _pick_active(index, state, unknown, mode)
    if policy is PolicyKind.FULL_ORACLE_QUERY:
        return unknown[0]
    if policy is PolicyKind.RANDOM:
        ordered = order if order is not None else tuple(unknown)
        return next(nid for nid in ordered if nid in bounds and bounds[nid][0] < bounds[nid][1])
    if policy is PolicyKind.NEAREST_NEIGHBOR:
        return min(unknown, key=lambda nid: (_neighbor_dist_sq(index, nid), nid))
    if policy is PolicyKind.MAX_HEIGHT_UNCERTAINTY:
        return min(unknown, key=lambda nid: (-(bounds[nid][1] - bounds[nid][0]), nid))
    return min(unknown, key=lambda nid: (-_shadow_area_score(index, state, nid), nid))


def random_permutation_ids(ids: tuple[str, ...], seed: int) -> tuple[str, ...]:
    """Детерминированная перестановка ID через PCG64."""
    ordered = sorted(ids)
    rng = numpy.random.Generator(numpy.random.PCG64(seed))
    indices = rng.permutation(len(ordered))
    return tuple(ordered[int(idx)] for idx in indices)
