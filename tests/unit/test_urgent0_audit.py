"""Тесты декодеров BAG/3DBAG, снимка, сети с таймаутами, автомата Run и Go/No-Go."""

from __future__ import annotations

import hashlib
import http.client
import importlib
import io
import json
import os
import socket
import zipfile
from dataclasses import asdict, replace
from decimal import Decimal
from pathlib import Path

import pytest
from PIL import Image


def _load_audit_mods():
    try:
        schema = importlib.import_module("tools.urgent0.schema")
        snapshot = importlib.import_module("tools.urgent0.snapshot")
        runner = importlib.import_module("tools.urgent0.runner")
    except ModuleNotFoundError as exc:
        pytest.fail(f"gf866: urgent0.audit contract missing ({exc.name})")
    return schema, snapshot, runner


def _make_zip_bytes(
    files: dict[str, bytes], manifest_override: dict | None = None
) -> tuple[bytes, str]:
    entries = [
        {
            "path": name,
            "sha256": hashlib.sha256(body).hexdigest(),
            "size": len(body),
            "status": 200,
            "content_type": "application/json",
        }
        for name, body in sorted(files.items())
    ]
    manifest = manifest_override or {"schema": 1, "kind": "EXPLORATORY_ONLY", "entries": entries}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest).encode("utf-8"))
        for name, body in files.items():
            zf.writestr(name, body)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest()


def _b3_page(fid: str, heights: tuple[float, float], meta_extra: dict, links: list) -> bytes:
    crs = "https://www.opengis.net/def/crs/EPSG/0/7415"
    attrs = {
        "b3_h_maaiveld": heights[0],
        "b3_h_dak_70p": heights[1],
        "b3_extrusie": "standard",
        "b3_pw_onvoldoende": False,
        "b3_val3dity_lod12": "[]",
        "b3_kwaliteitsindicator": meta_extra.get("quality", False),
    }
    doc = {
        "metadata": {
            "metadata": {"referenceSystem": meta_extra.get("crs", crs)},
            "transform": {"scale": [0.001, 0.001, 0.001], "translate": [0.0, 0.0, 0.0]},
        },
        "numberMatched": meta_extra.get("matched", 2),
        "numberReturned": meta_extra.get("returned", 1),
        "links": links,
        "features": [
            {
                "id": f"NL.IMBAG.Pand.{fid}",
                "CityObjects": {
                    f"NL.IMBAG.Pand.{fid}": {"attributes": attrs, "geometry": [{"lod": "1.2"}]},
                    f"NL.IMBAG.Pand.{fid}-0": {"attributes": {}},
                },
            }
        ],
    }
    return json.dumps(doc).encode("utf-8")


def _bag_feature(bag_id: str, status: str, x0: int) -> dict:
    return {
        "type": "Feature",
        "properties": {"identificatie": bag_id, "status": status},
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[x0, 0], [x0 + 10, 0], [x0 + 10, 10], [x0, 10], [x0, 0]]],
        },
    }


def test_bag_join_leading_zeros_and_3dbag_pagination() -> None:
    schema, snapshot, _ = _load_audit_mods()
    feats = [
        _bag_feature("0050310000001", "Pand in gebruik", 0),
        _bag_feature("0050310000002", "Bouw gestart", 20),
    ]
    bag = snapshot.decode_bag(json.dumps({"type": "FeatureCollection", "features": feats}).encode())
    assert len(bag.active) == 1 and bag.active[0].bag_id == "0050310000001"
    assert dict(bag.inactive_counts)["Bouw gestart"] == 1
    p1 = _b3_page(
        "0050310000001",
        (1.0, 11.0),
        {"quality": False},
        [{"rel": "next", "href": "https://archive.3dbag.nl/next?offset=1"}],
    )
    p2 = _b3_page("0050310000009", (0.5, 8.5), {"quality": True}, [])
    by_id = {rec.bag_id: rec for rec in snapshot.decode_3dbag_pages([p1, p2]).records}
    assert by_id["0050310000001"].height_mm == 10_000
    assert by_id["0050310000009"].quality_flag
    with pytest.raises(schema.UrgentRefusal) as err:
        snapshot.decode_3dbag_pages([p1])
    assert err.value.code is schema.RefusalCode.PAGINATION_INCOMPLETE


