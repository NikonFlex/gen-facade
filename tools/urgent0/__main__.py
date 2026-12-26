"""Тонкий CLI-диспетчер пакета tools.urgent0."""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from tools.urgent0.runner import (
    AuditGateInput,
    decide_audit,
    direct_ray_blocked,
    format_results_tsv,
    run_trial,
    verify_report_integrity,
    write_atomic_text,
)
from tools.urgent0.schema import (
    CITY_ORDER,
    AuditVerdict,
    CertStatus,
    CityId,
    DiskSpec,
    EvalMode,
    PolicyKind,
    RefusalCode,
    RunPhase,
    TrialSpec,
    TruthTable,
    UrgentRefusal,
    UrgentScene,
    load_protocol,
    require_bool,
    require_int,
)
from tools.urgent0.snapshot import (
    CityAuditMetrics,
    FetchRequest,
    RunRecord,
    advance,
    audit_city_from_snapshot,
    fetch_url,
    https_transport,
    read_snapshot,
)

_INT_CITY_FIELDS = (
    "tile_count",
    "unique_neighbors_total",
    "unique_neighbors_with_height",
    "pair_total",
    "pair_with_height",
    "positions_total",
    "positions_complete_40m",
    "positions_with_dtm3",
    "hosts_complete",
    "tiles_with_complete_hosts",
    "overlap_scenes",
    "undecided_hosts",
)


def _parse_city_metrics(item: dict[str, Any]) -> CityAuditMetrics:
    city = CityId(str(item["city"]))
    kwargs = {
        field: require_int(item[field], f"{city.value}.{field}") for field in _INT_CITY_FIELDS
    }
    return CityAuditMetrics(city=city, **kwargs)


def _parse_failed_cities(raw: Any) -> tuple[str, ...]:
    if isinstance(raw, dict):
        return tuple(sorted(str(k) for k in raw))
    if isinstance(raw, list):
        return tuple(sorted(str(k) for k in raw))
    raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, "failed_cities must be dict or list")


def _parse_bool_flag(data: dict[str, Any], name: str) -> bool:
    return require_bool(data.get(name, False), name)


def _require_ok(ok: bool, detail: str) -> None:
    if not ok:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, detail)


def _parse_sources(data: dict[str, Any]) -> bool:
    src = data.get("sources")
    valid = (
        isinstance(src, dict)
        and bool(src)
        and all(
            isinstance(k, str) and bool(k.strip()) and isinstance(v, str) and bool(v.strip())
            for k, v in src.items()
        )
    )
    _require_ok(valid, "missing or invalid sources")
    return True


def _parse_physics_version(data: dict[str, Any]) -> str:
    pv = data.get("physics_version")
    _require_ok(isinstance(pv, str) and bool(pv), "missing physics_version")
    return str(pv)


def _parse_non_exp_gate(
    data: dict[str, Any], cities: tuple[CityAuditMetrics, ...], kind: AuditVerdict | None
) -> AuditGateInput:
    has_attr = _parse_bool_flag(data, "has_attribution")
    has_digests = _parse_bool_flag(data, "has_digests")
    has_sources = _parse_sources(data)
    return AuditGateInput(
        cities=cities,
        as_of_utc=str(data["as_of_utc"]),
        has_attribution=has_attr and has_sources,
        has_digests=has_digests,
        has_pagination_check=_parse_bool_flag(data, "has_pagination_check"),
        has_geo_check=_parse_bool_flag(data, "has_geo_check"),
        has_all_truth_complete=_parse_bool_flag(data, "has_all_truth_complete"),
        all_six_policies_run=_parse_bool_flag(data, "all_six_policies_run"),
        has_both_signs=_parse_bool_flag(data, "has_both_signs"),
        is_reproducible=_parse_bool_flag(data, "is_reproducible"),
        false_valid_total=require_int(data["false_valid_total"], "false_valid_total"),
        false_invalid_total=require_int(data["false_invalid_total"], "false_invalid_total"),
        unresolved_at_full_budget=require_int(
            data["unresolved_at_full_budget"], "unresolved_at_full_budget"
        ),
        trials_count=require_int(data["trials_count"], "trials_count"),
        run_phase=RunPhase(data["run_phase"]),
        failed_cities=_parse_failed_cities(data["failed_cities"]),
        kind=kind,
        physics_version=_parse_physics_version(data),
    )


