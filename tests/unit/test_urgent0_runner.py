"""Тесты раннера, бюджетов, независимого судьи, CLI, AST-границ и артефактов docs/urgent0."""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest


def _import_runner():
    try:
        mod_s = importlib.import_module("tools.urgent0.schema")
        mod_r = importlib.import_module("tools.urgent0.runner")
        mod_m = importlib.import_module("tools.urgent0.__main__")
    except ModuleNotFoundError as exc:
        pytest.fail(f"gf866: urgent0.runner contract missing ({exc.name})")
    return mod_s, mod_r, mod_m


def _mini_trial_scene(mod_s):
    site = mod_s.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)
    poly_a = mod_s.PolygonMM(
        (
            mod_s.PointMM(2000, -300),
            mod_s.PointMM(3000, -300),
            mod_s.PointMM(3000, 300),
            mod_s.PointMM(2000, 300),
            mod_s.PointMM(2000, -300),
        )
    )
    poly_b = mod_s.PolygonMM(
        (
            mod_s.PointMM(5000, -300),
            mod_s.PointMM(6000, -300),
            mod_s.PointMM(6000, 300),
            mod_s.PointMM(5000, 300),
            mod_s.PointMM(5000, -300),
        )
    )
    nbrs = (
        mod_s.NeighborInterval("A", (poly_a,), 0, 0, 10_000),
        mod_s.NeighborInterval("B", (poly_b,), 0, 0, 10_000),
    )
    cand = mod_s.FacadeCandidate("C1", (("R1", 5),))
    rays = (
        mod_s.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=6),
        mod_s.RaySpec("r2", "C1", "R1", (0, 0), 0, (-1000, 0, 1000), weight_ulx=4),
    )
    return mod_s.UrgentScene("run_scn", site, nbrs, (cand,), rays)


def _trial_pair(mod_s):
    return _mini_trial_scene(mod_s), mod_s.TruthTable("run_scn", (("A", 3000), ("B", 7000)))


def test_budget_prefixes_and_full_oracle_cost() -> None:
    mod_s, mod_r, _ = _import_runner()
    scn, truth = _trial_pair(mod_s)
    for budget in (0, 1, 2):
        res = mod_r.run_trial(
            scn,
            truth,
            mod_s.EvalMode.CERTIFY_CANDIDATES,
            mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY,
            budget=budget,
        )
        assert res.queries_used <= budget
        assert res.false_valid_total == 0 and res.false_invalid_total == 0
    full = mod_r.run_trial(
        scn, truth, mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.FULL_ORACLE_QUERY, budget=2
    )
    assert full.queries_used == 2
    assert full.undecided_final == 0


def test_report_integrity_catches_false_valid_and_false_invalid() -> None:
    mod_s, mod_r, _ = _import_runner()
    fake = mod_r.TrialResult(
        scene_id="s1",
        pool_hash="p",
        scene_hash="h",
        mode=mod_s.EvalMode.CERTIFY_CANDIDATES,
        policy=mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY,
        seed=None,
        budget=2,
        neighbor_count=2,
        d0=1,
        queries_used=1,
        q_correct=None,
        final_status=mod_s.CertStatus.CERTIFIED_VALID,
        undecided_final=1,
        false_valid_total=1,
        false_invalid_total=1,
        steps=(),
    )
    fv, fi, un = mod_r.verify_report_integrity([fake])
    assert (fv, fi, un) == (1, 1, 1)


def test_tsv_replay_is_byte_stable() -> None:
    mod_s, mod_r, _ = _import_runner()
    scn, truth = _trial_pair(mod_s)
    r1 = mod_r.run_trial(
        scn,
        truth,
        mod_s.EvalMode.CERTIFY_CANDIDATES,
        mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY,
        budget=2,
    )
    r2 = mod_r.run_trial(
        scn, truth, mod_s.EvalMode.FEASIBILITY_POOL, mod_s.PolicyKind.RANDOM, budget=2, seed=0
    )
    assert mod_r.format_results_tsv([r1, r2]) == mod_r.format_results_tsv([r2, r1])


def test_ast_import_boundaries_and_cli_validate(tmp_path: Path) -> None:
    mod_s, _, mod_m = _import_runner()
    root = Path(__file__).resolve().parents[2]
    pkg = root / "tools" / "urgent0"
    forbidden = ("genfacade", "tests", "lume", "urllib", "requests", "httpx")
    py_files = sorted(pkg.glob("*.py"))
    assert len(py_files) >= 6
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden), f"{path.name}: {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden), f"{path.name}: {node.module}"
    # Проверка CLI validate на минимальном JSON с exploratory-флагом
    cfg = tmp_path / "gate.json"
    cfg.write_text(
        '{"cities": [], "as_of_utc": "2026-12-31T00:00:00Z", "is_exploratory": true}',
        encoding="utf-8",
    )
    code = mod_m.main(["validate", "--input", str(cfg)])
    assert code == 0 and mod_s.AuditVerdict.EXPLORATORY_ONLY is not None


def test_urgent0_docs_and_national_system_scope_present() -> None:
    root = Path(__file__).resolve().parents[2]
    docs_dir = root / "docs" / "urgent0"
    expected = ("protocol.md", "audit-20261231.md", "manifest.json", "results.tsv")
    for name in expected:
        target = docs_dir / name
        assert target.is_file() and target.stat().st_size > 0, f"missing {target}"
    protocol_text = (docs_dir / "protocol.md").read_text(encoding="utf-8")
    audit_text = (docs_dir / "audit-20261231.md").read_text(encoding="utf-8")
    for text in (protocol_text, audit_text):
        assert "Граница применимости" in text
        assert "NYC OTI" in text
        assert "OSM Overpass" in text
