"""Тесты оракула, разбиения S_j, Active Height Query и 5 бейзлайнов."""

from __future__ import annotations

import importlib
import itertools

import pytest


def _import_query_stack():
    try:
        mod_schema = importlib.import_module("tools.urgent0.schema")
        mod_geom = importlib.import_module("tools.urgent0.geometry")
        mod_query = importlib.import_module("tools.urgent0.query")
    except ModuleNotFoundError as exc:
        pytest.fail(f"gf866: urgent0.query contract missing ({exc.name})")
    return mod_schema, mod_geom, mod_query


def _box_poly(sc, xs: tuple[int, int], ys: tuple[int, int]):
    x_lo, x_hi = xs
    y_lo, y_hi = ys
    return sc.PolygonMM(
        outer=(
            sc.PointMM(x_lo, y_lo),
            sc.PointMM(x_hi, y_lo),
            sc.PointMM(x_hi, y_hi),
            sc.PointMM(x_lo, y_hi),
            sc.PointMM(x_lo, y_lo),
        )
    )


def _control_saving_scene(sc):
    """Контроль экономии из §4.3: A дальше [0,10] k=5 w=10; B ближе [0,20] k=10 2 луча w=2."""
    site = sc.SiteMeta(
        crs="EPSG:28992",
        anchor_half_mm=(0, 0),
        normal_mm=(1000, 0),
        z_floor0_abs_mm=0,
        radius_mm=40_000,
        facade_segment_half_mm=((0, -2400), (0, 2400)),
    )
    nbr_a = sc.NeighborInterval("A", (_box_poly(sc, (5000, 6000), (-200, 200)),), 0, 0, 10)
    nbr_b = sc.NeighborInterval("B", (_box_poly(sc, (2000, 3000), (1000, 3000)),), 0, 0, 20)
    cand = sc.FacadeCandidate("C1", (("R1", 6),))
    rays = (
        sc.RaySpec("rA", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=10, area_mm2=1),
        sc.RaySpec("rB1", "C1", "R1", (0, 0), 0, (200, 150, 1), weight_ulx=2, area_mm2=1),
        sc.RaySpec("rB2", "C1", "R1", (0, 0), 0, (200, 200, 1), weight_ulx=2, area_mm2=1),
    )
    return sc.UrgentScene("ctrl", site, (nbr_a, nbr_b), (cand,), rays)


def _site_epsg(sc):
    return sc.SiteMeta("EPSG:28992", (0, 0), (1000, 0), 0, 40_000)


def _base_site_and_nbr(sc, hi_mm: int = 2000):
    site = _site_epsg(sc)
    nbr = sc.NeighborInterval("N1", (_box_poly(sc, (1000, 2000), (-500, 500)),), 0, 0, hi_mm)
    return site, nbr


def _ab_neighbors(sc, hi_mm: int):
    return (
        sc.NeighborInterval("A", (_box_poly(sc, (2000, 3000), (-500, 500)),), 0, 0, hi_mm),
        sc.NeighborInterval("B", (_box_poly(sc, (4000, 5000), (-500, 500)),), 0, 0, hi_mm),
    )


def _classify_scene(sc, gm, qr, scn):
    idx = gm.build_index(scn)
    return qr.classify(idx, gm.init_state(idx), sc.EvalMode.CERTIFY_CANDIDATES)


def test_three_statuses_and_impossible_pair() -> None:
    sc, gm, qr = _import_query_stack()
    site, nbr = _base_site_and_nbr(sc)
    ray = sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    for tag, limit, want in (
        ("sv", 0, sc.CertStatus.CERTIFIED_VALID),
        ("si", 20, sc.CertStatus.CERTIFIED_INVALID),
        ("su", 5, sc.CertStatus.UNDECIDED_NEEDS_QUERY),
    ):
        scn = sc.UrgentScene(
            tag, site, (nbr,), (sc.FacadeCandidate("C1", (("R1", limit),)),), (ray,)
        )
        assert _classify_scene(sc, gm, qr, scn).status is want
    scn_und = sc.UrgentScene("su", site, (nbr,), (sc.FacadeCandidate("C1", (("R1", 5),)),), (ray,))
    idx = gm.build_index(scn_und)
    st = gm.init_state(idx)
    inv_state = gm.IndexState(
        st.scene_hash,
        st.bounds,
        (("r1", 1),),
        (("r1", 0),),
        (("C1", "R1", 0),),
        (("C1", "R1", 10),),
    )
    with pytest.raises(sc.UrgentRefusal) as err:
        qr.classify(idx, inv_state, sc.EvalMode.CERTIFY_CANDIDATES)
    assert err.value.code is sc.RefusalCode.MONOTONICITY_BROKEN