def _write_and_read_zip(
    snapshot, path: Path, files: dict[str, bytes], manifest: dict | None = None
):
    raw, sha = _make_zip_bytes(files, manifest)
    path.write_bytes(raw)
    return snapshot.read_snapshot(path, sha)


def test_snapshot_verifies_every_byte_and_rejects_zip_slip(tmp_path: Path) -> None:
    schema, snapshot, _ = _load_audit_mods()
    zp = tmp_path / "ok.zip"
    manifest, payload = _write_and_read_zip(snapshot, zp, {"delft/A/bag.geojson": b"{}"})
    assert manifest.kind is schema.AuditVerdict.EXPLORATORY_ONLY
    assert payload["delft/A/bag.geojson"] == b"{}"
    with pytest.raises(schema.UrgentRefusal) as err:
        snapshot.read_snapshot(zp, "0" * 64)
    assert err.value.code is schema.RefusalCode.DIGEST_MISMATCH
    bad_ent = {"path": "delft/A/bag.geojson", "sha256": "f" * 64, "size": 2}
    bad_m = {"schema": 1, "kind": "EXPLORATORY_ONLY", "entries": [bad_ent]}
    with pytest.raises(schema.UrgentRefusal) as err2:
        _write_and_read_zip(snapshot, tmp_path / "bad.zip", {"delft/A/bag.geojson": b"{}"}, bad_m)
    assert err2.value.code is schema.RefusalCode.DIGEST_MISMATCH
    with pytest.raises(schema.UrgentRefusal) as err3:
        _write_and_read_zip(snapshot, tmp_path / "slip.zip", {"../evil.json": b"{}"})
    assert err3.value.code is schema.RefusalCode.SCHEMA_INVALID


def _assert_fetch_code(schema, snapshot, args: tuple, code) -> None:
    req, transport, clock = args
    with pytest.raises(schema.UrgentRefusal) as err:
        snapshot.fetch_url(req, transport, clock)
    assert err.value.code is code


def test_offline_blocks_network_and_fetch_refuses(monkeypatch: pytest.MonkeyPatch) -> None:
    schema, snapshot, _ = _load_audit_mods()
    monkeypatch.setattr(socket, "create_connection", lambda *_a, **_k: pytest.fail("net"))
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_a, **_k: pytest.fail("dns"))
    req = snapshot.FetchRequest("https://api.3dbag.nl/test", ("api.3dbag.nl",), deadline_s=5.0)
    t_now, calls = [0.0], []

    def _t406(_u, _t):
        calls.append(1)
        return snapshot.FetchResponse(406, "text/html", b"<html>x</html>", req.url)

    _assert_fetch_code(
        schema, snapshot, (req, _t406, lambda: t_now[0]), schema.RefusalCode.ACCESS_DENIED
    )
    assert len(calls) == 1
    r429 = lambda _u, _t: snapshot.FetchResponse(429, "text/plain", b"x", req.url)  # noqa: E731
    red = lambda _u, _t: snapshot.FetchResponse(200, "text/plain", b"x", "https://evil.test/x")  # noqa: E731
    _assert_fetch_code(
        schema, snapshot, (req, r429, lambda: t_now[0]), schema.RefusalCode.RATE_LIMITED
    )
    _assert_fetch_code(
        schema, snapshot, (req, red, lambda: t_now[0]), schema.RefusalCode.ACCESS_DENIED
    )

    def _slow(_u, _t):
        t_now[0] += 10.0
        raise TimeoutError("slow")

    _assert_fetch_code(schema, snapshot, (req, _slow, lambda: t_now[0]), schema.RefusalCode.TIMEOUT)


def test_run_phase_transition_matrix() -> None:
    schema, snapshot, _ = _load_audit_mods()
    rec = snapshot.RunRecord("run1", schema.RunPhase.INIT)
    rec_run = snapshot.advance(rec, schema.RunPhase.RUNNING)
    rec_ok = snapshot.advance(rec_run, schema.RunPhase.SUCCEEDED)
    assert rec_run.phase is schema.RunPhase.RUNNING
    assert rec_ok.phase is schema.RunPhase.SUCCEEDED
    for bad_target in (
        schema.RunPhase.INIT,
        schema.RunPhase.RUNNING,
        schema.RunPhase.FAILED,
        schema.RunPhase.TIMED_OUT,
    ):
        with pytest.raises(schema.UrgentRefusal) as err:
            snapshot.advance(rec_ok, bad_target)
        assert err.value.code is schema.RefusalCode.PHASE_INVALID
    with pytest.raises(schema.UrgentRefusal) as err_skip:
        snapshot.advance(rec, schema.RunPhase.SUCCEEDED)
    assert err_skip.value.code is schema.RefusalCode.PHASE_INVALID


