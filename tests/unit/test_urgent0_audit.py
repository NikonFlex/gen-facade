"""Тесты декодеров BAG/3DBAG, снимка, сети с таймаутами, автомата Run и Go/No-Go."""

from __future__ import annotations

import hashlib
import importlib
import io
import json
import socket
import zipfile
from pathlib import Path

import pytest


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
    entries = []
    for name, body in sorted(files.items()):
        entries.append(
            {
                "path": name,
                "sha256": hashlib.sha256(body).hexdigest(),
                "size": len(body),
                "status": 200,
                "content_type": "application/json",
            }
        )
    manifest = (
        manifest_override
        if manifest_override is not None
        else {"schema": 1, "kind": "EXPLORATORY_ONLY", "entries": entries}
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest).encode("utf-8"))
        for name, body in files.items():
            zf.writestr(name, body)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest()


def test_bag_join_leading_zeros_and_3dbag_pagination() -> None:
    schema, snapshot, _ = _load_audit_mods()
    bag_raw = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"identificatie": "0050310000001", "status": "Pand in gebruik"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {"identificatie": "0050310000002", "status": "Bouw gestart"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[20, 0], [30, 0], [30, 10], [20, 10], [20, 0]]],
                    },
                },
            ],
        }
    ).encode("utf-8")
    bag = snapshot.decode_bag(bag_raw)
    assert len(bag.active) == 1
    assert bag.active[0].bag_id == "0050310000001"
    assert dict(bag.inactive_counts)["Bouw gestart"] == 1
    # 3DBAG с разными transform и пагинацией 100 + 1
    page1 = json.dumps(
        {
            "metadata": {
                "transform": {"scale": [0.001, 0.001, 0.001], "translate": [0.0, 0.0, 0.0]}
            },
            "numberMatched": 2,
            "numberReturned": 1,
            "links": [{"rel": "next", "href": "https://archive.3dbag.nl/next?offset=1"}],
            "features": [
                {
                    "id": "NL.IMBAG.Pand.0050310000001",
                    "CityObjects": {
                        "NL.IMBAG.Pand.0050310000001": {
                            "attributes": {
                                "b3_h_maaiveld": 1.0,
                                "b3_h_dak_70p": 11.0,
                                "b3_extrusie": "standard",
                                "b3_pw_onvoldoende": False,
                                "b3_val3dity_lod12": "[]",
                                "b3_kwaliteitsindicator": False,
                            }
                        },
                        "NL.IMBAG.Pand.0050310000001-0": {"attributes": {}},
                    },
                }
            ],
        }
    ).encode("utf-8")
    page2 = json.dumps(
        {
            "metadata": {
                "transform": {"scale": [0.001, 0.001, 0.001], "translate": [10.0, 0.0, 0.0]}
            },
            "numberMatched": 2,
            "numberReturned": 1,
            "links": [],
            "features": [
                {
                    "id": "NL.IMBAG.Pand.0050310000009",
                    "CityObjects": {
                        "NL.IMBAG.Pand.0050310000009": {
                            "attributes": {
                                "b3_h_maaiveld": 0.5,
                                "b3_h_dak_70p": 8.5,
                                "b3_extrusie": "standard",
                                "b3_pw_onvoldoende": False,
                                "b3_val3dity_lod12": "[]",
                                "b3_kwaliteitsindicator": True,
                            }
                        }
                    },
                }
            ],
        }
    ).encode("utf-8")
    decoded = snapshot.decode_3dbag_pages([page1, page2])
    assert len(decoded.records) == 2
    by_id = {rec.bag_id: rec for rec in decoded.records}
    assert by_id["0050310000001"].height_mm == 10_000
    assert by_id["0050310000009"].quality_flag
    # Неполная пагинация обязана отказать
    with pytest.raises(schema.UrgentRefusal) as err:
        snapshot.decode_3dbag_pages([page1])
    assert err.value.code is schema.RefusalCode.PAGINATION_INCOMPLETE


