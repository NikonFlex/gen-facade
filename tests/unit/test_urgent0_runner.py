"""Тесты раннера, бюджетов, независимого судьи, CLI, AST-границ и артефактов docs/urgent0."""

from __future__ import annotations

import ast
import hashlib
import importlib
import io
import json
import zipfile
from pathlib import Path

import numpy
import pytest
from PIL import Image


def _import_runner():
    try:
        mod_s = importlib.import_module("tools.urgent0.schema")
        mod_r = importlib.import_module("tools.urgent0.runner")
        mod_m = importlib.import_module("tools.urgent0.__main__")
    except ModuleNotFoundError as exc:
        pytest.fail(f"gf866: urgent0.runner contract missing ({exc.name})")
    return mod_s, mod_r, mod_m


def _box_ring(mod_s, x0: int, y0: int, x1: int, y1: int):
    return mod_s.PolygonMM(
        (
            mod_s.PointMM(x0, y0),
            mod_s.PointMM(x1, y0),
            mod_s.PointMM(x1, y1),
            mod_s.PointMM(x0, y1),
            mod_s.PointMM(x0, y0),
        )
    )


def _mini_trial_scene(mod_s):
    site = mod_s.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)
    nbrs = (
        mod_s.NeighborInterval("A", (_box_ring(mod_s, 2000, -300, 3000, 300),), 0, 0, 10_000),
        mod_s.NeighborInterval("B", (_box_ring(mod_s, 5000, -300, 6000, 300),), 0, 0, 10_000),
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
        spec = mod_s.TrialSpec(
            mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY, budget
        )
        res = mod_r.run_trial(scn, truth, spec)
        assert res.queries_used <= budget
        assert res.false_valid_total == 0 and res.false_invalid_total == 0
    full_spec = mod_s.TrialSpec(
        mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.FULL_ORACLE_QUERY, 2
    )
    full = mod_r.run_trial(scn, truth, full_spec)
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
    s1 = mod_s.TrialSpec(mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY, 2)
    s2 = mod_s.TrialSpec(mod_s.EvalMode.FEASIBILITY_POOL, mod_s.PolicyKind.RANDOM, 2, seed=0)
    r1 = mod_r.run_trial(scn, truth, s1)
    r2 = mod_r.run_trial(scn, truth, s2)
    assert mod_r.format_results_tsv([r1, r2]) == mod_r.format_results_tsv([r2, r1])


def _run_corrupted(monkeypatch: pytest.MonkeyPatch, scn, truth, budget: int) -> int:
    mod_s, mod_r, _ = _import_runner()
    mod_g = importlib.import_module("tools.urgent0.geometry")
    monkeypatch.setattr(mod_g, "ray_neighbor_threshold_mm", lambda *_a, **_kw: None)
    spec = mod_s.TrialSpec(
        mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY, budget
    )
    return mod_r.run_trial(scn, truth, spec).false_valid_total


def test_independent_judge_catches_corrupted_index(monkeypatch: pytest.MonkeyPatch) -> None:
    mod_s, _, _ = _import_runner()
    scn, _ = _trial_pair(mod_s)
    truth_blk = mod_s.TruthTable("run_scn", (("A", 9000), ("B", 9000)))
    assert _run_corrupted(monkeypatch, scn, truth_blk, 2) > 0


def test_two_simultaneous_false_valid_counted_separately(monkeypatch: pytest.MonkeyPatch) -> None:
    mod_s, _, _ = _import_runner()
    site = mod_s.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)
    nbr = mod_s.NeighborInterval("A", (_box_ring(mod_s, 2000, -300, 3000, 300),), 0, 0, 10_000)
    c1 = mod_s.FacadeCandidate("C1", (("R1", 5),))
    c2 = mod_s.FacadeCandidate("C2", (("R1", 5),))
    r1 = mod_s.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    r2 = mod_s.RaySpec("r2", "C2", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    scn = mod_s.UrgentScene("two_err", site, (nbr,), (c1, c2), (r1, r2))
    truth = mod_s.TruthTable("two_err", (("A", 9000),))
    assert _run_corrupted(monkeypatch, scn, truth, 1) >= 2


def test_full_oracle_on_already_known_neighbor() -> None:
    mod_s, mod_r, _ = _import_runner()
    site = mod_s.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)
    nbr = mod_s.NeighborInterval("K", (_box_ring(mod_s, 2000, -300, 3000, 300),), 0, 4000, 4000)
    cand = mod_s.FacadeCandidate("C1", (("R1", 5),))
    ray = mod_s.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    scn = mod_s.UrgentScene("known", site, (nbr,), (cand,), (ray,))
    truth = mod_s.TruthTable("known", (("K", 4000),))
    spec = mod_s.TrialSpec(mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.FULL_ORACLE_QUERY, 1)
    res = mod_r.run_trial(scn, truth, spec)
    assert res.queries_used == 0 and res.undecided_final == 0