def test_pool_second_witness_and_early_stop() -> None:
    sc, gm, qr = _import_query_stack()
    site, nbr = _base_site_and_nbr(sc)
    c1 = sc.FacadeCandidate("C1", (("R1", 10),), fixed_ok=False)
    c2 = sc.FacadeCandidate("C2", (("R1", 5),))
    c3 = sc.FacadeCandidate("C3", (("R1", 5),))
    rays = (
        sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10),
        sc.RaySpec("r2", "C2", "R1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10),
        sc.RaySpec("r3", "C3", "R1", (0, 0), 0, (-1000, 0, 1000), weight_ulx=10),
    )
    scn = sc.UrgentScene("pool", site, (nbr,), (c1, c2, c3), rays)
    idx = gm.build_index(scn)
    cert = qr.classify(idx, gm.init_state(idx), sc.EvalMode.FEASIBILITY_POOL)
    assert cert.scope is sc.CertScope.FIXED_POOL
    assert cert.status is sc.CertStatus.CERTIFIED_VALID
    assert cert.witness_id == "C3"
    by_id = dict(cert.candidate_statuses)
    assert by_id["C1"] is sc.CertStatus.CERTIFIED_INVALID
    assert by_id["C2"] is sc.CertStatus.UNDECIDED_NEEDS_QUERY
    assert by_id["C3"] is sc.CertStatus.CERTIFIED_VALID


def _check_all_masks(sc, idx, qr, pair) -> tuple[int, int]:
    truth, mode, direct = pair
    seen_v = seen_i = 0
    for mask in range(8):
        bounds = {
            f"N{i}": ((truth[f"N{i}"], truth[f"N{i}"]) if (mask >> i) & 1 else (0, 4))
            for i in range(3)
        }
        cert = qr.classify(idx, idx_state := _init_bounds(idx, bounds), mode)
        assert idx_state is not None
        if cert.status is sc.CertStatus.CERTIFIED_VALID:
            assert direct
            seen_v += 1
        elif cert.status is sc.CertStatus.CERTIFIED_INVALID:
            assert not direct
            seen_i += 1
        if mask == 7:
            assert cert.status is not sc.CertStatus.UNDECIDED_NEEDS_QUERY
    return seen_v, seen_i


def _init_bounds(idx, bounds):
    return importlib.import_module("tools.urgent0.geometry").init_state(idx, bounds)


def test_exhaustive_zero_false_certificates() -> None:
    sc, gm, qr = _import_query_stack()
    site = _site_epsg(sc)
    nbrs = tuple(
        sc.NeighborInterval(
            f"N{i}", (_box_poly(sc, (1000 * (i + 1), 1000 * (i + 1) + 500), (-500, 500)),), 0, 0, 4
        )
        for i in range(3)
    )
    cands = (
        sc.FacadeCandidate("C1", (("R1", 5), ("R2", 3))),
        sc.FacadeCandidate("C2", (("R1", 10),)),
    )
    rays = (
        sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=5),
        sc.RaySpec("r2", "C1", "R2", (0, 0), 0, (1000, 0, 2), weight_ulx=4),
        sc.RaySpec("r3", "C2", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=12),
    )
    scn = sc.UrgentScene("exh", site, nbrs, cands, rays)
    idx = gm.build_index(scn)
    seen_v = seen_i = 0
    for h0, h1, h2 in itertools.product(range(5), repeat=3):
        truth = {"N0": h0, "N1": h1, "N2": h2}
        for mode in (sc.EvalMode.CERTIFY_CANDIDATES, sc.EvalMode.FEASIBILITY_POOL):
            dv, di = _check_all_masks(
                sc, idx, qr, (truth, mode, gm.direct_feasible(scn, truth, mode))
            )
            seen_v += dv
            seen_i += di
    assert seen_v > 0 and seen_i > 0


def _enum_score(sc, gm_qr, pair) -> tuple[int, int]:
    gm, qr = gm_qr
    idx, st, nid, mode = pair
    base_cert = qr.classify(idx, st, mode)
    base_d = 1 if base_cert.status is sc.CertStatus.UNDECIDED_NEEDS_QUERY else 0
    base_w = sum(hi - lo for _, _, lo, hi in base_cert.room_lights_lo_hi) if base_d else 0
    sum_d = sum_w = 0
    for val in range(7):
        cert = qr.classify(idx, gm.update_neighbor_bound(idx, st, nid, (val, val)), mode)
        d_val = 1 if cert.status is sc.CertStatus.UNDECIDED_NEEDS_QUERY else 0
        sum_d += d_val
        sum_w += sum(hi - lo for _, _, lo, hi in cert.room_lights_lo_hi) if d_val else 0
    return base_d * 7 - sum_d, base_w * 7 - sum_w