def test_snapshot_verifies_every_byte_and_rejects_zip_slip(tmp_path: Path) -> None:
    schema, snapshot, _ = _load_audit_mods()
    raw_ok, sha_ok = _make_zip_bytes({"delft/A/bag.geojson": b"{}"})
    zp = tmp_path / "ok.zip"
    zp.write_bytes(raw_ok)
    manifest, payload = snapshot.read_snapshot(zp, sha_ok)
    assert manifest.kind is schema.AuditVerdict.EXPLORATORY_ONLY
    assert payload["delft/A/bag.geojson"] == b"{}"
    # Битый внешний sha
    with pytest.raises(schema.UrgentRefusal) as err:
        snapshot.read_snapshot(zp, "0" * 64)
    assert err.value.code is schema.RefusalCode.DIGEST_MISMATCH
    # Битый внутренний sha
    bad_raw, bad_sha = _make_zip_bytes(
        {"delft/A/bag.geojson": b"{}"},
        manifest_override={
            "schema": 1,
            "kind": "EXPLORATORY_ONLY",
            "entries": [
                {
                    "path": "delft/A/bag.geojson",
                    "sha256": "f" * 64,
                    "size": 2,
                    "status": 200,
                    "content_type": "application/json",
                }
            ],
        },
    )
    bp = tmp_path / "bad.zip"
    bp.write_bytes(bad_raw)
    with pytest.raises(schema.UrgentRefusal) as err2:
        snapshot.read_snapshot(bp, bad_sha)
    assert err2.value.code is schema.RefusalCode.DIGEST_MISMATCH
    # Zip-slip путь
    slip_raw, slip_sha = _make_zip_bytes({"../evil.json": b"{}"})
    sp = tmp_path / "slip.zip"
    sp.write_bytes(slip_raw)
    with pytest.raises(schema.UrgentRefusal) as err3:
        snapshot.read_snapshot(sp, slip_sha)
    assert err3.value.code is schema.RefusalCode.SCHEMA_INVALID


def test_offline_blocks_network_and_fetch_refuses_access_or_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    schema, snapshot, _ = _load_audit_mods()

    def _forbid(*_args, **_kwargs):
        raise AssertionError("network access forbidden in pytest")

    monkeypatch.setattr(socket, "create_connection", _forbid)
    monkeypatch.setattr(socket, "getaddrinfo", _forbid)
    req = snapshot.FetchRequest("https://api.3dbag.nl/test", ("api.3dbag.nl",), deadline_s=5.0)
    t_now = [0.0]

    def _clock():
        return t_now[0]

    # 406 отказ без повторов
    calls = []

    def _transport_406(_url, _timeout):
        calls.append(1)
        return snapshot.FetchResponse(406, "text/html", b"<html>blocked</html>", req.url)

    with pytest.raises(schema.UrgentRefusal) as err406:
        snapshot.fetch_url(req, _transport_406, _clock)
    assert err406.value.code is schema.RefusalCode.ACCESS_DENIED
    assert len(calls) == 1
    # 429 rate limited
    with pytest.raises(schema.UrgentRefusal) as err429:
        snapshot.fetch_url(
            req, lambda _u, _t: snapshot.FetchResponse(429, "text/plain", b"limit", req.url), _clock
        )
    assert err429.value.code is schema.RefusalCode.RATE_LIMITED
    # Редирект вне allowlist
    with pytest.raises(schema.UrgentRefusal) as err_red:
        snapshot.fetch_url(
            req,
            lambda _u, _t: snapshot.FetchResponse(
                200, "application/json", b"{}", "https://evil.example/x"
            ),
            _clock,
        )
    assert err_red.value.code is schema.RefusalCode.ACCESS_DENIED

    # Таймаут бюджета
    def _slow(_url, _timeout):
        t_now[0] += 10.0
        raise TimeoutError("slow")

    with pytest.raises(schema.UrgentRefusal) as err_to:
        snapshot.fetch_url(req, _slow, _clock)
    assert err_to.value.code is schema.RefusalCode.TIMEOUT


