"""gf#886. Квадратура, разделение потерь и интервальная гарантия по lume-rays."""

import json
from fractions import Fraction
from math import cos, pi, sin
from pathlib import Path
from typing import Any

import pytest

from lume import contracts


def _ray_api() -> Any:
    from lume import rays

    for symbol in ("build_ray_table", "trace_slots", "evaluate_neighbor_uncertainty"):
        if not hasattr(rays, symbol):
            pytest.fail(f"gf886: нет lume.rays.{symbol}")
    return rays


def _ray_request(api, total, **changes):
    params = dict(
        slot_id="p",
        provenance=contracts.SiteProvenance.GEOJSON_EXPLICIT,
        total_weight=total,
        delta_ulx=13,
    )
    return api.HeightRequest(**(params | changes))


def _ray_hit(api, height, name="B", span=(3, 6)):
    return api.HeightHit(
        neighbor_id=name, critical_height_m=height, h_min_m=span[0], h_max_m=span[1]
    )


def _ray_query(api, events, threshold, **changes):
    request = _ray_request(api, sum(r.weight for r in events), **changes)
    return api.evaluate_neighbor_uncertainty(events, threshold, request)


def test_ray_one_micro_lux_and_bins():
    api = _ray_api()
    limit = 150_000_000
    for value in (0, limit - 1, limit, limit + 1, 10**9):
        events = [api.RayEvent(weight=value)]
        request = _ray_request(api, 10**9, outdoor_ulx=10**9)
        result = api.evaluate_neighbor_uncertainty(events, limit, request)
        expected = api.LightStatus.PASS if value >= limit else api.LightStatus.FAIL
        assert result.status is expected
        assert result.e_min_ulx == result.e_max_ulx == value
        assert result.inner_bin == contracts.inner_bin(value, 13)
        assert result.outer_bin == contracts.outer_bin(value, 13)
        assert result.inner_bin * 13 <= value <= result.outer_bin * 13
        assert result.uncertainty is None and result.entry.critical_neighbor_height_m is None


def test_ray_fraction_reference_after_aggregation():
    api = _ray_api()
    request = _ray_request(api, 17)
    for count in range(18):
        events = [api.RayEvent(weight=1) for _ in range(count)]
        result = api.evaluate_neighbor_uncertainty(events, 0, request)
        assert result.entry.flux_ulx == int(Fraction(10**10 * count, 17))
        assert result.city_certificate_allowed
        assert result.limitation is None
        assert result.entry.slot_id == "p"


def test_ray_int64_guards_before_multiplication():
    api = _ray_api()
    maximum = 2**63 - 1
    ray = api.RayEvent(weight=1)
    for request in (_ray_request(api, 2, outdoor_ulx=maximum), _ray_request(api, 10**9)):
        with pytest.raises(OverflowError):
            api.evaluate_neighbor_uncertainty((ray,), 0, request)
    with pytest.raises(OverflowError):
        _ray_query(api, [ray], maximum + 1)
    with pytest.raises(OverflowError):
        _ray_query(api, [api.RayEvent(weight=maximum), ray], 1, outdoor_ulx=1)
    exact = _ray_query(api, [ray], maximum, outdoor_ulx=maximum)
    assert exact.e_min_ulx == maximum and exact.status is api.LightStatus.PASS


def test_ray_invalid_weights_and_events():
    api = _ray_api()
    with pytest.raises(ValueError):
        api.RayEvent(weight=-1)
    with pytest.raises(ValueError):
        api.RayEvent(weight=1, shade_weight=2)
    with pytest.raises(ValueError):
        _ray_hit(api, 3, span=(4, 2))
    with pytest.raises(ValueError):
        _ray_request(api, 0)
    ray = api.RayEvent(weight=2, hits=(_ray_hit(api, 4),))
    for threshold in (-1, 0.1, True):
        with pytest.raises(ValueError):
            _ray_query(api, [ray], threshold)
    with pytest.raises(ValueError):
        api.evaluate_neighbor_uncertainty([ray], 0, _ray_request(api, 1))
    with pytest.raises(ValueError):
        other = _ray_hit(api, 4, span=(2, 6))
        _ray_query(api, [ray, api.RayEvent(weight=1, hits=(other,))], 1)