def test_partition_score_equals_enumeration_and_no_mutation() -> None:
    sc, gm, qr = _import_query_stack()
    rays = (
        sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=4),
        sc.RaySpec("r2", "C1", "R1", (0, 0), 0, (1000, 0, 2), weight_ulx=6),
    )
    scn = sc.UrgentScene(
        "part",
        _site_epsg(sc),
        _ab_neighbors(sc, 6),
        (sc.FacadeCandidate("C1", (("R1", 5),)),),
        rays,
    )
    idx = gm.build_index(scn)
    st = gm.init_state(idx)
    snap_before = st
    for mode in (sc.EvalMode.CERTIFY_CANDIDATES, sc.EvalMode.FEASIBILITY_POOL):
        for nid in ("A", "B"):
            got_g, got_h, got_m = qr.score_neighbor_exact(idx, st, nid, mode)
            exp_g, exp_h = _enum_score(sc, (gm, qr), (idx, st, nid, mode))
            assert (got_g, got_h, got_m) == (exp_g, exp_h, 7)
    assert st == snap_before


def test_zero_gain_tie_break_and_overlap_no_double_count() -> None:
    sc, gm, qr = _import_query_stack()
    ray = sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=10)
    scn = sc.UrgentScene(
        "tie",
        _site_epsg(sc),
        _ab_neighbors(sc, 10),
        (sc.FacadeCandidate("C1", (("R1", 50),)),),
        (ray,),
    )
    idx = gm.build_index(scn)
    st = gm.init_state(idx)
    mode = sc.EvalMode.CERTIFY_CANDIDATES
    assert qr.choose_next(idx, st, sc.PolicyKind.ACTIVE_HEIGHT_QUERY, mode) == "A"
    st_closed = gm.update_neighbor_bound(idx, st, "A", (10, 10))
    assert qr.score_neighbor_exact(idx, st_closed, "B", mode) == (0, 0, 11)


def _setup_cert_mode(sc, gm, scn):
    idx = gm.build_index(scn)
    return idx, gm.init_state(idx), sc.EvalMode.CERTIFY_CANDIDATES


def test_active_saves_requests_on_control_and_baselines() -> None:
    sc, gm, qr = _import_query_stack()
    idx, st, mode = _setup_cert_mode(sc, gm, _control_saving_scene(sc))
    assert qr.choose_next(idx, st, sc.PolicyKind.ACTIVE_HEIGHT_QUERY, mode) == "A"
    assert qr.choose_next(idx, st, sc.PolicyKind.NEAREST_NEIGHBOR, mode) == "B"
    assert qr.choose_next(idx, st, sc.PolicyKind.MAX_HEIGHT_UNCERTAINTY, mode) == "B"
    assert qr.choose_next(idx, st, sc.PolicyKind.MAX_SHADOW_AREA, mode) == "B"
    assert qr.choose_next(idx, st, sc.PolicyKind.FULL_ORACLE_QUERY, mode) == "A"
    firsts = [qr.random_permutation_ids(("A", "B"), seed)[0] for seed in range(8)]
    assert firsts == ["A", "A", "A", "B", "B", "B", "B", "A"]
    assert sum(1 if first == "A" else 2 for first in firsts) / len(firsts) == 1.5


def test_certify_stops_only_when_all_candidates_decided() -> None:
    sc, gm, qr = _import_query_stack()
    rn = importlib.import_module("tools.urgent0.runner")
    nbr = sc.NeighborInterval("N1", (_box_poly(sc, (2000, 3000), (-500, 500)),), 0, 0, 4)
    c1 = sc.FacadeCandidate("C1", (("R1", 1),), fixed_ok=False)
    c2 = sc.FacadeCandidate("C2", (("R1", 5),))
    rays = (
        sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=10),
        sc.RaySpec("r2", "C2", "R1", (0, 0), 1, (1000, 0, 1), weight_ulx=10),
    )
    scn = sc.UrgentScene("p01", _site_epsg(sc), (nbr,), (c1, c2), rays)
    mode = sc.EvalMode.CERTIFY_CANDIDATES
    cert0 = qr.classify(gm.build_index(scn), gm.init_state(gm.build_index(scn)), mode)
    assert cert0.status is sc.CertStatus.UNDECIDED_NEEDS_QUERY
    assert qr.cert_undecided_count(cert0) == 1
    for h_val in (0, 4):
        truth = sc.TruthTable("p01", (("N1", h_val),))
        res = rn.run_trial(scn, truth, sc.TrialSpec(mode, sc.PolicyKind.ACTIVE_HEIGHT_QUERY, 1))
        assert (res.d0, res.queries_used, res.q_correct, res.undecided_final) == (1, 1, 1, 0)
        assert res.final_status is sc.CertStatus.CERTIFIED_INVALID