def _valid_city(schema, snapshot, city):
    return snapshot.CityAuditMetrics(
        city=city,
        tile_count=12,
        unique_neighbors_total=100,
        unique_neighbors_with_height=95,
        pair_total=200,
        pair_with_height=190,
        positions_total=20,
        positions_complete_40m=15,
        positions_with_dtm3=19,
        hosts_complete=10,
        tiles_with_complete_hosts=3,
        overlap_scenes=1,
        undecided_hosts=5,
    )


def _base_gate(schema, snapshot, runner):
    cities = tuple(
        _valid_city(schema, snapshot, c)
        for c in (schema.CityId.DELFT, schema.CityId.AMSTERDAM, schema.CityId.ROTTERDAM)
    )
    return runner.AuditGateInput(
        cities=cities,
        as_of_utc="2026-12-31T23:59:59Z",
        has_attribution=True,
        has_digests=True,
        has_pagination_check=True,
        has_geo_check=True,
        has_all_truth_complete=True,
        all_six_policies_run=True,
        has_both_signs=True,
        false_valid_total=0,
        false_invalid_total=0,
        unresolved_at_full_budget=0,
        is_reproducible=True,
        is_exploratory=False,
        trials_count=180,
        physics_version="lume2-ray-v1",
    )


def test_decide_audit_requires_whitelisted_physics_version() -> None:
    schema, snapshot, runner = _load_audit_mods()
    base = _base_gate(schema, snapshot, runner)
    no_ver_kwargs = {
        k: getattr(base, k) for k in base.__dataclass_fields__ if k != "physics_version"
    }
    cases = [
        runner.AuditGateInput(**no_ver_kwargs),
        *(
            replace(base, physics_version=v)
            for v in ("  ", "probe-3ray-synthetic ", "not-a-profile")
        ),
    ]
    for gate in cases:
        decision = runner.decide_audit(gate)
        assert decision.verdict is schema.AuditVerdict.NO_GO
        assert "synthetic_physics_profile" in decision.reasons


def test_go_no_go_boundary_and_deadline() -> None:
    schema, snapshot, runner = _load_audit_mods()
    base = _base_gate(schema, snapshot, runner)
    cities, ng, exp = base.cities, schema.AuditVerdict.NO_GO, schema.AuditVerdict.EXPLORATORY_ONLY
    assert runner.decide_audit(base).verdict is schema.AuditVerdict.GO
    c94 = (replace(cities[0], unique_neighbors_with_height=94), *cities[1:])
    c00 = (
        replace(cities[0], unique_neighbors_total=0, unique_neighbors_with_height=0),
        *cities[1:],
    )
    d18 = (replace(cities[0], positions_with_dtm3=18), *cities[1:])
    cases = (
        (replace(base, as_of_utc="2027-01-01T00:00:00Z"), ng),
        (replace(base, cities=c94), ng),
        (replace(base, cities=(cities[0], cities[0], cities[2])), ng),
        (replace(base, cities=c00), ng),
        (replace(base, is_exploratory=True), exp),
        (replace(base, kind=exp), exp),
        (replace(base, false_valid_total=1), ng),
        (replace(base, cities=d18), ng),
    )
    for gate, expected in cases:
        assert runner.decide_audit(gate).verdict is expected


def test_decide_audit_invariants_and_none_trials() -> None:
    schema, snapshot, runner = _load_audit_mods()
    base = _base_gate(schema, snapshot, runner)
    bad_city = replace(base.cities[0], positions_complete_40m=1)
    with pytest.raises(schema.UrgentRefusal) as err_cnt:
        runner.decide_audit(replace(base, cities=(bad_city, *base.cities[1:])))
    assert err_cnt.value.code is schema.RefusalCode.SCHEMA_INVALID
    assert (
        runner.decide_audit(replace(base, trials_count=None)).verdict is not schema.AuditVerdict.GO
    )
    for patch in (
        {"hosts_complete": 9},
        {"tiles_with_complete_hosts": 2},
        {"overlap_scenes": 0},
        {"undecided_hosts": 4},
    ):
        mut = replace(base.cities[0], **patch)
        assert (
            runner.decide_audit(replace(base, cities=(mut, *base.cities[1:]))).verdict
            is schema.AuditVerdict.NO_GO
        )


