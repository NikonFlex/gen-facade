"""Тесты раннера, бюджетов, независимого судьи, CLI, AST-границ и артефактов docs/urgent0."""

from __future__ import annotations

import ast
import hashlib
import importlib
import io
import json
import runpy
import sys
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


def _box_ring(mod_s, xs: tuple[int, int], ys: tuple[int, int]):
    x0, x1 = xs
    y0, y1 = ys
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
        mod_s.NeighborInterval("A", (_box_ring(mod_s, (2000, 3000), (-300, 300)),), 0, 0, 10_000),
        mod_s.NeighborInterval("B", (_box_ring(mod_s, (5000, 6000), (-300, 300)),), 0, 0, 10_000),
    )
    rays = (
        mod_s.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=6),
        mod_s.RaySpec("r2", "C1", "R1", (0, 0), 0, (-1000, 0, 1000), weight_ulx=4),
    )
    return mod_s.UrgentScene(
        "run_scn", site, nbrs, (mod_s.FacadeCandidate("C1", (("R1", 5),)),), rays
    )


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
    assert full.queries_used == 2 and full.undecided_final == 0


def test_report_integrity_catches_false_valid_and_false_invalid() -> None:
    mod_s, mod_r, _ = _import_runner()
    fake = mod_r.TrialResult(
        "s1",
        "p",
        "h",
        mod_s.EvalMode.CERTIFY_CANDIDATES,
        mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY,
        None,
        2,
        2,
        1,
        1,
        None,
        mod_s.CertStatus.CERTIFIED_VALID,
        1,
        1,
        1,
        (),
    )
    assert mod_r.verify_report_integrity([fake]) == (1, 1, 1)


def test_tsv_replay_is_byte_stable() -> None:
    mod_s, mod_r, _ = _import_runner()
    scn, truth = _trial_pair(mod_s)
    s1 = mod_s.TrialSpec(mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY, 2)
    s2 = mod_s.TrialSpec(mod_s.EvalMode.FEASIBILITY_POOL, mod_s.PolicyKind.RANDOM, 2, seed=0)
    r1 = mod_r.run_trial(scn, truth, s1)
    r2 = mod_r.run_trial(scn, truth, s2)
    assert mod_r.format_results_tsv([r1, r2]) == mod_r.format_results_tsv([r2, r1])


def _run_corrupted(monkeypatch: pytest.MonkeyPatch, scn, truth, fake_k):
    mod_s, mod_r, _ = _import_runner()
    mod_g = importlib.import_module("tools.urgent0.geometry")
    monkeypatch.setattr(mod_g, "ray_neighbor_threshold_mm", lambda *_a, **_kw: fake_k)
    spec = mod_s.TrialSpec(
        mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.ACTIVE_HEIGHT_QUERY, 2
    )
    res = mod_r.run_trial(scn, truth, spec)
    return res.false_valid_total, res.false_invalid_total


def test_independent_judge_catches_corrupted_index(monkeypatch: pytest.MonkeyPatch) -> None:
    mod_s, _, _ = _import_runner()
    scn, _ = _trial_pair(mod_s)
    fv, fi = _run_corrupted(
        monkeypatch, scn, mod_s.TruthTable("run_scn", (("A", 9000), ("B", 9000))), None
    )
    assert fv > 0 and fi == 0


def test_two_simultaneous_false_errors_exact_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    mod_s, _, _ = _import_runner()
    site = mod_s.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)
    nbr = mod_s.NeighborInterval("A", (_box_ring(mod_s, (2000, 3000), (-300, 300)),), 0, 0, 10_000)
    c1, c2 = mod_s.FacadeCandidate("C1", (("R1", 5),)), mod_s.FacadeCandidate("C2", (("R1", 5),))
    r1 = mod_s.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    r2 = mod_s.RaySpec("r2", "C2", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    scn = mod_s.UrgentScene("two_err", site, (nbr,), (c1, c2), (r1, r2))
    assert _run_corrupted(monkeypatch, scn, mod_s.TruthTable("two_err", (("A", 9000),)), None) == (
        2,
        0,
    )
    assert _run_corrupted(monkeypatch, scn, mod_s.TruthTable("two_err", (("A", 0),)), 0) == (0, 2)


def test_full_oracle_on_already_known_neighbor() -> None:
    mod_s, mod_r, _ = _import_runner()
    site = mod_s.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)
    nbr = mod_s.NeighborInterval("K", (_box_ring(mod_s, (2000, 3000), (-300, 300)),), 0, 4000, 4000)
    ray = mod_s.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    scn = mod_s.UrgentScene(
        "known", site, (nbr,), (mod_s.FacadeCandidate("C1", (("R1", 5),)),), (ray,)
    )
    spec = mod_s.TrialSpec(mod_s.EvalMode.CERTIFY_CANDIDATES, mod_s.PolicyKind.FULL_ORACLE_QUERY, 1)
    res = mod_r.run_trial(scn, mod_s.TruthTable("known", (("K", 4000),)), spec)
    assert res.queries_used == 0 and res.undecided_final == 0