def test_nearest_segment_containment_and_shadow_area_and_bad_policy() -> None:
    sc, gm, qr = _import_query_stack()
    site = sc.SiteMeta(
        "EPSG:28992", (0, 0), (1000, 0), 0, 40_000, facade_segment_half_mm=((0, -2400), (0, 2400))
    )
    nbr_a = sc.NeighborInterval("A", (_box_poly(sc, (-1000, 1000), (-1000, 1000)),), 0, 0, 10)
    nbr_b = sc.NeighborInterval("B", (_box_poly(sc, (2000, 3000), (-500, 500)),), 0, 0, 10)
    rays = (
        sc.RaySpec("r_big", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=2, area_mm2=50),
        sc.RaySpec("r_s1", "C1", "R1", (0, 0), 0, (0, 1000, 1), weight_ulx=2, area_mm2=1),
    )
    scn = sc.UrgentScene(
        "gp", site, (nbr_a, nbr_b), (sc.FacadeCandidate("C1", (("R1", 5),)),), rays
    )
    idx_gp = gm.build_index(scn)
    st_gp = gm.init_state(idx_gp)
    cert_m = sc.EvalMode.CERTIFY_CANDIDATES
    assert qr.choose_next(idx_gp, st_gp, sc.PolicyKind.NEAREST_NEIGHBOR, cert_m) == "A"
    assert qr.choose_next(idx_gp, st_gp, sc.PolicyKind.MAX_SHADOW_AREA, cert_m) == "A"
    with pytest.raises(sc.UrgentRefusal) as err:
        qr.choose_next(idx_gp, st_gp, "bogus", cert_m)  # type: ignore[arg-type]
    assert err.value.code is sc.RefusalCode.SCHEMA_INVALID


def test_policy_raw_string_and_edge_branches() -> None:
    sc, gm, qr = _import_query_stack()
    nbr = sc.NeighborInterval("A", (_box_poly(sc, (2000, 3000), (-500, 500)),), 0, 0, 10)
    ray = sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=10)
    cand = sc.FacadeCandidate("C1", (("R1", 5),))
    scn = sc.UrgentScene("pol_str", _site_epsg(sc), (nbr,), (cand,), (ray,))
    idx = gm.build_index(scn)
    st = gm.init_state(idx)
    mode = sc.EvalMode.CERTIFY_CANDIDATES
    with pytest.raises(sc.UrgentRefusal) as err_str:
        qr.choose_next(idx, st, "random", mode)  # type: ignore[arg-type]
    assert err_str.value.code is sc.RefusalCode.SCHEMA_INVALID
    assert qr.choose_next(idx, st, sc.PolicyKind.RANDOM, mode) == "A"
    with pytest.raises(sc.UrgentRefusal):
        qr.classify(idx, gm.init_state(gm.build_index(_control_saving_scene(sc))), mode)
    st_done = gm.update_neighbor_bound(idx, st, "A", (5, 5))
    with pytest.raises(sc.UrgentRefusal):
        qr.choose_next_ordered(idx, st_done, ("A",))
    with pytest.raises(sc.UrgentRefusal):
        qr.choose_next(idx, st_done, sc.PolicyKind.ACTIVE_HEIGHT_QUERY, mode)


def test_poly_dist_sq_second_endpoint_and_crossing_segment() -> None:
    sc, gm, qr = _import_query_stack()
    poly = _box_poly(sc, (2000, 3000), (-500, 500))
    assert qr._poly_dist_sq(poly, (0, 0), (5000, 0)) == 0.0
    seg_site = sc.SiteMeta(
        "EPSG:28992", (0, 0), (1000, 0), 0, 40_000, facade_segment_half_mm=((4000, 0), (6000, 0))
    )
    nbr = sc.NeighborInterval("A", (poly,), 0, 0, 10)
    ray = sc.RaySpec("r1", "C1", "R1", (0, 0), 0, (1000, 0, 1), weight_ulx=10)
    scn2 = sc.UrgentScene(
        "cross", seg_site, (nbr,), (sc.FacadeCandidate("C1", (("R1", 5),)),), (ray,)
    )
    idx2 = gm.build_index(scn2)
    assert (
        qr.choose_next(
            idx2,
            gm.init_state(idx2),
            sc.PolicyKind.NEAREST_NEIGHBOR,
            sc.EvalMode.CERTIFY_CANDIDATES,
        )
        == "A"
    )