def _append_zip_entry(raw_zip: bytes, name: str, body: bytes) -> tuple[bytes, str]:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as out_zf, zipfile.ZipFile(io.BytesIO(raw_zip)) as in_zf:
        for info in in_zf.infolist():
            out_zf.writestr(info.filename, in_zf.read(info.filename))
        out_zf.writestr(name, body)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest()


def test_zip_duplicates_extra_files_and_empty_json_refused(tmp_path: Path) -> None:
    schema, snapshot, _ = _load_audit_mods()
    raw_dup, _ = _make_zip_bytes({"x.json": b"{}"})
    dup_bytes, dup_sha = _append_zip_entry(raw_dup, "x.json", b"{}")
    dup_path = tmp_path / "dup.zip"
    dup_path.write_bytes(dup_bytes)
    with pytest.raises(schema.UrgentRefusal) as err_dup:
        snapshot.read_snapshot(dup_path, dup_sha)
    assert err_dup.value.code is schema.RefusalCode.ID_CONFLICT
    raw_ex, _ = _make_zip_bytes({"a.json": b"{}"})
    ex_bytes, ex_sha = _append_zip_entry(raw_ex, "extra.json", b"{}")
    ex_path = tmp_path / "extra.zip"
    ex_path.write_bytes(ex_bytes)
    with pytest.raises(schema.UrgentRefusal) as err_ex:
        snapshot.read_snapshot(ex_path, ex_sha)
    assert err_ex.value.code is schema.RefusalCode.SCHEMA_INVALID
    for fn in (snapshot.decode_bag, lambda b: snapshot.decode_3dbag_pages([b])):
        with pytest.raises(schema.UrgentRefusal) as err_j:
            fn(b"{}")
        assert err_j.value.code is schema.RefusalCode.SCHEMA_INVALID


def test_fetch_html_size_cap_and_offline_cli() -> None:
    schema, snapshot, _ = _load_audit_mods()
    cli = importlib.import_module("tools.urgent0.__main__")
    req = snapshot.FetchRequest("https://api.3dbag.nl/test", ("api.3dbag.nl",), deadline_s=5.0)
    http_req = snapshot.FetchRequest("http://api.3dbag.nl/t", ("api.3dbag.nl",), 5.0)
    rc, ticks = schema.RefusalCode, iter([0.0, 6.0])
    f_resp = lambda st, ct, body: lambda _u, _t: snapshot.FetchResponse(st, ct, body, req.url)  # noqa: E731
    cases = (
        (req, f_resp(200, "text/html", b"<html>x</html>"), lambda: 0.0, rc.ACCESS_DENIED),
        (
            req,
            f_resp(200, "application/json", b"x" * (16_777_216 + 1)),
            lambda: 0.0,
            rc.SCHEMA_INVALID,
        ),
        (http_req, lambda _u, _t: None, lambda: 0.0, rc.ACCESS_DENIED),
        (req, f_resp(500, "application/json", b"{}"), lambda: 0.0, rc.HOST_UNREACHABLE),
        (req, f_resp(200, "application/json", b"{}"), lambda: next(ticks), rc.TIMEOUT),
    )
    for r, tr, clk, code in cases:
        _assert_fetch_code(schema, snapshot, (r, tr, clk), code)
    assert cli.main(["fetch"]) == 1


def _assert_b3_schema_err(schema, snapshot, raws: tuple[bytes, ...]) -> None:
    for raw in raws:
        with pytest.raises(schema.UrgentRefusal) as err:
            snapshot.decode_3dbag_pages([raw])
        assert err.value.code is schema.RefusalCode.SCHEMA_INVALID