def _mini_bag_doc(id_prefix: str = "000") -> dict:
    polys = [
        (f"{id_prefix}1", [[[0, 0], [0, 6], [-6, 6], [-6, 0], [0, 0]]]),
        (f"{id_prefix}2", [[[2, 1], [5, 1], [5, 5], [2, 5], [2, 1]]]),
        (f"{id_prefix}3", [[[6, 1], [9, 1], [9, 5], [6, 5], [6, 1]]]),
    ]
    return {
        "type": "FeatureCollection",
        "links": [],
        "features": [
            {
                "type": "Feature",
                "properties": {"identificatie": bid, "status": "Pand in gebruik"},
                "geometry": {"type": "Polygon", "coordinates": coords},
            }
            for bid, coords in polys
        ],
    }


def _b3_feat(fid: str) -> dict:
    attrs = dict(
        identificatie=fid,
        b3_h_maaiveld=0.0,
        b3_h_dak_70p=10.0,
        b3_extrusie="standard",
        b3_pw_onvoldoende=False,
        b3_val3dity_lod12="[]",
        b3_kwaliteitsindicator=True,
    )
    return {"id": fid, "CityObjects": {fid: {"geometry": [{"lod": "1.2"}], "attributes": attrs}}}


def _mini_b3_doc(id_prefix: str = "000") -> dict:
    crs = "https://www.opengis.net/def/crs/EPSG/0/7415"
    meta = {
        "metadata": {"referenceSystem": crs},
        "transform": {"scale": [0.001, 0.001, 0.001], "translate": [0, 0, 0]},
    }
    feats = [_b3_feat(f"NL.IMBAG.Pand.{id_prefix}{i}") for i in (1, 2, 3)]
    return {
        "metadata": meta,
        "numberMatched": 3,
        "numberReturned": 3,
        "links": [],
        "features": feats,
    }


def _mini_dtm_bytes(
    size: int = 8, scale: float = 1.0, origin: tuple[float, float] = (-4.0, 4.0)
) -> bytes:
    buf = io.BytesIO()
    arr = numpy.full((size, size), 0.5, dtype=numpy.float32)
    tags = {
        33550: (scale, scale, 0.0),
        33922: (0.0, 0.0, 0.0, origin[0], origin[1], 0.0),
        42113: -9999.0,
    }
    Image.fromarray(arr, mode="F").save(buf, format="TIFF", tiffinfo=tags)
    return buf.getvalue()


def _mini_city_files(
    prefix: str, bad_bag: bool = False, id_prefix: str = "000"
) -> dict[str, bytes]:
    bag_bytes = b"{}" if bad_bag else json.dumps(_mini_bag_doc(id_prefix)).encode("utf-8")
    return {
        f"{prefix}/bag.geojson": bag_bytes,
        f"{prefix}/3dbag-1.json": json.dumps(_mini_b3_doc(id_prefix)).encode("utf-8"),
        f"{prefix}/dtm.tif": _mini_dtm_bytes(),
    }