def test_run_phase_transition_matrix() -> None:
    schema, snapshot, _ = _load_audit_mods()
    rec = snapshot.RunRecord("run1", schema.RunPhase.INIT)
    rec_run = snapshot.advance(rec, schema.RunPhase.RUNNING)
    assert rec_run.phase is schema.RunPhase.RUNNING
    rec_ok = snapshot.advance(rec_run, schema.RunPhase.SUCCEEDED)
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


def test_go_no_go_boundary_and_deadline() -> None:
    schema, snapshot, runner = _load_audit_mods()
    cities = tuple(
        _valid_city(schema, snapshot, c)
        for c in (schema.CityId.DELFT, schema.CityId.AMSTERDAM, schema.CityId.ROTTERDAM)
    )
    base_gate = runner.AuditGateInput(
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
    )
    ok = runner.decide_audit(base_gate)
    assert ok.verdict is schema.AuditVerdict.GO
    # Ровно на отсечке 2027-01-01T00:00:00Z -> NO_GO
    late = runner.decide_audit(
        runner.AuditGateInput(**{**base_gate.__dict__, "as_of_utc": "2027-01-01T00:00:00Z"})
    )
    assert late.verdict is schema.AuditVerdict.NO_GO
    # 94/100 покрытие -> NO_GO
    c94 = snapshot.CityAuditMetrics(**{**cities[0].__dict__, "unique_neighbors_with_height": 94})
    assert (
        runner.decide_audit(
            runner.AuditGateInput(**{**base_gate.__dict__, "cities": (c94, cities[1], cities[2])})
        ).verdict
        is schema.AuditVerdict.NO_GO
    )
    # 2 города + дубликат -> NO_GO
    assert (
        runner.decide_audit(
            runner.AuditGateInput(
                **{**base_gate.__dict__, "cities": (cities[0], cities[0], cities[2])}
            )
        ).verdict
        is schema.AuditVerdict.NO_GO
    )
    # 0/0 знаменатель -> NO_GO
    c00 = snapshot.CityAuditMetrics(
        **{**cities[0].__dict__, "unique_neighbors_total": 0, "unique_neighbors_with_height": 0}
    )
    assert (
        runner.decide_audit(
            runner.AuditGateInput(**{**base_gate.__dict__, "cities": (c00, cities[1], cities[2])})
        ).verdict
        is schema.AuditVerdict.NO_GO
    )
    # Exploratory никогда не даёт GO
    exp = runner.decide_audit(
        runner.AuditGateInput(**{**base_gate.__dict__, "is_exploratory": True})
    )
    assert exp.verdict is schema.AuditVerdict.EXPLORATORY_ONLY
    # Один false_valid -> NO_GO
    assert (
        runner.decide_audit(
            runner.AuditGateInput(**{**base_gate.__dict__, "false_valid_total": 1})
        ).verdict
        is schema.AuditVerdict.NO_GO
    )
    # kind=EXPLORATORY_ONLY даже при is_exploratory=False -> EXPLORATORY_ONLY
    exp_kind = runner.decide_audit(
        runner.AuditGateInput(
            **{**base_gate.__dict__, "kind": schema.AuditVerdict.EXPLORATORY_ONLY}
        )
    )
    assert exp_kind.verdict is schema.AuditVerdict.EXPLORATORY_ONLY
    # Противоречивый счётчик hosts_complete > positions_complete_40m -> SCHEMA_INVALID
    bad_city = snapshot.CityAuditMetrics(**{**cities[0].__dict__, "positions_complete_40m": 1})
    with pytest.raises(schema.UrgentRefusal) as err_cnt:
        runner.decide_audit(
            runner.AuditGateInput(**{**base_gate.__dict__, "cities": (bad_city, *cities[1:])})
        )
    assert err_cnt.value.code is schema.RefusalCode.SCHEMA_INVALID
    # DTM 18/20 (<95% от positions_total) -> NO_GO
    d18 = snapshot.CityAuditMetrics(**{**cities[0].__dict__, "positions_with_dtm3": 18})
    assert (
        runner.decide_audit(
            runner.AuditGateInput(**{**base_gate.__dict__, "cities": (d18, *cities[1:])})
        ).verdict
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
    # Физический дубликат записи x в ZIP -> ID_CONFLICT
    raw_dup, _ = _make_zip_bytes({"x.json": b"{}"})
    dup_bytes, dup_sha = _append_zip_entry(raw_dup, "x.json", b"{}")
    dup_path = tmp_path / "dup.zip"
    dup_path.write_bytes(dup_bytes)
    with pytest.raises(schema.UrgentRefusal) as err_dup:
        snapshot.read_snapshot(dup_path, dup_sha)
    assert err_dup.value.code is schema.RefusalCode.ID_CONFLICT
    # Лишний файл вне манифеста -> SCHEMA_INVALID
    raw_ex, _ = _make_zip_bytes({"a.json": b"{}"})
    ex_bytes, ex_sha = _append_zip_entry(raw_ex, "extra.json", b"{}")
    ex_path = tmp_path / "extra.zip"
    ex_path.write_bytes(ex_bytes)
    with pytest.raises(schema.UrgentRefusal) as err_ex:
        snapshot.read_snapshot(ex_path, ex_sha)
    assert err_ex.value.code is schema.RefusalCode.SCHEMA_INVALID
    # Пустые {} в BAG и 3DBAG -> SCHEMA_INVALID
    for fn in (snapshot.decode_bag, lambda b: snapshot.decode_3dbag_pages([b])):
        with pytest.raises(schema.UrgentRefusal) as err_j:
            fn(b"{}")
        assert err_j.value.code is schema.RefusalCode.SCHEMA_INVALID


def test_fetch_html_200_size_cap_and_offline_cli() -> None:
    schema, snapshot, _ = _load_audit_mods()
    cli = importlib.import_module("tools.urgent0.__main__")
    req = snapshot.FetchRequest("https://api.3dbag.nl/test", ("api.3dbag.nl",), deadline_s=5.0)
    with pytest.raises(schema.UrgentRefusal) as err_html:
        snapshot.fetch_url(
            req,
            lambda _u, _t: snapshot.FetchResponse(200, "text/html", b"<html>x</html>", req.url),
            lambda: 0.0,
        )
    assert err_html.value.code is schema.RefusalCode.ACCESS_DENIED
    with pytest.raises(schema.UrgentRefusal) as err_big:
        snapshot.fetch_url(
            req,
            lambda _u, _t: snapshot.FetchResponse(
                200, "application/json", b"x" * (16_777_216 + 1), req.url
            ),
            lambda: 0.0,
        )
    assert err_big.value.code is schema.RefusalCode.SCHEMA_INVALID
    assert cli.main(["fetch"]) == 1
    # Ошибки URL / хоста / HTTP 500 / исчерпанный дедлайн
    bad_req = snapshot.FetchRequest("http://api.3dbag.nl/test", ("api.3dbag.nl",), deadline_s=5.0)
    with pytest.raises(schema.UrgentRefusal):
        snapshot.fetch_url(bad_req, lambda _u, _t: None, lambda: 0.0)
    with pytest.raises(schema.UrgentRefusal) as err_500:
        snapshot.fetch_url(
            req,
            lambda _u, _t: snapshot.FetchResponse(500, "application/json", b"{}", req.url),
            lambda: 0.0,
        )
    assert err_500.value.code is schema.RefusalCode.HOST_UNREACHABLE
    ticks = iter([0.0, 6.0])
    with pytest.raises(schema.UrgentRefusal) as err_dl:
        snapshot.fetch_url(
            req,
            lambda _u, _t: snapshot.FetchResponse(200, "application/json", b"{}", req.url),
            lambda: next(ticks),
        )
    assert err_dl.value.code is schema.RefusalCode.TIMEOUT


def test_3dbag_crs_lod12_and_bag_number_returned_refused() -> None:
    schema, snapshot, _ = _load_audit_mods()
    bad_crs = json.dumps(
        {
            "metadata": {
                "metadata": {"referenceSystem": "https://www.opengis.net/def/crs/EPSG/0/4326"}
            },
            "numberMatched": 0,
            "numberReturned": 0,
            "links": [],
            "features": [],
        }
    ).encode("utf-8")
    with pytest.raises(schema.UrgentRefusal) as err_crs:
        snapshot.decode_3dbag_pages([bad_crs])
    assert err_crs.value.code is schema.RefusalCode.SCHEMA_INVALID
    no_lod = json.dumps(
        {
            "numberMatched": 1,
            "numberReturned": 1,
            "links": [],
            "features": [
                {
                    "id": "NL.IMBAG.Pand.0001",
                    "CityObjects": {
                        "NL.IMBAG.Pand.0001": {"attributes": {}, "geometry": []},
                    },
                }
            ],
        }
    ).encode("utf-8")
    with pytest.raises(schema.UrgentRefusal) as err_lod:
        snapshot.decode_3dbag_pages([no_lod])
    assert err_lod.value.code is schema.RefusalCode.SCHEMA_INVALID
    bad_bag = json.dumps(
        {"type": "FeatureCollection", "links": [], "numberReturned": 99, "features": []}
    ).encode("utf-8")
    with pytest.raises(schema.UrgentRefusal) as err_bag:
        snapshot.decode_bag(bad_bag)
    assert err_bag.value.code is schema.RefusalCode.PAGINATION_INCOMPLETE


def _passing_gate_json() -> dict:
    cities = [
        {
            "city": c,
            "tile_count": 12,
            "unique_neighbors_total": 100,
            "unique_neighbors_with_height": 95,
            "pair_total": 200,
            "pair_with_height": 190,
            "positions_total": 20,
            "positions_complete_40m": 15,
            "positions_with_dtm3": 19,
            "hosts_complete": 10,
            "tiles_with_complete_hosts": 3,
            "overlap_scenes": 1,
            "undecided_hosts": 5,
        }
        for c in ("delft", "amsterdam", "rotterdam")
    ]
    return {
        "cities": cities,
        "as_of_utc": "2026-12-31T12:00:00Z",
        "kind": "GO",
        "is_exploratory": False,
        "run_phase": "succeeded",
        "failed_cities": {},
        "trials_count": 12,
        "has_attribution": True,
        "has_digests": True,
        "has_pagination_check": True,
        "has_geo_check": True,
        "has_all_truth_complete": True,
        "all_six_policies_run": True,
        "has_both_signs": True,
        "false_valid_total": 0,
        "false_invalid_total": 0,
        "unresolved_at_full_budget": 0,
        "is_reproducible": True,
    }


def test_validate_four_false_go_counterexamples(tmp_path: Path) -> None:
    cli = importlib.import_module("tools.urgent0.__main__")
    base = _passing_gate_json()
    ok_p = tmp_path / "ok.json"
    ok_p.write_text(json.dumps(base), encoding="utf-8")
    assert cli.main(["validate", "--input", str(ok_p)]) == 0
    cases = [
        {**base, "trials_count": 0},
        {**base, "run_phase": "failed", "failed_cities": {"amsterdam": "urgent0_schema_invalid"}},
        {
            k: v
            for k, v in base.items()
            if k not in ("false_valid_total", "false_invalid_total", "unresolved_at_full_budget")
        },
        {
            **base,
            "cities": [
                {**base["cities"][0], "pair_total": 0, "pair_with_height": 0},
                *base["cities"][1:],
            ],
        },
    ]
    for idx, doc in enumerate(cases):
        cfg = tmp_path / f"case_{idx}.json"
        cfg.write_text(json.dumps(doc), encoding="utf-8")
        assert cli.main(["validate", "--input", str(cfg)]) == 1