def test_3dbag_crs_lod12_and_bag_number_returned_refused() -> None:
    schema, snapshot, _ = _load_audit_mods()
    bad_crs = _b3_page(
        "0001", (0.0, 5.0), {"crs": "https://www.opengis.net/def/crs/EPSG/0/4326", "matched": 1}, []
    )
    no_lod = json.loads(_b3_page("0001", (0.0, 5.0), {"matched": 1}, []).decode())
    no_lod["features"][0]["CityObjects"]["NL.IMBAG.Pand.0001"]["geometry"] = []
    _assert_b3_schema_err(schema, snapshot, (bad_crs, json.dumps(no_lod).encode()))
    bad_bag = json.dumps(
        {"type": "FeatureCollection", "links": [], "numberReturned": 99, "features": []}
    ).encode()
    with pytest.raises(schema.UrgentRefusal) as err_bag:
        snapshot.decode_bag(bad_bag)
    assert err_bag.value.code is schema.RefusalCode.PAGINATION_INCOMPLETE


def test_3dbag_strict_crs_lod12_and_page_returned() -> None:
    schema, snapshot, _ = _load_audit_mods()
    no_crs = json.loads(_b3_page("0001", (0.0, 5.0), {"matched": 1}, []).decode())
    del no_crs["metadata"]["metadata"]["referenceSystem"]
    spoof_crs = _b3_page("0001", (0.0, 5.0), {"crs": "EPSG:17415", "matched": 1}, [])
    no_geom = json.loads(_b3_page("0001", (0.0, 5.0), {"matched": 1}, []).decode())
    del no_geom["features"][0]["CityObjects"]["NL.IMBAG.Pand.0001"]["geometry"]
    _assert_b3_schema_err(
        schema,
        snapshot,
        (json.dumps(no_crs).encode(), spoof_crs, json.dumps(no_geom).encode(), b"null"),
    )
    p1 = _b3_page(
        "0001", (0.0, 5.0), {"matched": 2, "returned": 2}, [{"rel": "next", "href": "https://x/2"}]
    )
    p2 = _b3_page("0002", (0.0, 5.0), {"matched": 2, "returned": 0}, [])
    with pytest.raises(schema.UrgentRefusal) as err_ret:
        snapshot.decode_3dbag_pages([p1, p2])
    assert err_ret.value.code is schema.RefusalCode.PAGINATION_INCOMPLETE
    no_ret = json.loads(_b3_page("0001", (0.0, 5.0), {"matched": 1}, []).decode())
    del no_ret["numberReturned"]
    with pytest.raises(schema.UrgentRefusal) as err_miss:
        snapshot.decode_3dbag_pages([json.dumps(no_ret).encode()])
    assert err_miss.value.code in (
        schema.RefusalCode.SCHEMA_INVALID,
        schema.RefusalCode.PAGINATION_INCOMPLETE,
    )


def _passing_gate_json() -> dict:
    schema, snapshot, runner = _load_audit_mods()
    doc = asdict(_base_gate(schema, snapshot, runner))
    doc["cities"] = [{**c, "city": c["city"].value} for c in doc["cities"]]
    doc["kind"] = "GO"
    doc["run_phase"] = "succeeded"
    doc["failed_cities"] = {}
    doc["physics_version"] = "lume2-ray-v1"
    doc["sources"] = {"BAG": "Kadaster", "3DBAG": "3DGI", "AHN": "PDOK"}
    return doc


def _assert_validate_all_fail(tmp_path: Path, prefix: str, docs: list[dict]) -> None:
    cli = importlib.import_module("tools.urgent0.__main__")
    for idx, doc in enumerate(docs):
        cfg = tmp_path / f"{prefix}_{idx}.json"
        cfg.write_text(json.dumps(doc), encoding="utf-8")
        assert cli.main(["validate", "--input", str(cfg)]) == 1


def test_validate_four_false_go_counterexamples(tmp_path: Path) -> None:
    cli = importlib.import_module("tools.urgent0.__main__")
    base = _passing_gate_json()
    ok_p = tmp_path / "ok.json"
    ok_p.write_text(json.dumps(base), encoding="utf-8")
    assert cli.main(["validate", "--input", str(ok_p)]) == 0
    drop = ("false_valid_total", "false_invalid_total", "unresolved_at_full_budget")
    cases = [
        {**base, "trials_count": 0},
        {**base, "run_phase": "failed", "failed_cities": {"amsterdam": "urgent0_schema_invalid"}},
        {k: v for k, v in base.items() if k not in drop},
        {
            **base,
            "cities": [
                {**base["cities"][0], "pair_total": 0, "pair_with_height": 0},
                *base["cities"][1:],
            ],
        },
    ]
    _assert_validate_all_fail(tmp_path, "case", cases)


