"""Раннер испытаний URGENT-0, независимый судья, Go/No-Go и детерминированные отчёты."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from fractions import Fraction
from itertools import pairwise
from pathlib import Path

from tools.urgent0.geometry import (
    IndexState,
    build_index,
    init_state,
    point_in_polygon_exact,
    update_neighbor_bound,
)
from tools.urgent0.query import (
    cert_undecided_count,
    choose_next,
    choose_next_ordered,
    classify,
    random_permutation_ids,
)
from tools.urgent0.schema import (
    CITY_ORDER,
    AuditVerdict,
    Certificate,
    CertStatus,
    DiskSpec,
    EvalMode,
    FacadeCandidate,
    NeighborInterval,
    PointMM,
    PolicyKind,
    PolygonMM,
    RaySpec,
    RefusalCode,
    RunPhase,
    TrialSpec,
    TruthTable,
    UrgentRefusal,
    UrgentScene,
    load_protocol,
    require_int,
    validate_truth,
)
from tools.urgent0.snapshot import CityAuditMetrics

_EXPECTED_CITIES = frozenset(CITY_ORDER)
_STOP_ON_DECIDED: dict[PolicyKind, bool] = {
    PolicyKind.ACTIVE_HEIGHT_QUERY: True,
    PolicyKind.RANDOM: True,
    PolicyKind.NEAREST_NEIGHBOR: True,
    PolicyKind.MAX_HEIGHT_UNCERTAINTY: True,
    PolicyKind.MAX_SHADOW_AREA: True,
    PolicyKind.FULL_ORACLE_QUERY: False,
}


def _cutoff_utc() -> datetime:
    return _parse_utc(load_protocol().cutoff_utc)


def _in_disk(
    origin: tuple[Fraction, Fraction],
    vec: tuple[Fraction, Fraction],
    disk: DiskSpec,
    t_val: Fraction,
) -> bool:
    ax, ay = Fraction(disk.anchor_half_mm[0], 2), Fraction(disk.anchor_half_mm[1], 2)
    dx = origin[0] + t_val * vec[0] - ax
    dy = origin[1] + t_val * vec[1] - ay
    return dx * dx + dy * dy <= disk.radius_mm * disk.radius_mm


def _seg_hit_params(
    origin: tuple[Fraction, Fraction],
    vec: tuple[Fraction, Fraction],
    seg: tuple[PointMM, PointMM],
    t_bounds: tuple[Fraction, Fraction | None],
) -> list[Fraction]:
    ox, oy = origin
    vx, vy = vec
    a, b = seg
    dx, dy = Fraction(b.x_mm - a.x_mm), Fraction(b.y_mm - a.y_mm)
    denom = vx * dy - vy * dx
    if denom == 0:
        return []
    t_val = ((a.x_mm - ox) * dy - (a.y_mm - oy) * dx) / denom
    u_val = ((a.x_mm - ox) * vy - (a.y_mm - oy) * vx) / denom
    t_lo, t_hi = t_bounds
    if u_val < 0 or u_val > 1 or t_val < t_lo:
        return []
    if t_hi is not None and t_val > t_hi:
        return []
    return [t_val]


def _direct_z_interval(
    ray: RaySpec, base_mm: int, height_mm: int
) -> tuple[Fraction, Fraction | None] | None:
    vz = ray.direction_mm[2]
    top_mm = base_mm + height_mm
    if vz == 0:
        return (Fraction(0), None) if base_mm <= ray.origin_z_mm <= top_mm else None
    t_lo = max(Fraction(0), Fraction(base_mm - ray.origin_z_mm, vz))
    t_hi = Fraction(top_mm - ray.origin_z_mm, vz)
    return (t_lo, t_hi) if t_lo <= t_hi else None


def direct_ray_hits_poly(
    ray: RaySpec,
    poly: PolygonMM,
    z_range: tuple[int, int],
    disk: DiskSpec,
) -> bool:
    """Независимое пересечение конечного участка луча с вертикальной призмой."""
    t_bounds = _direct_z_interval(ray, z_range[0], z_range[1])
    if t_bounds is None:
        return False
    origin = (Fraction(ray.origin_half_mm[0], 2), Fraction(ray.origin_half_mm[1], 2))
    vx, vy, _ = ray.direction_mm
    if vx == 0 and vy == 0:
        return point_in_polygon_exact(origin[0], origin[1], poly)
    vec = (Fraction(vx), Fraction(vy))
    t_lo, t_hi = t_bounds
    pts: set[Fraction] = {t_lo} | ({t_hi} if t_hi is not None else set())
    for ring in (poly.outer, *poly.holes):
        for seg in pairwise(ring):
            pts.update(_seg_hit_params(origin, vec, seg, t_bounds))
    ordered = sorted(pts)
    probes = ordered + [(a + b) / 2 for a, b in pairwise(ordered)]
    return any(
        _in_disk(origin, vec, disk, t_val)
        and point_in_polygon_exact(origin[0] + t_val * vec[0], origin[1] + t_val * vec[1], poly)
        for t_val in probes
    )


def direct_ray_blocked(
    ray: RaySpec,
    nbr: NeighborInterval,
    height_mm: int,
    disk: DiskSpec,
) -> bool:
    """Независимая проверка блокировки луча одним соседом при заданной высоте."""
    return any(
        direct_ray_hits_poly(ray, poly, (nbr.base_mm, height_mm), disk) for poly in nbr.polygons
    )


def _direct_cand_ok(
    scene: UrgentScene,
    truth_map: dict[str, int],
    cand: FacadeCandidate,
) -> bool:
    if not cand.fixed_ok:
        return False
    disk = DiskSpec(scene.site.anchor_half_mm, scene.site.radius_mm)
    for room_id, thresh in cand.room_thresholds_ulx:
        lit = sum(
            ray.weight_ulx
            for ray in scene.rays
            if ray.candidate_id == cand.candidate_id
            and ray.room_id == room_id
            and not any(
                direct_ray_blocked(ray, nbr, truth_map[nbr.neighbor_id], disk)
                for nbr in scene.neighbors
            )
        )
        if lit < thresh:
            return False
    return True


def _judge_certificate(
    cert: Certificate,
    direct_map: dict[str, bool],
    mode: EvalMode,
) -> tuple[int, int]:
    if mode is EvalMode.FEASIBILITY_POOL:
        overall_ok = any(direct_map.values())
        fv = 1 if (cert.status is CertStatus.CERTIFIED_VALID and not overall_ok) else 0
        fi = 1 if (cert.status is CertStatus.CERTIFIED_INVALID and overall_ok) else 0
        return fv, fi
    fv = fi = 0
    for cid, status in cert.candidate_statuses:
        truth_ok = direct_map[cid]
        fv += int(status is CertStatus.CERTIFIED_VALID and not truth_ok)
        fi += int(status is CertStatus.CERTIFIED_INVALID and truth_ok)
    return fv, fi


@dataclass(frozen=True)
class TrialStep:
    step_idx: int
    neighbor_id: str
    revealed_mm: int
    status: CertStatus
    false_valid: bool
    false_invalid: bool


@dataclass(frozen=True)
class TrialResult:
    scene_id: str
    pool_hash: str
    scene_hash: str
    mode: EvalMode
    policy: PolicyKind
    seed: int | None
    budget: int
    neighbor_count: int
    d0: int
    queries_used: int
    q_correct: int | None
    final_status: CertStatus
    undecided_final: int
    false_valid_total: int
    false_invalid_total: int
    steps: tuple[TrialStep, ...]


@dataclass(frozen=True)
class _TrialLoopState:
    cert: Certificate
    queries_used: int
    q_correct: int | None
    fv_total: int
    fi_total: int
    steps: tuple[TrialStep, ...]


def _run_step(
    ctx: tuple,
    loop: _TrialLoopState,
    order: tuple[str, ...] | None,
) -> tuple[_TrialLoopState, IndexState]:
    index, state, truth_map, direct_map, spec = ctx
    nid = (
        choose_next_ordered(index, state, order)
        if spec.policy is PolicyKind.RANDOM and order is not None
        else choose_next(index, state, spec.policy, spec.mode)
    )
    revealed = truth_map[nid]
    next_state = update_neighbor_bound(index, state, nid, (revealed, revealed))
    cert = classify(index, next_state, spec.mode)
    q_used = loop.queries_used + 1
    fv, fi = _judge_certificate(cert, direct_map, spec.mode)
    fv_tot, fi_tot = loop.fv_total + fv, loop.fi_total + fi
    done = cert_undecided_count(cert) == 0 and fv_tot == 0 and fi_tot == 0
    q_ok = q_used if (loop.q_correct is None and done) else loop.q_correct
    step = TrialStep(q_used, nid, revealed, cert.status, fv > 0, fi > 0)
    return _TrialLoopState(cert, q_used, q_ok, fv_tot, fi_tot, (*loop.steps, step)), next_state


def _trial_result(
    scene: UrgentScene,
    spec: TrialSpec,
    d0: int,
    loop: _TrialLoopState,
) -> TrialResult:
    return TrialResult(
        scene.scene_id,
        scene.pool_hash(),
        scene.scene_hash(),
        spec.mode,
        spec.policy,
        spec.seed,
        spec.budget,
        len(scene.neighbors),
        d0,
        loop.queries_used,
        loop.q_correct,
        loop.cert.status,
        cert_undecided_count(loop.cert),
        loop.fv_total,
        loop.fi_total,
        loop.steps,
    )


def run_trial(scene: UrgentScene, truth: TruthTable, spec: TrialSpec) -> TrialResult:
    """Прогоняет политику на сцене с изоляцией истины и независимым судьёй."""
    truth_map = validate_truth(scene, truth)
    direct_map = {c.candidate_id: _direct_cand_ok(scene, truth_map, c) for c in scene.candidates}
    index = build_index(scene)
    state = init_state(index)
    cert = classify(index, state, spec.mode)
    fv0, fi0 = _judge_certificate(cert, direct_map, spec.mode)
    d0 = cert_undecided_count(cert)
    loop = _TrialLoopState(
        cert,
        0,
        0 if (d0 == 0 and fv0 == 0 and fi0 == 0) else None,
        fv0,
        fi0,
        (),
    )
    order = (
        random_permutation_ids(tuple(n.neighbor_id for n in scene.neighbors), spec.seed or 0)
        if spec.policy is PolicyKind.RANDOM
        else None
    )
    limit = min(spec.budget, sum(1 for n in scene.neighbors if n.lo_mm < n.hi_mm))
    while loop.queries_used < limit:
        if _STOP_ON_DECIDED[spec.policy] and cert_undecided_count(loop.cert) == 0:
            break
        loop, state = _run_step((index, state, truth_map, direct_map, spec), loop, order)
    return _trial_result(scene, spec, d0, loop)


_CONFIRMED_PHYSICS = frozenset({"lume2-ray-v1"})


@dataclass(frozen=True)
class AuditGateInput:
    cities: tuple[CityAuditMetrics, ...]
    as_of_utc: str
    has_attribution: bool = False
    has_digests: bool = False
    has_pagination_check: bool = False
    has_geo_check: bool = False
    has_all_truth_complete: bool = False
    all_six_policies_run: bool = False
    has_both_signs: bool = False
    false_valid_total: int = 0
    false_invalid_total: int = 0
    unresolved_at_full_budget: int = 0
    is_reproducible: bool = False
    is_exploratory: bool = False
    kind: AuditVerdict | None = None
    trials_count: int | None = None
    run_phase: RunPhase = RunPhase.SUCCEEDED
    failed_cities: tuple[str, ...] = ()
    physics_version: str | None = None


@dataclass(frozen=True)
class AuditDecision:
    verdict: AuditVerdict
    data_gate_passed: bool
    experiment_gate_passed: bool
    reasons: tuple[str, ...]


def _parse_utc(raw: str) -> datetime:
    normalized = raw.removesuffix("Z") + "+00:00" if raw.endswith("Z") else raw
    return datetime.fromisoformat(normalized).astimezone(UTC)


def _validate_city_invariants(item: CityAuditMetrics) -> None:
    checks = (
        item.unique_neighbors_with_height <= item.unique_neighbors_total,
        item.unique_neighbors_with_height <= item.pair_with_height,
        item.pair_with_height <= item.pair_total,
        item.unique_neighbors_total <= item.pair_total,
        item.positions_complete_40m <= item.positions_total,
        item.positions_with_dtm3 <= item.positions_total,
        item.hosts_complete <= item.positions_complete_40m,
        item.tiles_with_complete_hosts <= item.tile_count,
        item.undecided_hosts <= item.hosts_complete,
    )
    if not all(checks):
        raise UrgentRefusal(
            RefusalCode.SCHEMA_INVALID, f"inconsistent metrics for {item.city.value}"
        )


def _city_data_reasons(item: CityAuditMetrics) -> list[str]:
    _validate_city_invariants(item)
    gates = load_protocol().gates
    cov_n, cov_d = gates.min_unique_coverage_num, gates.min_unique_coverage_den
    dtm_n, dtm_d = gates.min_dtm_coverage_num, gates.min_dtm_coverage_den
    tag, reasons = item.city.value, []
    if item.unique_neighbors_total <= 0:
        reasons.append(f"{tag}_zero_unique_neighbors")
    elif cov_d * item.unique_neighbors_with_height < cov_n * item.unique_neighbors_total:
        reasons.append(f"{tag}_unique_coverage_below_95pct")
    if item.positions_total <= 0 or dtm_d * item.positions_with_dtm3 < dtm_n * item.positions_total:
        reasons.append(f"{tag}_dtm_coverage_below_95pct")
    if item.hosts_complete < gates.min_complete_hosts_per_city:
        reasons.append(f"{tag}_insufficient_hosts")
    if item.tiles_with_complete_hosts < gates.min_complete_tiles_per_city:
        reasons.append(f"{tag}_insufficient_tiles")
    if item.overlap_scenes < gates.min_overlap_scenes_per_city:
        reasons.append(f"{tag}_no_overlap_scene")
    return reasons


def _data_gate_reasons(gate: AuditGateInput) -> list[str]:
    reasons: list[str] = []
    if _parse_utc(gate.as_of_utc) >= _cutoff_utc():
        reasons.append("past_cutoff_2027_01_01")
    if gate.run_phase is not RunPhase.SUCCEEDED:
        reasons.append("run_phase_not_succeeded")
    if gate.failed_cities:
        reasons.append("failed_cities_present")
    city_ids = [item.city for item in gate.cities]
    if len(city_ids) != len(CITY_ORDER) or set(city_ids) != _EXPECTED_CITIES:
        reasons.append("expected_three_distinct_cities")
    flags = (
        (gate.has_attribution, "missing_attribution"),
        (gate.has_digests, "missing_digests"),
        (gate.has_pagination_check, "missing_pagination_check"),
        (gate.has_geo_check, "missing_geo_check"),
        (gate.has_all_truth_complete, "incomplete_truth"),
    )
    reasons.extend(label for flag, label in flags if not flag)
    for item in gate.cities:
        reasons.extend(_city_data_reasons(item))
    return reasons


def _trial_count_reasons(gate: AuditGateInput) -> list[str]:
    if gate.trials_count is None or require_int(gate.trials_count, "trials_count") <= 0:
        return ["zero_trials"]
    unit = 2 * len(PolicyKind)
    min_trials = unit * sum(c.undecided_hosts for c in gate.cities)
    if gate.trials_count < min_trials or gate.trials_count % unit != 0:
        return ["insufficient_trials_for_undecided_hosts"]
    return []


def _experiment_gate_reasons(gate: AuditGateInput) -> list[str]:
    min_undec = load_protocol().gates.min_undecided_hosts_per_city
    flags = (
        (gate.all_six_policies_run, "missing_policies"),
        (gate.has_both_signs, "missing_both_decision_signs"),
        (gate.is_reproducible, "not_reproducible"),
    )
    reasons = [label for flag, label in flags if not flag]
    if not isinstance(gate.physics_version, str) or gate.physics_version not in _CONFIRMED_PHYSICS:
        reasons.append("synthetic_physics_profile")
    reasons.extend(_trial_count_reasons(gate))
    for val, label in (
        (require_int(gate.false_valid_total, "false_valid_total"), "false_valid_nonzero"),
        (require_int(gate.false_invalid_total, "false_invalid_total"), "false_invalid_nonzero"),
        (
            require_int(gate.unresolved_at_full_budget, "unresolved_at_full_budget"),
            "unresolved_at_full_budget",
        ),
    ):
        if val != 0:
            reasons.append(label)
    if any(item.undecided_hosts < min_undec for item in gate.cities):
        reasons.append("undecided_hosts_below_5")
    return reasons


def decide_audit(gate: AuditGateInput) -> AuditDecision:
    """Выносит независимое решение Go/No-Go для URGENT-0 до отсечки 31.12.2026."""
    if gate.is_exploratory or gate.kind is AuditVerdict.EXPLORATORY_ONLY:
        return AuditDecision(
            AuditVerdict.EXPLORATORY_ONLY, False, False, ("exploratory_snapshot_cannot_grant_go",)
        )
    data_reasons = _data_gate_reasons(gate)
    exp_reasons = _experiment_gate_reasons(gate)
    verdict = AuditVerdict.GO if (not data_reasons and not exp_reasons) else AuditVerdict.NO_GO
    return AuditDecision(
        verdict, not data_reasons, not exp_reasons, tuple(data_reasons + exp_reasons)
    )


def verify_report_integrity(results: list[TrialResult]) -> tuple[int, int, int]:
    """Суммирует число ложно-положительных, ложно-отрицательных и нерешённых."""
    return (
        sum(item.false_valid_total for item in results),
        sum(item.false_invalid_total for item in results),
        sum(item.undecided_final for item in results),
    )


def format_results_tsv(results: list[TrialResult]) -> str:
    """Формирует побайтово стабильный TSV независимо от порядка входа."""
    header = (
        "scene_id\tmode\tpolicy\tseed\tbudget\tneighbor_count\td0\t"
        "queries_used\tq_correct\tfinal_status\tundecided_final\t"
        "false_valid_total\tfalse_invalid_total\tpool_hash\tscene_hash"
    )
    ordered = sorted(
        results,
        key=lambda r: (
            r.scene_id,
            r.mode.value,
            r.policy.value,
            -1 if r.seed is None else r.seed,
            r.budget,
        ),
    )
    lines = [
        f"{r.scene_id}\t{r.mode.value}\t{r.policy.value}\t{'' if r.seed is None else r.seed}\t"
        f"{r.budget}\t{r.neighbor_count}\t{r.d0}\t{r.queries_used}\t"
        f"{'' if r.q_correct is None else r.q_correct}\t{r.final_status.value}\t"
        f"{r.undecided_final}\t{r.false_valid_total}\t{r.false_invalid_total}\t"
        f"{r.pool_hash}\t{r.scene_hash}"
        for r in ordered
    ]
    return "\n".join([header, *lines]) + "\n"


def write_atomic_text(path: Path, content: str) -> None:
    """Атомарная запись текстового файла через временный файл и os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".urgent0-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, path)
    except Exception:
        os.unlink(tmp_name)
        raise
