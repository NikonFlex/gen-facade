"""Раннер испытаний URGENT-0, независимый судья, Go/No-Go и детерминированные отчёты."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from tools.urgent0.geometry import build_index, direct_feasible, init_state, update_neighbor_bound
from tools.urgent0.query import choose_next, classify, random_permutation_ids
from tools.urgent0.schema import (
    AuditVerdict,
    CertStatus,
    CityId,
    EvalMode,
    PolicyKind,
    TruthTable,
    UrgentScene,
    validate_truth,
)
from tools.urgent0.snapshot import CityAuditMetrics

_CUTOFF_UTC = datetime(2027, 1, 1, 0, 0, 0, tzinfo=UTC)
_EXPECTED_CITIES = frozenset({CityId.DELFT, CityId.AMSTERDAM, CityId.ROTTERDAM})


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


def _judge_errors(
    status: CertStatus,
    direct_ok: bool,
) -> tuple[bool, bool]:
    fv = status is CertStatus.CERTIFIED_VALID and not direct_ok
    fi = status is CertStatus.CERTIFIED_INVALID and direct_ok
    return fv, fi


def _undecided_count(cert_status: CertStatus, candidate_statuses: tuple, mode: EvalMode) -> int:
    if mode is EvalMode.FEASIBILITY_POOL:
        return 1 if cert_status is CertStatus.UNDECIDED_NEEDS_QUERY else 0
    return sum(1 for _, st in candidate_statuses if st is CertStatus.UNDECIDED_NEEDS_QUERY)


def run_trial(
    scene: UrgentScene,
    truth: TruthTable,
    mode: EvalMode,
    policy: PolicyKind,
    budget: int,
    seed: int | None = None,
) -> TrialResult:
    """Прогоняет одну политику на сцене с жёсткой изоляцией таблицы истинности."""
    truth_map = validate_truth(scene, truth)
    direct_ok = direct_feasible(scene, truth_map, mode)
    index = build_index(scene)
    state = init_state(index)
    cert = classify(index, state, mode)
    d0 = _undecided_count(cert.status, cert.candidate_statuses, mode)
    fv0, fi0 = _judge_errors(cert.status, direct_ok)
    fv_total = int(fv0)
    fi_total = int(fi0)
    resolved0 = cert.status is not CertStatus.UNDECIDED_NEEDS_QUERY and not fv0 and not fi0
    q_correct: int | None = 0 if resolved0 else None
    order = (
        random_permutation_ids(tuple(n.neighbor_id for n in scene.neighbors), seed or 0)
        if policy is PolicyKind.RANDOM
        else None
    )
    steps: list[TrialStep] = []
    limit = min(budget, len(scene.neighbors))
    queries_used = 0
    while queries_used < limit:
        should_stop = (
            policy is not PolicyKind.FULL_ORACLE_QUERY
            and cert.status is not CertStatus.UNDECIDED_NEEDS_QUERY
        )
        if should_stop:
            break
        nid = choose_next(index, state, policy, mode, order=order)
        revealed = truth_map[nid]
        state = update_neighbor_bound(index, state, nid, revealed, revealed)
        cert = classify(index, state, mode)
        queries_used += 1
        fv, fi = _judge_errors(cert.status, direct_ok)
        fv_total += int(fv)
        fi_total += int(fi)
        if (
            q_correct is None
            and cert.status is not CertStatus.UNDECIDED_NEEDS_QUERY
            and fv_total == 0
            and fi_total == 0
        ):
            q_correct = queries_used
        steps.append(TrialStep(queries_used, nid, revealed, cert.status, fv, fi))
    undec_final = 1 if cert.status is CertStatus.UNDECIDED_NEEDS_QUERY else 0
    return TrialResult(
        scene_id=scene.scene_id,
        pool_hash=scene.pool_hash(),
        scene_hash=scene.scene_hash(),
        mode=mode,
        policy=policy,
        seed=seed,
        budget=budget,
        neighbor_count=len(scene.neighbors),
        d0=d0,
        queries_used=queries_used,
        q_correct=q_correct,
        final_status=cert.status,
        undecided_final=undec_final,
        false_valid_total=fv_total,
        false_invalid_total=fi_total,
        steps=tuple(steps),
    )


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


@dataclass(frozen=True)
class AuditDecision:
    verdict: AuditVerdict
    data_gate_passed: bool
    experiment_gate_passed: bool
    reasons: tuple[str, ...]


def _parse_utc(raw: str) -> datetime:
    normalized = raw.removesuffix("Z") + "+00:00" if raw.endswith("Z") else raw
    return datetime.fromisoformat(normalized).astimezone(UTC)


def _city_data_reasons(item: CityAuditMetrics) -> list[str]:
    tag = item.city.value
    reasons: list[str] = []
    if item.unique_neighbors_total <= 0:
        reasons.append(f"{tag}_zero_unique_neighbors")
    elif 100 * item.unique_neighbors_with_height < 95 * item.unique_neighbors_total:
        reasons.append(f"{tag}_unique_coverage_below_95pct")
    if item.positions_complete_40m <= 0:
        reasons.append(f"{tag}_zero_complete_positions")
    elif 100 * item.positions_with_dtm3 < 95 * item.positions_complete_40m:
        reasons.append(f"{tag}_dtm_coverage_below_95pct")
    if item.hosts_complete < 10 or item.tiles_with_complete_hosts < 3:
        reasons.append(f"{tag}_insufficient_hosts_or_tiles")
    if item.overlap_scenes < 1:
        reasons.append(f"{tag}_no_overlap_scene")
    return reasons


def _data_gate_reasons(gate: AuditGateInput) -> list[str]:
    reasons: list[str] = []
    if _parse_utc(gate.as_of_utc) >= _CUTOFF_UTC:
        reasons.append("past_cutoff_2027_01_01")
    city_ids = [item.city for item in gate.cities]
    if len(city_ids) != 3 or set(city_ids) != _EXPECTED_CITIES:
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


def _experiment_gate_reasons(gate: AuditGateInput) -> list[str]:
    flags = (
        (gate.all_six_policies_run, "missing_policies"),
        (gate.has_both_signs, "missing_both_decision_signs"),
        (gate.is_reproducible, "not_reproducible"),
    )
    reasons = [label for flag, label in flags if not flag]
    if gate.false_valid_total != 0:
        reasons.append("false_valid_nonzero")
    if gate.false_invalid_total != 0:
        reasons.append("false_invalid_nonzero")
    if gate.unresolved_at_full_budget != 0:
        reasons.append("unresolved_at_full_budget")
    if any(item.undecided_hosts < 5 for item in gate.cities):
        reasons.append("undecided_hosts_below_5")
    return reasons


def decide_audit(gate: AuditGateInput) -> AuditDecision:
    """Выносит независимое решение Go/No-Go для URGENT-0 до отсечки 31.12.2026."""
    if gate.is_exploratory:
        return AuditDecision(
            verdict=AuditVerdict.EXPLORATORY_ONLY,
            data_gate_passed=False,
            experiment_gate_passed=False,
            reasons=("exploratory_snapshot_cannot_grant_go",),
        )
    data_reasons = _data_gate_reasons(gate)
    exp_reasons = _experiment_gate_reasons(gate)
    data_ok = not data_reasons
    exp_ok = not exp_reasons
    verdict = AuditVerdict.GO if (data_ok and exp_ok) else AuditVerdict.NO_GO
    return AuditDecision(verdict, data_ok, exp_ok, tuple(data_reasons + exp_reasons))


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
    lines = [header]
    for r in ordered:
        seed_str = "" if r.seed is None else str(r.seed)
        qc_str = "" if r.q_correct is None else str(r.q_correct)
        lines.append(
            f"{r.scene_id}\t{r.mode.value}\t{r.policy.value}\t{seed_str}\t"
            f"{r.budget}\t{r.neighbor_count}\t{r.d0}\t{r.queries_used}\t{qc_str}\t"
            f"{r.final_status.value}\t{r.undecided_final}\t{r.false_valid_total}\t"
            f"{r.false_invalid_total}\t{r.pool_hash}\t{r.scene_hash}"
        )
    return "\n".join(lines) + "\n"


def write_atomic_text(path: Path, content: str) -> None:
    """Атомарная запись текстового файла через временный файл и os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=".urgent0-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise
