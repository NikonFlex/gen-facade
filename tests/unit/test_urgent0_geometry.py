"""Контракт и модульные тесты геометрии, индекса порогов и сцены ``tools.urgent0``.

Контракт пакета ``tools/urgent0/`` (7 модулей + ``protocol.toml``):
- ``tools/urgent0/__init__.py`` — пустой пакет без побочных эффектов.
- ``tools/urgent0/protocol.toml`` — единые пороги, радиусы, лимиты, prior, даты.
- ``tools/urgent0/schema.py`` — безопасные ``StrEnum``, ``UrgentRefusal``, ``INT64_MAX``,
  frozen dataclass сцены, ``segments_intersect``, ``load_protocol``, ``validate_truth``.
- ``tools/urgent0/geometry.py`` — точная рациональная 2D-геометрия (``Fraction``/``int``)
  с закрытием ловушек A/B/C, ``RayIndex``, ``IndexState``, ``build_index``,
  ``update_neighbor_bound``, ``full_scan_state``, ``direct_light_ulx``, ``direct_feasible``.
- ``tools/urgent0/query.py`` — ``classify``, ``score_neighbor_exact``, ``choose_next``,
  ``random_permutation_ids``.
- ``tools/urgent0/snapshot.py`` — ``read_snapshot``, ``decode_bag``,
  ``decode_3dbag_pages``, ``decode_dtm_tiff``, ``audit_city_from_snapshot``,
  ``RunRecord``, ``advance``, ``fetch_url``.
- ``tools/urgent0/runner.py`` — ``run_trial``, ``AuditGateInput``, ``decide_audit``,
  ``format_results_tsv``, ``verify_report_integrity``, ``write_atomic_text``.
- ``tools/urgent0/__main__.py`` — CLI ``main(argv)``.
"""

from __future__ import annotations

import importlib
from decimal import Decimal
from fractions import Fraction

import pytest


def _load_geom_pair():
    try:
        schema = importlib.import_module("tools.urgent0.schema")
        geometry = importlib.import_module("tools.urgent0.geometry")
    except ModuleNotFoundError as exc:
        pytest.fail(f"gf866: urgent0.geometry contract missing ({exc.name})")
    return schema, geometry


def _rect(s, xs: tuple[int, int], ys: tuple[int, int]):
    x0, x1 = xs
    y0, y1 = ys
    pts = (
        s.PointMM(x0, y0),
        s.PointMM(x1, y0),
        s.PointMM(x1, y1),
        s.PointMM(x0, y1),
        s.PointMM(x0, y0),
    )
    return s.PolygonMM(outer=pts)


def _site(s, radius_mm: int = 40_000, **overrides):
    data = dict(
        crs="EPSG:28992",
        anchor_half_mm=(0, 0),
        normal_mm=(1000, 0),
        z_floor0_abs_mm=0,
        radius_mm=radius_mm,
        physics_version="1",
    )
    data.update(overrides)
    return s.SiteMeta(**data)


def _simple_scene(s, neighbors, candidates=None, rays=None, **site_kw):
    cands = candidates or (s.FacadeCandidate("c1", (("r1", 10),)),)
    ray_list = rays or (
        s.RaySpec("ray1", "c1", "r1", (0, 0), 2000, (1000, 0, 1000), weight_ulx=17),
    )
    return s.UrgentScene(
        "scn1", _site(s, **site_kw), tuple(neighbors), tuple(cands), tuple(ray_list)
    )


def _invalid_case_map(s):
    box = (_rect(s, (1000, 2000), (-500, 500)),)
    n1 = lambda: s.NeighborInterval("n1", box, 0, 0, 5000)  # noqa: E731
    n2 = lambda: s.NeighborInterval("n1", (_rect(s, (3000, 4000), (-500, 500)),), 0, 0, 5000)  # noqa: E731
    bad_r = lambda: s.RaySpec("r", "c1", "ghost", (0, 0), 0, (1000, 0, 1000), weight_ulx=5)  # noqa: E731
    far = lambda: s.RaySpec("r", "c1", "r1", (200_000, 0), 0, (1000, 0, 1000), weight_ulx=5)  # noqa: E731
    rc = s.RefusalCode
    return {
        "duplicate_neighbor_id": (lambda: _simple_scene(s, (n1(), n2())), rc.ID_CONFLICT),
        "empty_pool": (lambda: s.UrgentScene("scn", _site(s), (), (), ()), rc.SCHEMA_INVALID),
        "lo_gt_hi": (lambda: s.NeighborInterval("n1", box, 0, 5000, 4000), rc.SCHEMA_INVALID),
        "negative_weight": (
            lambda: s.RaySpec("r", "c1", "r1", (0, 0), 0, (1000, 0, 1000), weight_ulx=-1),
            rc.SCHEMA_INVALID,
        ),
        "missing_room": (lambda: _simple_scene(s, (), rays=(bad_r(),)), rc.SCHEMA_INVALID),
        "float_coord": (lambda: s.PointMM(1.5, 0), rc.SCHEMA_INVALID),
        "bool_height": (lambda: s.NeighborInterval("n1", box, 0, False, True), rc.SCHEMA_INVALID),
        "origin_outside_disk": (
            lambda: _simple_scene(s, (), rays=(far(),), radius_mm=40_000),
            rc.GEOMETRY_INVALID,
        ),
        "negative_vz": (
            lambda: s.RaySpec("r", "c1", "r1", (0, 0), 0, (1000, 0, -1), weight_ulx=5),
            rc.GEOMETRY_INVALID,
        ),
    }


@pytest.mark.parametrize(
    "case_id",
    [
        "duplicate_neighbor_id",
        "empty_pool",
        "lo_gt_hi",
        "negative_weight",
        "missing_room",
        "float_coord",
        "bool_height",
        "origin_outside_disk",
        "negative_vz",
    ],
)
def test_reject_invalid_scene(case_id: str) -> None:
    s, g = _load_geom_pair()
    action, expected_code = _invalid_case_map(s)[case_id]
    with pytest.raises(s.UrgentRefusal) as err:
        action()
    assert err.value.code is expected_code
    assert g is not None


def _single_nbr_scene(s):
    nbr = s.NeighborInterval("n1", (_rect(s, (2000, 3000), (-500, 500)),), 0, 0, 10_000)
    return nbr, _simple_scene(s, (nbr,))


def test_truth_is_separate_and_prior_miss_not_repaired() -> None:
    s, g = _load_geom_pair()
    _, scn = _single_nbr_scene(s)
    idx = g.build_index(scn)
    st = g.init_state(idx)
    view = s.public_view(scn, st)
    forbidden = {"heights_mm", "truth_hash", "h_true", "b3_h_dak_70p"}
    assert forbidden.isdisjoint(view.__dataclass_fields__)
    s.validate_truth(scn, s.TruthTable("scn1", (("n1", 1000),)))
    s.validate_truth(scn, s.TruthTable("scn1", (("n1", 9000),)))
    assert view.neighbors[0].hi_mm == 10_000
    with pytest.raises(s.UrgentRefusal) as err:
        s.validate_truth(scn, s.TruthTable("scn1", (("n1", 10_001),)))
    assert err.value.code is s.RefusalCode.PRIOR_MISS
    assert scn.neighbors[0].hi_mm == 10_000


@pytest.mark.parametrize(
    "field_name,new_val",
    [
        ("envelope_tag", "shifted_window"),
        ("roof_tag", "gable_roof"),
        ("z_floor0_abs_mm", 100),
        ("decor_tag", "cornice_v2"),
        ("dem_digest", "abc123"),
    ],
)
def test_geometry_invalidates_index(field_name: str, new_val) -> None:
    s, g = _load_geom_pair()
    nbr, base_scn = _single_nbr_scene(s)
    mod_scn = _simple_scene(s, (nbr,), **{field_name: new_val})
    assert base_scn.scene_hash() != mod_scn.scene_hash()
    idx_base = g.build_index(base_scn)
    st_mod = g.init_state(g.build_index(mod_scn))
    with pytest.raises(s.UrgentRefusal) as err:
        g.update_neighbor_bound(idx_base, st_mod, "n1", (500, 500))
    assert err.value.code is s.RefusalCode.INDEX_STALE


def test_threshold_boundary_and_special_geometry() -> None:
    s, g = _load_geom_pair()
    disk = s.DiskSpec((0, 0), 40_000)
    ray_frac = s.RaySpec("rf", "c1", "r1", (0, 0), 100, (3, 0, 2), weight_ulx=10)
    poly_frac = _rect(s, (1001, 2000), (-500, 500))
    assert g.ray_polygon_threshold_mm(ray_frac, poly_frac, 0, disk) == 768
    assert g.ray_polygon_threshold_mm(ray_frac, poly_frac, -500, disk) == 1268
    poly_touch = _rect(s, (2000, 3000), (0, 1000))
    ray_x = s.RaySpec("rx", "c1", "r1", (0, 0), 500, (1000, 0, 1000), weight_ulx=10)
    assert g.ray_polygon_threshold_mm(ray_x, poly_touch, 0, disk) == 2500
    assert (
        g.ray_polygon_threshold_mm(ray_x, _rect(s, (1000, 2000), (-500, 500)), 3000, disk) is None
    )


def test_hole_and_multipolygon_min_threshold() -> None:
    s, g = _load_geom_pair()
    disk = s.DiskSpec((0, 0), 40_000)
    ray_x = s.RaySpec("rx", "c1", "r1", (0, 0), 500, (1000, 0, 1000), weight_ulx=10)
    outer = _rect(s, (-5000, 5000), (-5000, 5000)).outer
    hole = _rect(s, (-2000, 2000), (-2000, 2000)).outer
    poly_hole = s.PolygonMM(outer=outer, holes=(hole,))
    assert g.ray_polygon_threshold_mm(ray_x, poly_hole, 0, disk) == 2500
    multi = s.NeighborInterval(
        "m1",
        (_rect(s, (5000, 6000), (-500, 500)), _rect(s, (2000, 3000), (-500, 500))),
        0,
        0,
        10_000,
    )
    assert g.ray_neighbor_threshold_mm(ray_x, multi, _site(s)) == 2500


def test_disk_boundary_and_zero_vz_traps() -> None:
    s, g = _load_geom_pair()
    disk = s.DiskSpec((0, 0), 40_000)
    ray_h = s.RaySpec("rh", "c1", "r1", (0, 0), 1000, (1000, 0, 100), weight_ulx=10)
    crossing = _rect(s, (38_000, 50_000), (-1000, 1000))
    assert g.ray_polygon_threshold_mm(ray_h, crossing, 0, disk) == 4800
    # Вход ниже основания: z(38)=4800 < 4900, пересекает base при x=39000 <= R
    assert g.ray_polygon_threshold_mm(ray_h, crossing, 4900, disk) == 0
    assert g.ray_polygon_threshold_mm(ray_h, crossing, 5100, disk) is None
    ray_flat = s.RaySpec("rf", "c1", "r1", (0, 0), 1500, (1000, 0, 0), weight_ulx=10)
    box = _rect(s, (2000, 3000), (-500, 500))
    assert g.ray_polygon_threshold_mm(ray_flat, box, 1000, disk) == 500
    assert g.ray_polygon_threshold_mm(ray_flat, box, 2000, disk) is None
    ray_vert = s.RaySpec("rv", "c1", "r1", (5000, 0), 1000, (0, 0, 1000), weight_ulx=10)
    assert g.ray_polygon_threshold_mm(ray_vert, box, 500, disk) == 500
    assert (
        g.ray_polygon_threshold_mm(ray_vert, _rect(s, (1000, 2000), (-500, 500)), 500, disk) is None
    )
    assert g.point_in_polygon_exact(Fraction(2000), Fraction(0), box)
    far = s.RaySpec("far", "c1", "r1", (90_000, 0), 0, (1000, 0, 1000), weight_ulx=1)
    with pytest.raises(s.UrgentRefusal) as err:
        g.ray_polygon_threshold_mm(far, _rect(s, (1000, 2000), (-500, 500)), 0, disk)
    assert err.value.code is s.RefusalCode.GEOMETRY_INVALID