def test_validate_rejects_synthetic_and_inconsistent_counters(tmp_path: Path) -> None:
    base = _passing_gate_json()
    cases = [
        {**base, "physics_version": "probe-3ray-synthetic"},
        {**base, "physics_version": "probe-3ray-synthetic "},
        {**base, "physics_version": "not-a-profile"},
        {k: v for k, v in base.items() if k != "physics_version"},
        {**base, "physics_version": ""},
        {k: v for k, v in base.items() if k != "sources"},
        {**base, "trials_count": 1},
        {**base, "cities": [{**base["cities"][0], "pair_with_height": 0}, *base["cities"][1:]]},
    ]
    _assert_validate_all_fail(tmp_path, "syn", cases)


def _fake_https_factory(log: list[str]):
    class _Resp:
        status = 200
        read = lambda self, _n: b"{}"  # noqa: E731
        getheader = lambda self, n, d="": "application/json" if n == "Content-Type" else d  # noqa: E731

    class _Conn:
        def __init__(self, _h: str, timeout: float) -> None:
            log.append(f"init:{timeout}")

        request = lambda self, m, p: log.append(f"{m}:{p}")  # noqa: E731
        getresponse = lambda self: (log.append("resp"), _Resp())[1]  # noqa: E731
        close = lambda self: log.append("close")  # noqa: E731

    return _Conn


def test_round_mm_fetch_happy_and_https_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    schema, snapshot, _ = _load_audit_mods()
    for bad in (True, Decimal("NaN")):
        with pytest.raises(schema.UrgentRefusal) as err:
            snapshot._round_mm(bad)
        assert err.value.code is schema.RefusalCode.SCHEMA_INVALID
    req = snapshot.FetchRequest("https://api.3dbag.nl/ok", ("api.3dbag.nl",), deadline_s=5.0)
    ok_t = lambda _u, _t: snapshot.FetchResponse(200, "application/json", b"{}", req.url)  # noqa: E731
    assert snapshot.fetch_url(req, ok_t, lambda: 0.0).status == 200
    bad_h = snapshot.FetchRequest("https://evil.test/x", ("api.3dbag.nl",), 5.0)
    zero_d = snapshot.FetchRequest(req.url, ("api.3dbag.nl",), 0.0)
    _assert_fetch_code(
        schema, snapshot, (bad_h, ok_t, lambda: 0.0), schema.RefusalCode.ACCESS_DENIED
    )
    _assert_fetch_code(schema, snapshot, (zero_d, ok_t, lambda: 0.0), schema.RefusalCode.TIMEOUT)
    log: list[str] = []
    monkeypatch.setattr(http.client, "HTTPSConnection", _fake_https_factory(log))
    got = snapshot.https_transport("https://api.3dbag.nl/items", 3.0)
    assert got.status == 200 and log == ["init:3.0", "GET:/items", "resp", "close"]


