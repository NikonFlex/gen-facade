"""Оракул сертификатов, бесмутационный скоринг S_j и стратегии запросов."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from itertools import pairwise

import numpy

from tools.urgent0.geometry import IndexState, RayIndex, lights_map, point_in_polygon_exact
from tools.urgent0.schema import (
    Certificate,
    CertScope,
    CertStatus,
    EvalMode,
    FacadeCandidate,
    PolicyKind,
    PolygonMM,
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


def cert_undecided_count(cert: Certificate) -> int:
    """Единственный источник числа нерешённых целей D(B) сертификата."""
    if cert.mode is EvalMode.FEASIBILITY_POOL:
        return 1 if cert.status is CertStatus.UNDECIDED_NEEDS_QUERY else 0
    return sum(1 for _, st in cert.candidate_statuses if st is CertStatus.UNDECIDED_NEEDS_QUERY)


def _overall_candidates(statuses: list[CertStatus]) -> CertStatus:
    if any(item is CertStatus.UNDECIDED_NEEDS_QUERY for item in statuses):
        return CertStatus.UNDECIDED_NEEDS_QUERY
    if any(item is CertStatus.CERTIFIED_INVALID for item in statuses):
        return CertStatus.CERTIFIED_INVALID
    return CertStatus.CERTIFIED_VALID


def _classify_candidates(
    index: RayIndex,
    lit_lo: dict[tuple[str, str], int],
    lit_hi: dict[tuple[str, str], int],
) -> tuple[list[tuple[str, CertStatus]], str | None]:
    statuses: list[tuple[str, CertStatus]] = []
    witness: str | None = None
    for cand in sorted(index.scene.candidates, key=lambda item: item.candidate_id):
        cid = cand.candidate_id
        lo_ok = _cand_feasible(cand.fixed_ok, cand.room_thresholds_ulx, lit_lo, cid)
        hi_ok = _cand_feasible(cand.fixed_ok, cand.room_thresholds_ulx, lit_hi, cid)
        statuses.append((cid, _pair_status(lo_ok, hi_ok)))
        if hi_ok and witness is None:
            witness = cid
    return statuses, witness


def classify(index: RayIndex, state: IndexState, mode: EvalMode) -> Certificate:
    """Детерминированная классификация сертификата в текущей коробке."""
    if state.scene_hash != index.scene_hash:
        raise UrgentRefusal(RefusalCode.INDEX_STALE, "state hash does not match index")
    lit_lo, lit_hi = lights_map(state.room_light_lo), lights_map(state.room_light_hi)
    statuses, witness = _classify_candidates(index, lit_lo, lit_hi)
    if mode is EvalMode.FEASIBILITY_POOL:
        pool_lo = any(item is not CertStatus.CERTIFIED_INVALID for _, item in statuses)
        overall, scope = _pair_status(pool_lo, witness is not None), CertScope.FIXED_POOL
    else:
        overall = _overall_candidates([item for _, item in statuses])
        scope, witness = CertScope.FIXED_CANDIDATE, None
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


@dataclass(frozen=True)
class _EvalSnapshot:
    lit_lo: dict[tuple[str, str], int]
    lit_hi: dict[tuple[str, str], int]
    mode: EvalMode


@dataclass(frozen=True)
class _DeltaPair:
    low: dict[tuple[str, str], int]
    high: dict[tuple[str, str], int]


def _eval_cand(
    cand: FacadeCandidate,
    snap: _EvalSnapshot,
    deltas: _DeltaPair,
) -> tuple[bool, bool, int]:
    cid = cand.candidate_id
    lo_ok = cand.fixed_ok and all(
        snap.lit_lo[(cid, r)] + deltas.low.get((cid, r), 0) >= thr
        for r, thr in cand.room_thresholds_ulx
    )
    hi_ok = cand.fixed_ok and all(
        snap.lit_hi[(cid, r)] + deltas.high.get((cid, r), 0) >= thr
        for r, thr in cand.room_thresholds_ulx
    )
    span = (
        sum(
            (snap.lit_lo[(cid, r)] + deltas.low.get((cid, r), 0))
            - (snap.lit_hi[(cid, r)] + deltas.high.get((cid, r), 0))
            for r, _ in cand.room_thresholds_ulx
        )
        if lo_ok and not hi_ok
        else 0
    )
    return lo_ok, hi_ok, span


def _eval_with_deltas(index: RayIndex, snap: _EvalSnapshot, deltas: _DeltaPair) -> tuple[int, int]:
    undecided = width = 0
    has_lo = has_hi = False
    for cand in index.scene.candidates:
        lo_ok, hi_ok, span = _eval_cand(cand, snap, deltas)
        has_lo = has_lo or lo_ok
        has_hi = has_hi or hi_ok
        if lo_ok and not hi_ok:
            undecided += 1
            width += span
    if snap.mode is EvalMode.FEASIBILITY_POOL:
        pool_u = 1 if (has_lo and not has_hi) else 0
        return pool_u, (width if pool_u else 0)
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
    lo_mm, hi_mm = {nid: (lo, hi) for nid, lo, hi in state.bounds}[neighbor_id]
    mass = hi_mm - lo_mm + 1
    blk_lo, blk_hi = dict(state.blocker_lo), dict(state.blocker_hi)
    snap = _EvalSnapshot(lights_map(state.room_light_lo), lights_map(state.room_light_hi), mode)
    base_d, base_w = _eval_with_deltas(index, snap, _DeltaPair({}, {}))
    groups = _threshold_groups(index, neighbor_id, lo_mm, hi_mm)
    deltas = _DeltaPair({}, _seed_delta_u(index, groups, blk_hi))
    prev_s, sum_d, sum_w = lo_mm, 0, 0
    for thresh, rids in groups:
        cur_d, cur_w = _eval_with_deltas(index, snap, deltas)
        sum_d += (thresh - prev_s) * cur_d
        sum_w += (thresh - prev_s) * cur_w
        _advance_group_deltas(index, rids, (blk_lo, blk_hi), (deltas.low, deltas.high))
        prev_s = thresh
    cur_d, cur_w = _eval_with_deltas(index, snap, deltas)
    tail = hi_mm + 1 - prev_s
    return base_d * mass - (sum_d + tail * cur_d), base_w * mass - (sum_w + tail * cur_w), mass


def _orient(a: tuple[int, int], b: tuple[int, int], c: tuple[int, int]) -> int:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _segments_intersect(
    s1: tuple[tuple[int, int], tuple[int, int]],
    s2: tuple[tuple[int, int], tuple[int, int]],
) -> bool:
    a, b = s1
    c, d = s2
    o1, o2 = _orient(a, b, c), _orient(a, b, d)
    o3, o4 = _orient(c, d, a), _orient(c, d, b)
    if (o1 > 0) != (o2 > 0) and (o3 > 0) != (o4 > 0):
        return True
    return o1 == o2 == o3 == o4 == 0 and (
        max(min(a[0], b[0]), min(c[0], d[0])) <= min(max(a[0], b[0]), max(c[0], d[0]))
        and max(min(a[1], b[1]), min(c[1], d[1])) <= min(max(a[1], b[1]), max(c[1], d[1]))
    )


def _dist_sq_point_segment(
    pt: tuple[int, int],
    seg_a: tuple[int, int],
    seg_b: tuple[int, int],
) -> float:
    px, py = pt
    ax, ay = seg_a
    dx, dy = seg_b[0] - ax, seg_b[1] - ay
    denom = dx * dx + dy * dy
    if denom == 0:
        return float((px - ax) ** 2 + (py - ay) ** 2)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / denom))
    return (px - (ax + t * dx)) ** 2 + (py - (ay + t * dy)) ** 2


def _poly_dist_sq(poly: PolygonMM, seg_a: tuple[int, int], seg_b: tuple[int, int]) -> float:
    if point_in_polygon_exact(Fraction(seg_a[0], 2), Fraction(seg_a[1], 2), poly):
        return 0.0
    if point_in_polygon_exact(Fraction(seg_b[0], 2), Fraction(seg_b[1], 2), poly):
        return 0.0
    best = float("inf")
    for ring in (poly.outer, *poly.holes):
        pts = [(p.x_mm * 2, p.y_mm * 2) for p in ring]
        for a, b in pairwise(pts):
            if _segments_intersect((a, b), (seg_a, seg_b)):
                return 0.0
            best = min(
                best,
                _dist_sq_point_segment(a, seg_a, seg_b),
                _dist_sq_point_segment(seg_a, a, b),
                _dist_sq_point_segment(seg_b, a, b),
            )
    return best


def _neighbor_dist_sq(index: RayIndex, neighbor_id: str) -> float:
    site = index.scene.site
    seg_a, seg_b = site.facade_segment_half_mm or (site.anchor_half_mm, site.anchor_half_mm)
    nbr = next(item for item in index.scene.neighbors if item.neighbor_id == neighbor_id)
    return min(_poly_dist_sq(poly, seg_a, seg_b) for poly in nbr.polygons)


def _shadow_area_score(index: RayIndex, state: IndexState, nid: str) -> int:
    lo_mm, hi_mm = {item_id: (lo, hi) for item_id, lo, hi in state.bounds}[nid]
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
        if (g_val * best_m, h_val * best_m) > (best_g * m_val, best_h * m_val):
            best_id, best_g, best_h, best_m = nid, g_val, h_val, m_val
    return best_id


def _unknown_ids(state: IndexState) -> list[str]:
    unknown = sorted(nid for nid, lo, hi in state.bounds if lo < hi)
    if not unknown:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "no unknown neighbors left")
    return unknown


def choose_next_ordered(
    index: RayIndex,
    state: IndexState,
    order: tuple[str, ...],
) -> str:
    """Выбирает первый неизвестный ID из переданного порядка (RANDOM)."""
    bounds = {nid: (lo, hi) for nid, lo, hi in state.bounds}
    for nid in order:
        if nid in bounds and bounds[nid][0] < bounds[nid][1]:
            return nid
    raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "no unknown neighbors left")


def choose_next(
    index: RayIndex,
    state: IndexState,
    policy: PolicyKind,
    mode: EvalMode,
) -> str:
    """Выбирает следующий неизвестный ID соседа согласно политике."""
    unknown = _unknown_ids(state)
    bounds = {nid: (lo, hi) for nid, lo, hi in state.bounds}
    if policy is PolicyKind.ACTIVE_HEIGHT_QUERY:
        return _pick_active(index, state, unknown, mode)
    if policy in (PolicyKind.FULL_ORACLE_QUERY, PolicyKind.RANDOM):
        return unknown[0]
    if policy is PolicyKind.NEAREST_NEIGHBOR:
        return min(unknown, key=lambda nid: (_neighbor_dist_sq(index, nid), nid))
    if policy is PolicyKind.MAX_HEIGHT_UNCERTAINTY:
        return min(unknown, key=lambda nid: (-(bounds[nid][1] - bounds[nid][0]), nid))
    if policy is PolicyKind.MAX_SHADOW_AREA:
        return min(unknown, key=lambda nid: (-_shadow_area_score(index, state, nid), nid))
    raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, f"unknown policy {policy}")


def random_permutation_ids(ids: tuple[str, ...], seed: int) -> tuple[str, ...]:
    """Детерминированная перестановка ID через PCG64."""
    ordered = sorted(ids)
    rng = numpy.random.Generator(numpy.random.PCG64(seed))
    return tuple(ordered[int(idx)] for idx in rng.permutation(len(ordered)))