def _parse_gate_input(data: dict[str, Any]) -> AuditGateInput:
    try:
        cities = tuple(_parse_city_metrics(item) for item in data["cities"])
        kind_raw = data.get("kind")
        kind = AuditVerdict(kind_raw) if kind_raw is not None else None
        is_exp = _parse_bool_flag(data, "is_exploratory")
        if is_exp or kind is AuditVerdict.EXPLORATORY_ONLY:
            return AuditGateInput(
                cities=cities, as_of_utc=str(data["as_of_utc"]), is_exploratory=is_exp, kind=kind
            )
        return _parse_non_exp_gate(data, cities, kind)
    except (KeyError, TypeError, ValueError) as exc:
        raise UrgentRefusal(RefusalCode.SCHEMA_INVALID, str(exc)) from exc


def _cmd_validate(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    decision = decide_audit(_parse_gate_input(data))
    print(
        json.dumps(
            {
                "verdict": decision.verdict.value,
                "data_gate_passed": decision.data_gate_passed,
                "experiment_gate_passed": decision.experiment_gate_passed,
                "reasons": list(decision.reasons),
            },
            sort_keys=True,
        )
    )
    return 0 if decision.verdict is not AuditVerdict.NO_GO else 1


def _scene_has_overlap(scene: UrgentScene, truth: TruthTable) -> bool:
    tmap = dict(truth.heights_mm)
    disk = DiskSpec(scene.site.anchor_half_mm, scene.site.radius_mm)
    return any(
        sum(
            1
            for nbr in scene.neighbors
            if direct_ray_blocked(ray, nbr, tmap[nbr.neighbor_id], disk)
        )
        >= 2
        for ray in scene.rays
        if ray.weight_ulx > 0
    )


def _run_scene_trials(scene: UrgentScene, truth: TruthTable) -> tuple[list, bool]:
    rows = []
    budget = len(scene.neighbors)
    has_d0 = False
    for mode in (EvalMode.CERTIFY_CANDIDATES, EvalMode.FEASIBILITY_POOL):
        for pol in PolicyKind:
            seed = 0 if pol is PolicyKind.RANDOM else None
            res = run_trial(scene, truth, TrialSpec(mode, pol, budget, seed))
            rows.append(res)
            has_d0 = has_d0 or (mode is EvalMode.CERTIFY_CANDIDATES and res.d0 > 0)
    return rows, has_d0


def _resolve_physics_version(versions: set[str]) -> str:
    return next(iter(versions)) if len(versions) == 1 else "probe-3ray-synthetic"


def _run_city_audit(
    city: CityId, payload: dict[str, bytes]
) -> tuple[CityAuditMetrics, list, set[str]]:
    radius_mm = load_protocol().geometry.radius_mm
    base_metrics, scenes = audit_city_from_snapshot(city, payload, radius_mm)
    rows: list = []
    undec_hosts: set[str] = set()
    versions: set[str] = set()
    overlaps = 0
    for scene, truth in scenes:
        versions.add(scene.site.physics_version)
        overlaps += int(_scene_has_overlap(scene, truth))
        scene_rows, has_d0 = _run_scene_trials(scene, truth)
        rows.extend(scene_rows)
        if has_d0:
            undec_hosts.add(scene.scene_id.split("_", 1)[1])
    updated = replace(base_metrics, overlap_scenes=overlaps, undecided_hosts=len(undec_hosts))
    return updated, rows, versions


def _gate_input(meta: tuple[Any, str, str, str], data: tuple[list, list, dict]) -> AuditGateInput:
    manifest, _, run_phase, physics_version = meta
    cities, trial_rows, failed = data
    fv, fi, un = verify_report_integrity(trial_rows)
    statuses = {row.final_status.value for row in trial_rows}
    both = {CertStatus.CERTIFIED_VALID.value, CertStatus.CERTIFIED_INVALID.value}.issubset(statuses)
    all_pol = len({row.policy for row in trial_rows}) == len(PolicyKind)
    return AuditGateInput(
        cities=tuple(cities),
        as_of_utc=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        has_attribution=bool(manifest.sources),
        has_digests=True,
        has_pagination_check=True,
        has_geo_check=True,
        has_all_truth_complete=not failed,
        all_six_policies_run=all_pol,
        has_both_signs=both,
        false_valid_total=fv,
        false_invalid_total=fi,
        unresolved_at_full_budget=un,
        is_reproducible=True,
        is_exploratory=manifest.kind is AuditVerdict.EXPLORATORY_ONLY,
        kind=manifest.kind,
        trials_count=len(trial_rows),
        run_phase=RunPhase(run_phase),
        failed_cities=tuple(sorted(failed)),
        physics_version=physics_version,
    )


def _audit_summary(
    meta: tuple[Any, str, str, str],
    cities: list[CityAuditMetrics],
    trial_rows: list,
    failed: dict[str, str],
) -> dict[str, Any]:
    gate = _gate_input(meta, (cities, trial_rows, failed))
    return _summary_dict(meta, (cities, failed, trial_rows), (gate, decide_audit(gate)))


def _summary_dict(
    meta: tuple[Any, str, str, str],
    data: tuple[list[CityAuditMetrics], dict[str, str], list],
    verdict_pair: tuple[AuditGateInput, Any],
) -> dict[str, Any]:
    manifest, sha, run_phase, physics_version = meta
    cities, failed, trial_rows = data
    gate, decision = verdict_pair
    return {
        "schema": manifest.schema,
        "kind": manifest.kind.value,
        "is_exploratory": gate.is_exploratory,
        "as_of_utc": gate.as_of_utc,
        "cutoff_utc": load_protocol().cutoff_utc,
        "snapshot_sha256": sha,
        "physics_version": physics_version,
        "sources": manifest.sources,
        "cities": [{**asdict(c), "city": c.city.value} for c in cities],
        "failed_cities": failed,
        "run_phase": run_phase,
        **_gate_flags_dict(gate, len(trial_rows)),
        "decision": asdict(decision),
    }


def _gate_flags_dict(gate: AuditGateInput, trials_count: int) -> dict[str, Any]:
    return {
        "has_attribution": gate.has_attribution,
        "has_digests": True,
        "has_pagination_check": True,
        "has_geo_check": True,
        "has_all_truth_complete": gate.has_all_truth_complete,
        "all_six_policies_run": gate.all_six_policies_run,
        "has_both_signs": gate.has_both_signs,
        "is_reproducible": True,
        "trials_count": trials_count,
        "false_valid_total": gate.false_valid_total,
        "false_invalid_total": gate.false_invalid_total,
        "unresolved_at_full_budget": gate.unresolved_at_full_budget,
    }


def _cmd_audit(args: argparse.Namespace) -> int:
    run = advance(RunRecord("audit", RunPhase.INIT), RunPhase.RUNNING)
    manifest, payload = read_snapshot(Path(args.snapshot), str(args.sha256))
    cities: list[CityAuditMetrics] = []
    trial_rows: list = []
    versions: set[str] = set()
    failed: dict[str, str] = {}
    for city in CITY_ORDER:
        try:
            metrics, rows, city_pv = _run_city_audit(city, payload)
            cities.append(metrics)
            trial_rows.extend(rows)
            versions.update(city_pv)
        except UrgentRefusal as exc:
            failed[city.value] = exc.code.value
    final_run = advance(run, RunPhase.FAILED if failed else RunPhase.SUCCEEDED)
    out_dir = Path(args.out)
    write_atomic_text(out_dir / "results.tsv", format_results_tsv(trial_rows))
    meta = (manifest, str(args.sha256), final_run.phase.value, _resolve_physics_version(versions))
    summary = _audit_summary(meta, cities, trial_rows, failed)
    write_atomic_text(out_dir / "audit.json", json.dumps(summary, indent=2, sort_keys=True) + "\n")
    print(json.dumps(summary, sort_keys=True))
    return 1 if failed else 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    if not args.online:
        raise UrgentRefusal(RefusalCode.OFFLINE_MISS, "pass --online explicitly")
    net = load_protocol().network
    req = FetchRequest(net.bag3d_url, net.allowed_hosts, net.page_deadline_s)
    resp = fetch_url(req, https_transport, time.monotonic)
    print(json.dumps({"status": resp.status, "bytes": len(resp.body), "final_url": resp.final_url}))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m tools.urgent0")
    sub = parser.add_subparsers(dest="command", required=True)
    p_val = sub.add_parser("validate")
    p_val.add_argument("--input", required=True)
    p_aud = sub.add_parser("audit")
    p_aud.add_argument("--snapshot", required=True)
    p_aud.add_argument("--sha256", required=True)
    p_aud.add_argument("--out", required=True)
    p_fet = sub.add_parser("fetch")
    p_fet.add_argument("--online", action="store_true")
    return parser


_DISPATCH = {"validate": _cmd_validate, "audit": _cmd_audit, "fetch": _cmd_fetch}


def main(argv: list[str] | None = None) -> int:
    """Точка входа CLI tools.urgent0."""
    args = _build_parser().parse_args(argv)
    try:
        return _DISPATCH[args.command](args)
    except UrgentRefusal as exc:
        print(json.dumps({"code": exc.code.value, "detail": exc.detail}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