def test_blocker_transitions_and_grouped_events_match_full_scan() -> None:
    s, g = _load_geom_pair()
    n1 = s.NeighborInterval("n1", (_rect(s, (2000, 3000), (-500, 500)),), 0, 0, 10_000)
    n2 = s.NeighborInterval("n2", (_rect(s, (4000, 5000), (-500, 500)),), 0, 0, 10_000)
    ray_hit = s.RaySpec("r1", "c1", "r1", (0, 0), 500, (1000, 0, 1000), weight_ulx=17)
    ray_free = s.RaySpec("r2", "c1", "r1", (0, 0), 500, (-1000, 0, 1000), weight_ulx=3)
    scn = _simple_scene(s, (n1, n2), rays=(ray_hit, ray_free))
    idx = g.build_index(scn)
    st = g.init_state(idx, {"n1": (0, 0), "n2": (0, 0)})
    lights = [st.room_light_lo[0][2]]
    for nid, val in (("n1", 2500), ("n2", 4500), ("n1", 2499), ("n2", 4499)):
        st = g.update_neighbor_bound(idx, st, nid, (val, val))
        lights.append(st.room_light_lo[0][2])
    assert lights == [20, 3, 3, 3, 20]
    assert st == g.full_scan_state(idx, {"n1": (2499, 2499), "n2": (4499, 4499)})


def test_invalid_bounds_ring_and_site_validation() -> None:
    s, g = _load_geom_pair()
    with pytest.raises(s.UrgentRefusal) as err_site:
        _site(s, anchor_half_mm=(1.5, 0))
    assert err_site.value.code is s.RefusalCode.SCHEMA_INVALID
    with pytest.raises(s.UrgentRefusal) as err_norm:
        _site(s, normal_mm=(False, 1000))
    assert err_norm.value.code is s.RefusalCode.SCHEMA_INVALID
    with pytest.raises(s.UrgentRefusal) as err_ring:
        s.PolygonMM((s.PointMM(0, 0), s.PointMM(1000, 0), s.PointMM(2000, 0), s.PointMM(0, 0)))
    assert err_ring.value.code is s.RefusalCode.GEOMETRY_INVALID
    nbr, scn = _single_nbr_scene(s)
    idx = g.build_index(scn)
    st = g.init_state(idx)
    with pytest.raises(s.UrgentRefusal) as err_bnd:
        g.update_neighbor_bound(idx, st, nbr.neighbor_id, (5000, 4000))
    assert err_bnd.value.code is s.RefusalCode.SCHEMA_INVALID
    with pytest.raises(s.UrgentRefusal) as err_init:
        g.full_scan_state(idx, {nbr.neighbor_id: (5000, 4000)})
    assert err_init.value.code is s.RefusalCode.SCHEMA_INVALID
    assert not g.point_in_polygon_exact(Fraction(10_000), Fraction(0), _rect(s, (0, 100), (0, 100)))
    assert g.quadrature_weight_ulx(0, 1000, 1000, 2000) == 0


def test_self_intersecting_ring_and_typed_protocol() -> None:
    s, _ = _load_geom_pair()
    bowtie = (
        s.PointMM(0, 0),
        s.PointMM(4, 4),
        s.PointMM(0, 3),
        s.PointMM(3, 0),
        s.PointMM(0, 0),
    )
    with pytest.raises(s.UrgentRefusal) as err_bow:
        s.PolygonMM(bowtie)
    assert err_bow.value.code is s.RefusalCode.GEOMETRY_INVALID
    proto = s.load_protocol()
    assert not isinstance(proto, dict)
    assert proto.cutoff_utc == "2027-01-01T00:00:00Z"


def test_segments_intersect_t_junction_and_unclosed_ring() -> None:
    s, _ = _load_geom_pair()
    assert s.segments_intersect(((0, 0), (2, 0)), ((1, 0), (1, -1))) is True
    assert s.segments_intersect(((0, 0), (2, 0)), ((1, 0), (1, 1))) is True
    t_touch = (
        s.PointMM(0, 0),
        s.PointMM(4, 0),
        s.PointMM(4, 4),
        s.PointMM(2, 0),
        s.PointMM(0, 4),
        s.PointMM(0, 0),
    )
    with pytest.raises(s.UrgentRefusal) as err_t:
        s.PolygonMM(t_touch)
    assert err_t.value.code is s.RefusalCode.GEOMETRY_INVALID
    unclosed = (s.PointMM(0, 0), s.PointMM(1, 0), s.PointMM(1, 1), s.PointMM(0, 1))
    with pytest.raises(s.UrgentRefusal) as err_u:
        s.PolygonMM(unclosed)
    assert err_u.value.code is s.RefusalCode.GEOMETRY_INVALID