def _pack_zip(
    path: Path, files: dict[str, bytes], meta_override: tuple[str, dict] = ("EXPLORATORY_ONLY", {})
) -> str:
    kind, sources = meta_override
    entries = [
        {"path": k, "sha256": hashlib.sha256(v).hexdigest(), "size": len(v)}
        for k, v in sorted(files.items())
    ]
    meta = json.dumps({"schema": 1, "kind": kind, "entries": entries, "sources": sources})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("manifest.json", meta.encode("utf-8"))
        for rel, content in files.items():
            archive.writestr(rel, content)
    raw = buf.getvalue()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def _three_city_files() -> dict[str, bytes]:
    return {
        k: v
        for city in ("delft", "amsterdam", "rotterdam")
        for k, v in _mini_city_files(f"{city}/A").items()
    }


def _run_audit_zip(mod_m, tmp_path: Path, tag: str, files: dict[str, bytes]):
    zp, out = tmp_path / f"{tag}.zip", tmp_path / f"{tag}_out"
    sha = _pack_zip(zp, files)
    rc = mod_m.main(["audit", "--snapshot", str(zp), "--sha256", sha, "--out", str(out)])
    return rc, out, json.loads((out / "audit.json").read_text(encoding="utf-8"))


def test_cli_audit_validate_and_partial_failure(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    files = _three_city_files()
    rc, out, _ = _run_audit_zip(mod_m, tmp_path, "mini", files)
    assert rc == 0 and (out / "results.tsv").is_file()
    assert mod_m.main(["validate", "--input", str(out / "audit.json")]) == 0
    bad_files = {**files, **_mini_city_files("amsterdam/A", bad_bag=True)}
    _, _, partial = _run_audit_zip(mod_m, tmp_path, "partial", bad_files)
    assert "amsterdam" in partial["failed_cities"]
    tsv_text = (out / "results.tsv").read_text(encoding="utf-8")
    assert "delft_A_" in tsv_text and "amsterdam_A_" in tsv_text and "rotterdam_A_" in tsv_text
    repo_manifest = Path(__file__).resolve().parents[2] / "docs" / "urgent0" / "manifest.json"
    assert mod_m.main(["validate", "--input", str(repo_manifest)]) == 0


def test_synthetic_zip_audit_cannot_grant_go(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    dtm_big = _mini_dtm_bytes(size=160, scale=0.5, origin=(-40.0, 40.0))
    files: dict[str, bytes] = {}
    for city in ("delft", "amsterdam", "rotterdam"):
        for tile, id_pref in (("A", "100"), ("B", "200"), ("C", "300"), ("D", "400")):
            chunk = _mini_city_files(f"{city}/{tile}", id_prefix=id_pref)
            chunk[f"{city}/{tile}/dtm.tif"] = dtm_big
            files.update(chunk)
    zp, out = tmp_path / "syn.zip", tmp_path / "syn_out"
    sha = _pack_zip(zp, files, ("GO", {"BAG": "test", "3DBAG": "test", "AHN": "test"}))
    mod_m.main(["audit", "--snapshot", str(zp), "--sha256", sha, "--out", str(out)])
    doc = json.loads((out / "audit.json").read_text(encoding="utf-8"))
    assert doc["decision"]["verdict"] == "NO_GO"
    assert "synthetic_physics_profile" in doc["decision"]["reasons"]
    assert mod_m.main(["validate", "--input", str(out / "audit.json")]) == 1


def test_cli_audit_corrupt_city_variants_return_1(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    base = _three_city_files()
    variants = [
        {k: v for k, v in base.items() if k != "amsterdam/A/bag.geojson"},
        {**base, "amsterdam/A/bag.geojson": b"{"},
        {**base, "amsterdam/A/dtm.tif": b"not_a_tiff"},
        {k: v for k, v in base.items() if not k.startswith("amsterdam/")},
    ]
    for idx, files in enumerate(variants):
        rc, _, doc = _run_audit_zip(mod_m, tmp_path, f"v_{idx}", files)
        assert rc == 1 and doc["run_phase"] == "failed" and "amsterdam" in doc["failed_cities"]
        assert {c["city"] for c in doc["cities"]} == {"delft", "rotterdam"}


def _assert_amsterdam_isolated(mod_m, tmp_path: Path, prefix: str, variants: list[dict]) -> None:
    for idx, files in enumerate(variants):
        rc, out, doc = _run_audit_zip(mod_m, tmp_path, f"{prefix}_{idx}", files)
        assert rc == 1 and doc["failed_cities"] == {"amsterdam": "urgent0_schema_invalid"}
        assert len(doc["cities"]) == 2
        tsv = (out / "results.tsv").read_text(encoding="utf-8")
        assert "delft_A_" in tsv and "rotterdam_A_" in tsv


def test_cli_audit_null_json_isolates_city(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    base = _three_city_files()
    null_b3 = _mini_b3_doc()
    null_b3["features"][0]["CityObjects"]["NL.IMBAG.Pand.0001"]["geometry"] = None
    variants = [
        {**base, "amsterdam/A/bag.geojson": b"null"},
        {**base, "amsterdam/A/bag.geojson": b'{"type":"FeatureCollection","features":[null]}'},
        {**base, "amsterdam/A/3dbag-1.json": json.dumps(null_b3).encode("utf-8")},
    ]
    _assert_amsterdam_isolated(mod_m, tmp_path, "n", variants)


def _malformed_amsterdam_variants(base: dict[str, bytes]) -> list[dict[str, bytes]]:
    geoms = (
        {"type": "Polygon", "coordinates": None},
        {"type": "Polygon", "coordinates": []},
        {"type": "MultiPolygon", "coordinates": [[]]},
        {"type": "Polygon", "coordinates": [[[0], [1, 0], [1, 1], [0, 0]]]},
        {"type": "Polygon", "coordinates": [[[0, 0], [1, 1]]]},
    )
    out = []
    for g in geoms:
        bag = _mini_bag_doc()
        bag["features"][0]["geometry"] = g
        out.append({**base, "amsterdam/A/bag.geojson": json.dumps(bag).encode("utf-8")})
    b3 = _mini_b3_doc()
    b3["features"][0]["CityObjects"]["NL.IMBAG.Pand.0001"]["attributes"]["b3_h_maaiveld"] = "oops"
    out.append({**base, "amsterdam/A/3dbag-1.json": json.dumps(b3).encode("utf-8")})
    return out


def test_cli_audit_malformed_coords_and_heights_isolate_city(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    _assert_amsterdam_isolated(
        mod_m, tmp_path, "m", _malformed_amsterdam_variants(_three_city_files())
    )


def test_cli_validate_rejects_string_bool_and_bad_audit_sha(tmp_path: Path) -> None:
    _, _, mod_m = _import_runner()
    bad_cfg = tmp_path / "bad_gate.json"
    bad_cfg.write_text(
        '{"cities": [], "as_of_utc": "2026-12-31T00:00:00Z", "has_digests": "false"}',
        encoding="utf-8",
    )
    assert mod_m.main(["validate", "--input", str(bad_cfg)]) == 1
    assert (
        mod_m.main(
            [
                "audit",
                "--snapshot",
                str(bad_cfg),
                "--sha256",
                "0" * 64,
                "--out",
                str(tmp_path / "o"),
            ]
        )
        == 1
    )


def test_cli_parse_failed_cities_fetch_online_and_main(monkeypatch: pytest.MonkeyPatch) -> None:
    mod_s, _, mod_m = _import_runner()
    sn = importlib.import_module("tools.urgent0.snapshot")
    assert mod_m._parse_failed_cities(["delft"]) == ("delft",)
    with pytest.raises(mod_s.UrgentRefusal) as err:
        mod_m._parse_failed_cities(123)
    assert err.value.code is mod_s.RefusalCode.SCHEMA_INVALID
    monkeypatch.setattr(
        mod_m, "https_transport", lambda u, _t: sn.FetchResponse(200, "application/json", b"{}", u)
    )
    assert mod_m.main(["fetch", "--online"]) == 0
    monkeypatch.setattr(sys, "argv", ["tools.urgent0", "fetch"])
    with pytest.raises(SystemExit) as ex:
        runpy.run_module("tools.urgent0", run_name="__main__")
    assert ex.value.code == 1


def test_direct_ray_and_snapshot_position_filters() -> None:
    mod_s, mod_r, _ = _import_runner()
    sn = importlib.import_module("tools.urgent0.snapshot")
    disk = mod_s.DiskSpec((0, 0), 40_000)
    box = _box_ring(mod_s, (2000, 3000), (-500, 500))
    r_h1 = mod_s.RaySpec("h", "C1", "R1", (0, 0), 500, (1000, 0, 0), 1)
    r_h2 = mod_s.RaySpec("h2", "C1", "R1", (0, 0), 2000, (1000, 0, 0), 1)
    r_v = mod_s.RaySpec("v", "C1", "R1", (0, 0), 0, (0, 0, 1000), 1)
    assert mod_r.direct_ray_hits_poly(r_h1, box, (0, 1000), disk)
    assert not mod_r.direct_ray_hits_poly(r_h2, box, (0, 1000), disk)
    assert not mod_r.direct_ray_hits_poly(r_v, box, (0, 1000), disk)
    bag = sn.decode_bag(json.dumps(_mini_bag_doc()).encode())
    b3_map = {
        r.bag_id: r for r in sn.decode_3dbag_pages([json.dumps(_mini_b3_doc()).encode()]).records
    }
    dtm = sn.decode_dtm_tiff(_mini_dtm_bytes())
    assert (
        sn._tile_positions(sn._DecodedTile("F", (100_000, 100_000), bag, b3_map, dtm), 40_000) == []
    )
    close_bag_doc = _mini_bag_doc()
    close_bag_doc["features"][1]["geometry"]["coordinates"] = [
        [[0.1, 1], [3, 1], [3, 5], [0.1, 5], [0.1, 1]]
    ]
    close_tile = sn._DecodedTile(
        "C", (0, 0), sn.decode_bag(json.dumps(close_bag_doc).encode()), b3_map, dtm
    )
    assert not any(
        p.host_id == "0001" and p.mx_half == 0 for p in sn._tile_positions(close_tile, 40_000)
    )


def test_build_scene_self_shadowing_returns_none() -> None:
    mod_s, _, _ = _import_runner()
    sn = importlib.import_module("tools.urgent0.snapshot")
    c_host = [
        (0, -4000),
        (6000, -4000),
        (6000, 4000),
        (4000, 4000),
        (4000, -2000),
        (0, -2000),
        (0, -4000),
    ]
    poly = mod_s.PolygonMM(tuple(mod_s.PointMM(x, y) for x, y in c_host))
    bmap = {"0001": sn.BagBuilding("0001", "Pand in gebruik", (poly,))}
    b3_map = {"0001": sn.Bag3DRecord("0001", 0, 10_000, 10_000, True)}
    pos = sn._TilePos("A", "0001", 0, 0, (0, 4000), (), True)
    assert sn._build_scene_from_pos(mod_s.CityId.DELFT, pos, bmap, b3_map) is None


def _imported_names(tree: ast.AST) -> list[str]:
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.append(node.module)
    return names


def test_ast_import_boundaries_and_cli_validate(tmp_path: Path) -> None:
    mod_s, _, mod_m = _import_runner()
    pkg = Path(__file__).resolve().parents[2] / "tools" / "urgent0"
    forbidden = ("genfacade", "tests", "lume", "urllib", "requests", "httpx")
    py_files = sorted(pkg.glob("*.py"))
    assert len(py_files) >= 6
    for path in py_files:
        for name in _imported_names(ast.parse(path.read_text(encoding="utf-8"))):
            assert not name.startswith(forbidden), f"{path.name}: {name}"
    cfg = tmp_path / "gate.json"
    cfg.write_text(
        '{"cities": [], "as_of_utc": "2026-12-31T00:00:00Z", "is_exploratory": true}',
        encoding="utf-8",
    )
    assert mod_m.main(["validate", "--input", str(cfg)]) == 0
    assert mod_s.AuditVerdict.EXPLORATORY_ONLY is not None


def test_urgent0_docs_and_national_system_scope_present() -> None:
    docs_dir = Path(__file__).resolve().parents[2] / "docs" / "urgent0"
    for name in ("protocol.md", "audit-20261231.md", "manifest.json", "results.tsv"):
        target = docs_dir / name
        assert target.is_file() and target.stat().st_size > 0, f"missing {target}"
    for name in ("protocol.md", "audit-20261231.md"):
        text = (docs_dir / name).read_text(encoding="utf-8")
        assert "Граница применимости" in text and "NYC OTI" in text and "OSM Overpass" in text