def test_zip_safety_extra_branches(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    schema, snapshot, _ = _load_audit_mods()
    with pytest.raises(schema.UrgentRefusal) as err_miss:
        snapshot.read_snapshot(tmp_path / "nope.zip", "0" * 64)
    assert err_miss.value.code is schema.RefusalCode.MISSING_FILE
    with pytest.raises(schema.UrgentRefusal) as err_abs:
        snapshot._check_zip_path("/abs/path")
    assert err_abs.value.code is schema.RefusalCode.SCHEMA_INVALID
    dup = {"path": "a.json", "sha256": hashlib.sha256(b"{}").hexdigest(), "size": 2}
    meta_d = {"schema": 1, "kind": "EXPLORATORY_ONLY", "entries": [dup, dup]}
    meta_m = {"schema": 1, "kind": "EXPLORATORY_ONLY", "entries": [dup]}
    for fname, files, meta, code in (
        ("dup_m.zip", {"a.json": b"{}"}, meta_d, schema.RefusalCode.ID_CONFLICT),
        ("miss_e.zip", {}, meta_m, schema.RefusalCode.MISSING_FILE),
    ):
        with pytest.raises(schema.UrgentRefusal) as err:
            _write_and_read_zip(snapshot, tmp_path / fname, files, meta)
        assert err.value.code is code
    monkeypatch.setattr(snapshot, "_MAX_ZIP_BYTES", 10)
    with pytest.raises(schema.UrgentRefusal) as err_cap:
        _write_and_read_zip(snapshot, tmp_path / "cap.zip", {"a.json": b"x" * 20})
    assert err_cap.value.code is schema.RefusalCode.SCHEMA_INVALID


def _fc_bytes(feats: list[dict], **kw) -> bytes:
    return json.dumps({"type": "FeatureCollection", "features": feats, **kw}).encode()


def test_bag_decode_edge_branches() -> None:
    schema, snapshot, _ = _load_audit_mods()
    ring = [[[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]]]
    mp = {
        "type": "Feature",
        "properties": {"identificatie": "001", "status": "Pand in gebruik"},
        "geometry": {"type": "MultiPolygon", "coordinates": ring},
    }
    assert len(snapshot.decode_bag(_fc_bytes([mp])).active) == 1
    pt = {
        **_bag_feature("002", "Pand in gebruik", 0),
        "geometry": {"type": "Point", "coordinates": [0, 0]},
    }
    f1 = _bag_feature("003", "Pand in gebruik", 0)
    bad = (
        (_fc_bytes([pt]), schema.RefusalCode.SCHEMA_INVALID),
        (_fc_bytes([], links=[{"rel": "next"}]), schema.RefusalCode.PAGINATION_INCOMPLETE),
        (_fc_bytes([_bag_feature("", "Pand in gebruik", 0)]), schema.RefusalCode.SCHEMA_INVALID),
        (_fc_bytes([f1, f1]), schema.RefusalCode.ID_CONFLICT),
    )
    for raw, code in bad:
        with pytest.raises(schema.UrgentRefusal) as err:
            snapshot.decode_bag(raw)
        assert err.value.code is code


def _mk_b3_feat(attrs: dict) -> dict:
    return {"id": "NL.IMBAG.Pand.1", "CityObjects": {"NL.IMBAG.Pand.1": {"attributes": attrs}}}


def test_3dbag_pages_empty_dup_and_png_dtm() -> None:
    schema, snapshot, _ = _load_audit_mods()
    p1 = _b3_page("0001", (0.0, 5.0), {"matched": 2}, [{"rel": "next", "href": "https://x/2"}])
    for pages, code in (
        ([], schema.RefusalCode.PAGINATION_INCOMPLETE),
        ([p1, p1], schema.RefusalCode.ID_CONFLICT),
    ):
        with pytest.raises(schema.UrgentRefusal) as err:
            snapshot.decode_3dbag_pages(pages)
        assert err.value.code is code
    png = io.BytesIO()
    Image.new("RGB", (2, 2)).save(png, format="PNG")
    with pytest.raises(schema.UrgentRefusal) as err_png:
        snapshot.decode_dtm_tiff(png.getvalue())
    assert err_png.value.code is schema.RefusalCode.SCHEMA_INVALID


def test_3dbag_record_filter_branches() -> None:
    schema, snapshot, _ = _load_audit_mods()
    assert snapshot._extract_3dbag_record({"id": "Other.1"}) is None
    with pytest.raises(schema.UrgentRefusal) as err_id:
        snapshot._extract_3dbag_record(_mk_b3_feat({"identificatie": "NL.IMBAG.Pand.2"}))
    assert err_id.value.code is schema.RefusalCode.ID_CONFLICT
    ok = dict(
        b3_extrusie="standard",
        b3_pw_onvoldoende=False,
        b3_val3dity_lod12="[]",
        b3_h_maaiveld=1.0,
        b3_h_dak_70p=5.0,
    )
    for patch in (
        {"b3_extrusie": "other"},
        {"b3_val3dity_lod12": "[1]"},
        {"b3_h_dak_70p": None},
        {"b3_h_dak_70p": 1.0},
    ):
        assert snapshot._extract_3dbag_record(_mk_b3_feat({**ok, **patch})) is None


def test_write_atomic_text_cleans_temp_on_replace_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, _, runner = _load_audit_mods()

    def _boom(_src: str, _dst: Path) -> None:
        raise OSError("replace failed")

    monkeypatch.setattr(os, "replace", _boom)
    target = tmp_path / "atomic.txt"
    with pytest.raises(OSError, match="replace failed"):
        runner.write_atomic_text(target, "data")
    assert not target.exists() and list(tmp_path.glob(".urgent0-*.tmp")) == []