def test_ray_research_interval_and_endpoint_equality():
    api = _ray_api()
    events = [
        api.RayEvent(weight=23431, hits=(_ray_hit(api, 7),)),
        api.RayEvent(weight=5102, hits=(_ray_hit(api, 4.25),)),
        api.RayEvent(weight=6703, hits=(_ray_hit(api, 6),)),
        api.RayEvent(weight=1000000 - 35236, hits=(_ray_hit(api, 3),)),
    ]
    low, high = 234_310_000, 352_360_000
    result = _ray_query(api, events, 250_000_000)
    assert (result.e_min_ulx, result.e_max_ulx) == (low, high)
    assert (result.inner_bin, result.outer_bin) == (low // 13, -(-high // 13))
    kinds = api.RayClass
    assert result.classes == (
        kinds.ALWAYS_OPEN,
        kinds.UNCERTAIN,
        kinds.UNCERTAIN,
        kinds.ALWAYS_BLOCKED,
    )
    assert result.status is api.LightStatus.QUERY and not result.city_certificate_allowed
    assert result.uncertainty is contracts.UncertaintyKind.NEIGHBOR_HEIGHT
    assert result.neighbor_id == "B" and result.critical_height_m == 6
    assert result.entry.critical_neighbor_height_m == 6
    assert _ray_query(api, events, low).status is api.LightStatus.PASS
    assert _ray_query(api, events, high).critical_height_m == 4.25
    assert _ray_query(api, events, high + 1).status is api.LightStatus.FAIL
    assert _ray_query(api, events, 301_340_000).critical_height_m == 6


def test_ray_overlap_single_loss_ties_and_stable_sweep():
    api = _ray_api()
    a, b = _ray_hit(api, 5, "A"), _ray_hit(api, 4)
    events = [
        api.RayEvent(weight=10, hits=(b, a)),
        api.RayEvent(weight=15, hits=(a,)),
        api.RayEvent(weight=30, hits=(b,)),
        api.RayEvent(weight=7, hits=(a, _ray_hit(api, 2))),
        api.RayEvent(weight=38),
    ]
    first = _ray_query(api, events, 7140_000_000)
    assert (first.neighbor_id, first.critical_height_m) == ("A", 5)
    assert first.classes[3] is api.RayClass.ALWAYS_BLOCKED
    for order in (events, list(reversed(events))):
        result = _ray_query(api, order, 6800_000_000)
        assert (result.e_min_ulx, result.e_max_ulx) == (3800_000_000, 9300_000_000)
        assert (result.neighbor_id, result.critical_height_m) == ("B", 4)


def test_ray_restrictions_and_site_provenance():
    api = _ray_api()
    ray = api.RayEvent(weight=1)
    for metric, reason in (
        (api.Metric.PRIVACY, api.Limitation.PRIVACY),
        (api.Metric.DIRECT_SUN, api.Limitation.DIRECT_SUN),
    ):
        result = _ray_query(api, [ray], 47, metric=metric)
        assert result.status is api.LightStatus.NOT_APPLICABLE
        assert result.limitation is reason and not result.city_certificate_allowed
        assert result.uncertainty is None and result.critical_height_m is None
        assert result.e_min_ulx is None and result.e_max_ulx is None
    assumed = contracts.SiteProvenance.ASSUMED_FLAT_FREE
    estimate = _ray_query(api, [ray], 47, provenance=assumed)
    assert estimate.status is api.LightStatus.PASS
    assert estimate.limitation is api.Limitation.ASSUMED_FLAT_FREE
    assert not estimate.city_certificate_allowed


def _ray_inputs(**site_fields):
    source = Path(__file__).parents[1] / "fixtures/contracts/valid_bundle.json"
    data = json.loads(source.read_text())
    scene = contracts.SceneIR.model_validate(data["SceneIR"] | {"shading_elements": ()})
    site = dict(terrain_samples=(), neighbors=(), fence_segments=(), trees=())
    return scene, contracts.SiteIR.model_validate(data["SiteIR"] | site | site_fields)


def _ray_changed(model, **changes):
    return type(model).model_validate(model.model_dump() | changes)


def _ray_frame(api, slot="p", normal=(1, 0), **extras):
    return api.SlotFrame(
        slot_id=slot,
        outward=normal,
        origin_floor_m=(0, 0, 1.4),
        threshold_ulx=150_000_000,
        **extras,
    )


def _ray_options(api, **changes):
    options = dict(
        frames=(_ray_frame(api),),
        meshes=(),
        z_floor0_abs_m=100.6,
        ground_abs_m=100,
        fence_height_m=5,
        azimuths=1,
        elevations=1,
        delta_ulx=113,
        glass_permille=1000,
    )
    return api.RayOptions(**(options | changes))


def _ray_lattice(*names):
    slots = tuple(contracts.CandidateSlot(slot_id=s, candidates=()) for s in names)
    return contracts.CandidateLattice(slots=slots, lattice_hash="ray-check")


def _ray_entry(api, pair, options):
    table = api.build_ray_table(pair[0], _ray_lattice("p"), pair[1], options)
    assert isinstance(table, contracts.RayTable) and table.delta_ulx == 113
    (entry,) = table.entries
    return entry


def _ray_neighbor(low, high, **changes):
    points = [(2, -1), (3, -1), (3, 1), (2, 1)]
    params = dict(
        neighbor_id="east", h_min_m=low, h_max_m=high, footprint=[dict(x=x, y=y) for x, y in points]
    )
    return contracts.NeighborMassing.model_validate(params | changes)


def test_ray_world_geometry_and_actual_height_query():
    api = _ray_api()
    options = _ray_options(api)
    pair = _ray_inputs(neighbors=[_ray_neighbor(2, 6)])
    entry = _ray_entry(api, pair, options)
    assert entry.flux_ulx == 0 and entry.critical_neighbor_height_m == pytest.approx(4)
    (slot,) = api.trace_slots(pair[0], _ray_lattice("p"), pair[1], options)
    result = api.evaluate_neighbor_uncertainty(slot.events, 1, slot.request)
    assert (result.e_min_ulx, result.e_max_ulx) == (0, 10**10)
    assert result.neighbor_id == "east" and result.entry == entry
    values = [
        _ray_entry(api, _ray_inputs(neighbors=[_ray_neighbor(h, h)]), options).flux_ulx
        for h in (0, 3.99999, 4, 4.00001, 6)
    ]
    assert values == [10**10, 10**10, 0, 0, 0]


def test_ray_order_orientation_and_footprint_not_box():
    api = _ray_api()
    east, west = _ray_frame(api), _ray_frame(api, "w", (-2, 0))
    options = _ray_options(api, frames=(west, east))
    scene, site = _ray_inputs(neighbors=[_ray_neighbor(6, 6)])
    lattice = _ray_lattice("p", "w")
    result = api.build_ray_table(scene, lattice, site, options)
    assert [(e.slot_id, e.flux_ulx) for e in result.entries] == [("p", 0), ("w", 10**10)]
    slope = [dict(x=2, y=2), dict(x=5, y=-1), dict(x=6, y=2)]
    pair = _ray_inputs(neighbors=[_ray_neighbor(5, 5, footprint=slope)])
    assert _ray_entry(api, pair, _ray_options(api)).flux_ulx == 10**10


def test_ray_overcast_sky_and_exact_normalization():
    api = _ray_api()
    scene, site = _ray_inputs()
    settings = api.RayOptions(
        frames=(_ray_frame(api),),
        meshes=(),
        ground_abs_m=100,
        z_floor0_abs_m=100.6,
        fence_height_m=0,
    )
    open_sky = api.build_ray_table(scene, _ray_lattice("p"), site, settings)
    assert open_sky.entries[0].flux_ulx == 7_000_000_000
    options = _ray_options(api, azimuths=3, elevations=2, weight_budget=10**6)
    (trace,) = api.trace_slots(scene, _ray_lattice("p"), site, options)
    assert len(trace.events) == 6 and trace.request.total_weight == 10**6

    bands = [(1 + 2 * sin(a)) * cos(a) ** 2 for a in (pi / 8, 3 * pi / 8)]
    center = round(500000 * bands[0] / sum(bands))
    weights = sorted(event.weight for event in trace.events)
    assert weights[-1] == pytest.approx(center, abs=1)
    assert weights[0] == pytest.approx((500000 - center) / 2, abs=1)
    assert sum(weights) == 10**6


def test_ray_dense_monotonic_and_bitwise_repeated():
    api = _ray_api()
    options = _ray_options(api, elevations=9, azimuths=15)
    values = []
    for h in range(2, 14):
        pair = _ray_inputs(neighbors=[_ray_neighbor(h, h)])
        entry = _ray_entry(api, pair, options)
        assert _ray_entry(api, pair, options).model_dump_json() == entry.model_dump_json()
        values.append(entry.flux_ulx)
    assert values == sorted(values, reverse=True) and len(set(values)) >= 5
    assert 0 < values[-1] < values[0] == 10**10


def _ray_tree(name, tau, x=2):
    return contracts.TreeObstacle(
        tree_id=name,
        position=contracts.Point2D(x=x, y=0),
        height_m=5,
        crown_radius_m=1,
        foliage_kind=contracts.FoliageKind.DECIDUOUS,
        tau_tree=tau,
    )


def test_ray_canopy_transmission_and_missed_spheres():
    api = _ray_api()
    options = _ray_options(api)
    trees = [
        _ray_tree("birch", 0.35),
        _ray_tree("oak", 0.25),
        _ray_tree("behind", 0, -2),
        _ray_tree("far", 0, 20),
    ]
    assert _ray_entry(api, _ray_inputs(trees=trees), options).flux_ulx == 875_000_000
    assert _ray_entry(api, _ray_inputs(trees=[_ray_tree("pine", 0)]), options).flux_ulx == 0


def test_ray_fence_and_terrain_absolute_z():
    api = _ray_api()
    wall = [dict(x=2, y=y) for y in (-1, 1)]
    options = _ray_options(api)
    fence = _ray_inputs(fence_segments=wall)
    assert _ray_entry(api, fence, options).flux_ulx == 0
    low = _ray_changed(options, fence_height_m=3.9)
    assert _ray_entry(api, fence, low).flux_ulx == 10**10
    for z, expected in ((101, 10**10), (107, 0)):
        samples = [dict(x=0, y=0, z=100), *(p | dict(z=z) for p in wall)]
        assert _ray_entry(api, _ray_inputs(terrain_samples=samples), options).flux_ulx == expected
    raised = [dict(x=x, y=y, z=101) for x, y in ((0, -5), (0, 5), (10, 0))]
    ridge = _ray_inputs(terrain_samples=raised, fence_segments=wall)
    assert _ray_entry(api, ridge, low).flux_ulx == 0
    neighbor = _ray_inputs(terrain_samples=raised, neighbors=[_ray_neighbor(2, 4)])
    assert _ray_entry(api, neighbor, low).critical_neighbor_height_m == pytest.approx(3)


def _ray_screen(name, kind, loss=1000):
    return contracts.ShadingElement(element_id=name, shading_class=kind, attenuation_permille=loss)


def _ray_panel(api, name, z=3.4):
    a, b, c, d = ((1, -2, z), (3, -2, z), (3, 2, z), (1, 2, z))
    return api.ShadeMesh(element_id=name, triangles_floor_m=((a, b, c), (a, c, d)))


def test_ray_envelope_attached_and_moved_balcony():
    api = _ray_api()
    scene, site = _ray_inputs()
    kind = contracts.ShadingClass
    screens = [
        _ray_screen("e", kind.ENVELOPE),
        _ray_screen("b", kind.ATTACHED),
        _ray_screen("c", kind.ATTACHED),
    ]
    pair = _ray_changed(scene, shading_elements=screens), site
    eave, balcony, awning = [_ray_panel(api, x) for x in ("e", "b", "c")]
    high = [_ray_panel(api, x, 12) for x in ("e", "b", "c")]

    def losses(meshes):
        entry = _ray_entry(api, pair, _ray_options(api, meshes=meshes))
        return entry.flux_ulx, entry.class3_shade_ulx

    assert losses((balcony, eave, awning)) == (0, 0)
    assert losses((high[0], balcony, awning)) == (10**10, 10**10)
    assert losses((high[0], balcony, high[2])) == (10**10, 10**10)
    assert losses(high) == (10**10, 0)
    assert losses((high[0], balcony, high[2])) == (10**10, 10**10)


def test_ray_local_without_retracing_and_order_of_rounding():
    api = _ray_api()
    scene, site = _ray_inputs()
    shade = contracts.ShadingClass
    screens = [_ray_screen("a", shade.LANDSCAPE, 200), _ray_screen("b", shade.ATTACHED, 250)]
    scene = _ray_changed(scene, shading_elements=screens)
    meshes = tuple(_ray_panel(api, x) for x in ("b", "a"))
    bars = dict(cols=3, rows=2, bar_width_permille=50, bar_height_permille=100)
    local = api.LocalShade(**bars, shutter_permille=200, lamella_permille=250)
    options = _ray_options(api, meshes=meshes, outdoor_ulx=101)
    (slot,) = api.trace_slots(scene, _ray_lattice("p"), site, options)
    assert slot.events[0].shade_weight * 4 == slot.events[0].weight
    base = _ray_entry(api, (scene, site), options)
    assert (base.flux_ulx, base.class3_shade_ulx, base.local_attenuation_permille) == (80, 20, 0)
    request = _ray_changed(slot.request, local=local)
    result = api.evaluate_neighbor_uncertainty(slot.events, 30, request)
    assert result.entry.local_attenuation_permille == 514
    assert result.e_min_ulx == result.e_max_ulx == 29
    assert result.status is api.LightStatus.FAIL
    changed = _ray_changed(options, frames=[_ray_frame(api, local=local)])
    assert _ray_entry(api, (scene, site), changed) == result.entry
    closed = _ray_changed(local, shutter_permille=1000)
    blackout = api.evaluate_neighbor_uncertainty(
        slot.events, 1, _ray_changed(request, local=closed)
    )
    assert blackout.e_max_ulx == 0


def test_ray_local_and_class3_change_critical_event():
    api = _ray_api()
    events = [
        api.RayEvent(weight=20, hits=(_ray_hit(api, 4),)),
        api.RayEvent(weight=30, hits=(_ray_hit(api, 5),), shade_weight=20),
        api.RayEvent(weight=50),
    ]
    shade = api.LocalShade(lamella_permille=500)
    for limit, critical in ((30, 5), (31, 4), (41, None), (25, None)):
        answer = _ray_query(api, events, limit, outdoor_ulx=100, local=shade)
        assert answer.critical_height_m == critical
        assert (answer.e_min_ulx, answer.e_max_ulx) == (25, 40)


def test_ray_input_bindings_and_datum_rejected():
    api = _ray_api()
    scene, site = _ray_inputs()
    options, grid = _ray_options(api), _ray_lattice("p")

    def reject(s=scene, lattice=grid, ctx=site, opts=options):
        with pytest.raises(ValueError):
            api.build_ray_table(s, lattice, ctx, opts)

    reject(lattice=_ray_lattice("p", "p"))
    reject(lattice=_ray_lattice("wrong"))
    reject(opts=_ray_options(api, frames=()))
    reject(opts=_ray_options(api, frames=options.frames * 2))
    reject(opts=_ray_options(api, z_floor0_abs_m=100))
    screen = _ray_screen("s", contracts.ShadingClass.ENVELOPE)
    shaded = _ray_changed(scene, shading_elements=(screen,))
    mesh = _ray_panel(api, "s")
    reject(s=shaded)
    reject(s=shaded, opts=_ray_options(api, meshes=(_ray_panel(api, "x"),)))
    reject(s=shaded, opts=_ray_options(api, meshes=(mesh, mesh)))
    reject(
        s=_ray_changed(scene, shading_elements=(screen, screen)),
        opts=_ray_options(api, meshes=[mesh]),
    )
    reject(ctx=_ray_changed(site, neighbors=[_ray_neighbor(1, 2)] * 2))
    reject(ctx=_ray_changed(site, trees=[_ray_tree("a", 1)] * 2))
    reject(ctx=_ray_changed(site, fence_segments=[dict(x=0, y=0)]))
    reject(ctx=_ray_changed(site, terrain_samples=[dict(x=1, y=1, z=1)] * 3))
    reject(ctx=_ray_changed(site, neighbors=[_ray_neighbor(1, 2, footprint=())]))


def test_ray_invalid_physical_parameters():
    api = _ray_api()
    for changes in (
        dict(azimuths=0),
        dict(elevations=0),
        dict(delta_ulx=-1),
        dict(fence_height_m=-1),
        dict(ground_abs_m=float("nan")),
        dict(glass_permille=1001),
        dict(outdoor_ulx=1.5),
    ):
        with pytest.raises(ValueError):
            _ray_options(api, **changes)
    with pytest.raises(ValueError):
        _ray_frame(api, normal=(0, 0))
    with pytest.raises(ValueError):
        api.LocalShade(cols=5, bar_width_permille=300)
    with pytest.raises(ValueError):
        api.ShadeMesh(element_id="flat", triangles_floor_m=(((0, 0, 1),) * 3,))
    with pytest.raises(ValueError):
        api.ShadeMesh(element_id="empty", triangles_floor_m=())
    with pytest.raises(ValueError):
        _ray_entry(api, _ray_inputs(), _ray_options(api, azimuths=5, weight_budget=1))


def test_ray_site_provenance_carried_through_trace():
    api = _ray_api()
    assumed = contracts.SiteProvenance.ASSUMED_FLAT_FREE
    scene, site = _ray_inputs(provenance=assumed)
    (slot,) = api.trace_slots(scene, _ray_lattice("p"), site, _ray_options(api))
    assert slot.request.provenance is assumed
    assert not api.evaluate_neighbor_uncertainty(
        slot.events, 1, slot.request
    ).city_certificate_allowed


def test_ray_finite_triangles_parallel_and_behind():
    api = _ray_api()
    scene, site = _ray_inputs()
    screen = _ray_screen("s", contracts.ShadingClass.ENVELOPE)
    pair = _ray_changed(scene, shading_elements=[screen]), site
    for vertices, flux in (
        (((1, 1, 1), (3, 1, 1), (3, 1, 4)), 10**10),
        (((-2, -1, -2), (-2, 1, -2), (-2, 0, 1)), 10**10),
        (((2, -1, 3), (2, 1, 3), (2, 0, 4)), 0),
        (((2, 1, 3), (2, 2, 3), (2, 1, 5)), 10**10),
    ):
        panel = api.ShadeMesh(element_id="s", triangles_floor_m=(vertices,))
        assert _ray_entry(api, pair, _ray_options(api, meshes=[panel])).flux_ulx == flux


def test_ray_shifted_point_and_nonfinite_site():
    api = _ray_api()
    frame = _ray_changed(_ray_frame(api), origin_floor_m=(1, 0, 2.4))
    pair = _ray_inputs(neighbors=[_ray_neighbor(2, 6)])
    assert _ray_entry(api, pair, _ray_options(api, frames=[frame])).critical_neighbor_height_m == 4
    with pytest.raises(ValueError):
        _ray_entry(api, _ray_inputs(neighbors=[_ray_neighbor(2, float("inf"))]), _ray_options(api))
    terrain = [dict(x=x, y=0, z=100) for x in (1, 2, 3)]
    with pytest.raises(ValueError):
        _ray_entry(api, _ray_inputs(terrain_samples=terrain), _ray_options(api))
    with pytest.raises(ValueError):
        _ray_entry(api, _ray_inputs(fence_segments=[dict(x=1, y=2)] * 2), _ray_options(api))