def test_schema_edge_refusals_and_typed_disk() -> None:
    s, g = _load_geom_pair()
    c1 = s.FacadeCandidate("c1", (("r1", 1),))
    ray = s.RaySpec("r1", "c1", "r1", (0, 0), 0, (1, 0, 1), 1)
    nbr, scn = _single_nbr_scene(s)
    idx = g.build_index(scn)
    bad_calls = (
        lambda: s.DiskSpec((0, 0), 0),
        lambda: s.TrialSpec(s.EvalMode.CERTIFY_CANDIDATES, s.PolicyKind.RANDOM, -1),
        lambda: s.SiteMeta("EPSG:28992", (0, 0), (1, 0), 0, 0),
        lambda: s.SiteMeta("EPSG:28992", (0,), (1, 0), 0, 1000),  # type: ignore[arg-type]
        lambda: s.UrgentScene("", _site(s), (), (), ()),
        lambda: s.FacadeCandidate("c", ()),
        lambda: s.FacadeCandidate("c", (("r", 1), ("r", 2))),
        lambda: s.TruthTable("s", (("n", 1), ("n", 2))),
        lambda: s.UrgentScene("s", _site(s), (), (c1, c1), ()),
        lambda: s.UrgentScene("s", _site(s), (), (c1,), (ray, ray)),
        lambda: s.validate_truth(scn, s.TruthTable("other", ((nbr.neighbor_id, 0),))),
        lambda: s.validate_truth(scn, s.TruthTable("scn1", ())),
        lambda: g.full_scan_state(idx, {nbr.neighbor_id: (1, 0)}),
    )
    for bad in bad_calls:
        with pytest.raises(s.UrgentRefusal):
            bad()


def test_int64_exact_and_overflow_and_quadrature() -> None:
    s, g = _load_geom_pair()
    big_w = (1 << 53) + 1
    c_big = s.FacadeCandidate("c1", (("r1", big_w),))
    r_big = s.RaySpec("rb", "c1", "r1", (0, 0), 0, (1000, 0, 1000), weight_ulx=big_w)
    scn = _simple_scene(s, (), candidates=(c_big,), rays=(r_big,))
    assert g.direct_light_ulx(scn, {}, "c1", "r1") == big_w
    assert g.direct_feasible(scn, {}, s.EvalMode.CERTIFY_CANDIDATES)
    c_max = s.FacadeCandidate("c1", (("r1", s.INT64_MAX),))
    r_a = s.RaySpec("ra", "c1", "r1", (0, 0), 0, (1000, 0, 1000), weight_ulx=s.INT64_MAX)
    r_b = s.RaySpec("rb", "c1", "r1", (0, 0), 0, (-1000, 0, 1000), weight_ulx=1)
    _simple_scene(s, (), candidates=(c_max,), rays=(r_a,))
    with pytest.raises(s.UrgentRefusal) as err:
        _simple_scene(s, (), candidates=(c_max,), rays=(r_a, r_b))
    assert err.value.code is s.RefusalCode.INT64_OVERFLOW
    pi = Decimal("3.14159265358979323846264338327950288419716939937510")
    raw = Decimal(10**6) * (Decimal(10_000) / pi) * Decimal("0.7") * Decimal(10**10)
    assert g.quadrature_weight_ulx(10_000, 1000, 1000, 2000) == int(
        (raw / Decimal(2000**4)).to_integral_value()
    )


def test_componentwise_monotonicity() -> None:
    s, g = _load_geom_pair()
    n1 = s.NeighborInterval("n1", (_rect(s, (1000, 2000), (-500, 500)),), 0, 0, 4000)
    n2 = s.NeighborInterval("n2", (_rect(s, (2000, 3000), (-500, 500)),), 0, 0, 4000)
    r1 = s.RaySpec("r1", "c1", "r1", (0, 0), 0, (1000, 0, 1000), weight_ulx=10)
    r2 = s.RaySpec("r2", "c1", "r1", (0, 0), 0, (1000, 0, 500), weight_ulx=7)
    scn = _simple_scene(s, (n1, n2), rays=(r1, r2))
    grid = [(a, b) for a in range(5) for b in range(5)]
    vals = {
        (a, b): g.direct_light_ulx(scn, {"n1": a * 1000, "n2": b * 1000}, "c1", "r1")
        for a, b in grid
    }
    for p in grid:
        for q in grid:
            if p[0] <= q[0] and p[1] <= q[1]:
                assert vals[q] <= vals[p]
