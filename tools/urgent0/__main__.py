"""Тонкий CLI-диспетчер пакета tools.urgent0."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from tools.urgent0.runner import (
    AuditGateInput,
    decide_audit,
    format_results_tsv,
    run_trial,
    verify_report_integrity,
    write_atomic_text,
)
from tools.urgent0.schema import (
    AuditVerdict,
    CityId,
    EvalMode,
    PolicyKind,
    UrgentRefusal,
    load_protocol,
)
from tools.urgent0.snapshot import (
    CityAuditMetrics,
    FetchRequest,
    RunPhase,
    RunRecord,
    advance,
    audit_city_from_snapshot,
    fetch_url,
    https_transport,
    read_snapshot,
)


def _cmd_validate(args: argparse.Namespace) -> int:
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    cities = tuple(
        CityAuditMetrics(
            city=CityId(item["city"]),
            **{k: v for k, v in item.items() if k != "city"},
        )
        for item in data.get("cities", [])
    )
    gate = AuditGateInput(
        cities=cities,
        as_of_utc=str(data["as_of_utc"]),
        has_attribution=bool(data.get("has_attribution", False)),
        has_digests=bool(data.get("has_digests", False)),
        has_pagination_check=bool(data.get("has_pagination_check", False)),
        has_geo_check=bool(data.get("has_geo_check", False)),
        has_all_truth_complete=bool(data.get("has_all_truth_complete", False)),
        all_six_policies_run=bool(data.get("all_six_policies_run", False)),
        has_both_signs=bool(data.get("has_both_signs", False)),
        false_valid_total=int(data.get("false_valid_total", 0)),
        false_invalid_total=int(data.get("false_invalid_total", 0)),
        unresolved_at_full_budget=int(data.get("unresolved_at_full_budget", 0)),
        is_reproducible=bool(data.get("is_reproducible", False)),
        is_exploratory=bool(data.get("is_exploratory", False)),
    )
    decision = decide_audit(gate)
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


def _cmd_audit(args: argparse.Namespace) -> int:
    run = advance(RunRecord("audit", RunPhase.INIT), RunPhase.RUNNING)
    manifest, payload = read_snapshot(Path(args.snapshot), str(args.sha256))
    out_dir = Path(args.out)
    city_rows = []
    trial_rows = []
    for city in (CityId.DELFT, CityId.AMSTERDAM, CityId.ROTTERDAM):
        metrics, scenes = audit_city_from_snapshot(city, payload)
        city_rows.append(
            {
                "city": city.value,
                "tile_count": metrics.tile_count,
                "unique_neighbors_total": metrics.unique_neighbors_total,
                "unique_neighbors_with_height": metrics.unique_neighbors_with_height,
                "pair_total": metrics.pair_total,
                "pair_with_height": metrics.pair_with_height,
                "positions_total": metrics.positions_total,
                "positions_complete_40m": metrics.positions_complete_40m,
                "positions_with_dtm3": metrics.positions_with_dtm3,
                "hosts_complete": metrics.hosts_complete,
                "tiles_with_complete_hosts": metrics.tiles_with_complete_hosts,
            }
        )
        for scene, truth in scenes:
            budget = len(scene.neighbors)
            for mode in (EvalMode.CERTIFY_CANDIDATES, EvalMode.FEASIBILITY_POOL):
                for pol in PolicyKind:
                    seeds = (0,) if pol is PolicyKind.RANDOM else (None,)
                    for seed in seeds:
                        trial_rows.append(run_trial(scene, truth, mode, pol, budget, seed))
    fv, fi, un = verify_report_integrity(trial_rows)
    write_atomic_text(out_dir / "results.tsv", format_results_tsv(trial_rows))
    summary = {
        "schema": manifest.schema,
        "kind": manifest.kind.value,
        "snapshot_sha256": str(args.sha256),
        "sources": manifest.sources,
        "cities": city_rows,
        "trials_count": len(trial_rows),
        "false_valid_total": fv,
        "false_invalid_total": fi,
        "undecided_final_total": un,
    }
    write_atomic_text(out_dir / "audit.json", json.dumps(summary, indent=2, sort_keys=True) + "\n")
    _ = advance(run, RunPhase.SUCCEEDED)
    print(json.dumps(summary, sort_keys=True))
    return 0


def _cmd_fetch(args: argparse.Namespace) -> int:
    if not args.online:
        print("offline mode: pass --online explicitly", file=sys.stderr)
        return 2
    proto = load_protocol()
    net = proto["network"]
    req = FetchRequest(
        url=str(net["bag3d_url"]),
        allowed_hosts=tuple(net["allowed_hosts"]),
        deadline_s=float(net["page_deadline_s"]),
    )
    resp = fetch_url(req, https_transport, lambda: 0.0)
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


_DISPATCH = {
    "validate": _cmd_validate,
    "audit": _cmd_audit,
    "fetch": _cmd_fetch,
}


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