def _mini_city_files(prefix: str, bad_bag: bool = False) -> dict[str, bytes]:
    bag_doc = {
        "type": "FeatureCollection",
        "links": [],
        "features": [
            {
                "type": "Feature",
                "properties": {"identificatie": "0001", "status": "Pand in gebruik"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[0, 0], [0, 6], [-6, 6], [-6, 0], [0, 0]]],
                },
            },
            {
                "type": "Feature",
                "properties": {"identificatie": "0002", "status": "Pand in gebruik"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[2, 1], [5, 1], [5, 5], [2, 5], [2, 1]]],
                },
            },
            {
                "type": "Feature",
                "properties": {"identificatie": "0003", "status": "Pand in gebruik"},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[[6, 1], [9, 1], [9, 5], [6, 5], [6, 1]]],
                },
            },
        ],
    }
    b3_doc = {
        "metadata": {"transform": {"scale": [0.001, 0.001, 0.001], "translate": [0, 0, 0]}},
        "numberMatched": 3,
        "numberReturned": 3,
        "links": [],
        "features": [
            {
                "id": f"NL.IMBAG.Pand.000{i}",
                "CityObjects": {
                    f"NL.IMBAG.Pand.000{i}": {
                        "attributes": {
                            "identificatie": f"NL.IMBAG.Pand.000{i}",
                            "b3_h_maaiveld": 0.0,
                            "b3_h_dak_70p": 10.0,
                            "b3_extrusie": "standard",
                            "b3_pw_onvoldoende": False,
                            "b3_val3dity_lod12": "[]",
                            "b3_kwaliteitsindicator": True,
                        }
                    }
                },
            }
            for i in (1, 2, 3)
        ],
    }
    arr = numpy.full((8, 8), 0.5, dtype=numpy.float32)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="F").save(
        buf,
        format="TIFF",
        tiffinfo={
            33550: (1.0, 1.0, 0.0),
            33922: (0.0, 0.0, 0.0, -4.0, 4.0, 0.0),
            42113: -9999.0,
        },
    )
    bag_bytes = b"{}" if bad_bag else json.dumps(bag_doc).encode("utf-8")
    return {
        f"{prefix}/bag.geojson": bag_bytes,
        f"{prefix}/3dbag-1.json": json.dumps(b3_doc).encode("utf-8"),
        f"{prefix}/dtm.tif": buf.getvalue(),
    }


def _pack_zip(path: Path, files: dict[str, bytes]) -> str:
    entries = [
        {"path": key, "sha256": hashlib.sha256(body).hexdigest(), "size": len(body)}
        for key, body in sorted(files.items())
    ]
    meta = json.dumps({"schema": 1, "kind": "EXPLORATORY_ONLY", "entries": entries, "sources": {}})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("manifest.json", meta.encode("utf-8"))
        for rel, content in files.items():
            archive.writestr(rel, content)
    raw = buf.getvalue()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def test_cli_audit_validate_and_partial_failure(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    files: dict[str, bytes] = {}
    for city in ("delft", "amsterdam", "rotterdam"):
        files.update(_mini_city_files(f"{city}/A"))
    zp = tmp_path / "mini.zip"
    sha = _pack_zip(zp, files)
    out = tmp_path / "out"
    assert mod_m.main(["audit", "--snapshot", str(zp), "--sha256", sha, "--out", str(out)]) == 0
    assert (out / "audit.json").is_file() and (out / "results.tsv").is_file()
    assert mod_m.main(["validate", "--input", str(out / "audit.json")]) == 0
    # Частичный сбой: испорчен один город -> audit сохраняет остальные и пишет failed_cities
    bad_files = dict(files)
    bad_files.update(_mini_city_files("amsterdam/A", bad_bag=True))
    bzp = tmp_path / "partial.zip"
    bsha = _pack_zip(bzp, bad_files)
    bout = tmp_path / "bout"
    mod_m.main(["audit", "--snapshot", str(bzp), "--sha256", bsha, "--out", str(bout)])
    partial_doc = json.loads((bout / "audit.json").read_text(encoding="utf-8"))
    assert "amsterdam" in partial_doc["failed_cities"]
    # Уникальные составные scene_id содержат город
    tsv_text = (out / "results.tsv").read_text(encoding="utf-8")
    assert "delft_A_" in tsv_text and "amsterdam_A_" in tsv_text and "rotterdam_A_" in tsv_text
    # Валидатор принимает опубликованный docs/urgent0/manifest.json без TypeError
    repo_manifest = Path(__file__).resolve().parents[2] / "docs" / "urgent0" / "manifest.json"
    assert mod_m.main(["validate", "--input", str(repo_manifest)]) == 0


def test_cli_audit_corrupt_city_variants_return_1(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    base: dict[str, bytes] = {}
    for city in ("delft", "amsterdam", "rotterdam"):
        base.update(_mini_city_files(f"{city}/A"))
    variants = [
        {k: v for k, v in base.items() if k != "amsterdam/A/bag.geojson"},
        {**base, "amsterdam/A/bag.geojson": b"{"},
        {**base, "amsterdam/A/dtm.tif": b"not_a_tiff"},
        {k: v for k, v in base.items() if not k.startswith("amsterdam/")},
    ]
    for idx, files in enumerate(variants):
        zp = tmp_path / f"v_{idx}.zip"
        sha = _pack_zip(zp, files)
        out = tmp_path / f"vo_{idx}"
        rc = mod_m.main(["audit", "--snapshot", str(zp), "--sha256", sha, "--out", str(out)])
        assert rc == 1
        doc = json.loads((out / "audit.json").read_text(encoding="utf-8"))
        assert doc["run_phase"] == "failed"
        assert "amsterdam" in doc["failed_cities"]
        assert {c["city"] for c in doc["cities"]} == {"delft", "rotterdam"}


def test_cli_validate_rejects_string_bool_and_bad_audit_sha(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    bad_cfg = tmp_path / "bad_gate.json"
    bad_cfg.write_text(
        '{"cities": [], "as_of_utc": "2026-12-31T00:00:00Z", "has_digests": "false"}',
        encoding="utf-8",
    )
    assert mod_m.main(["validate", "--input", str(bad_cfg)]) == 1
    out_dir = str(tmp_path / "o")
    cmd = ["audit", "--snapshot", str(bad_cfg), "--sha256", "0" * 64, "--out", out_dir]
    assert mod_m.main(cmd) == 1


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
