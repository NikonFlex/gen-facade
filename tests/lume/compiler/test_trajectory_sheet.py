"""gf#896. Реальная решётка, поиск, обратное декодирование и независимые измерения."""

import json
import math
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree

import pytest

from lume import contracts, geometry, inference


def _trajectory_api():
    from lume import compiler

    if not hasattr(compiler, "compile_constraints"):
        pytest.fail("gf#896 отсутствует compiler.compile_constraints")
    return compiler


def _trajectory_inputs():
    source = Path(__file__).parents[1].joinpath("fixtures", "contracts", "valid_bundle.json")
    return json.loads(source.read_bytes())


def _trajectory_opening(i, wall, offset, width):
    return contracts.PlanOpening(
        opening_id=f"o&{i}",
        wall_id=f"wall-{wall}",
        offset_m=offset,
        width_m=width,
        height_m=2.103 if not i else 1.2,
        sill_m=0.0 if not i else 0.9,
        is_main_entrance=not i,
    )


def _trajectory_plan(*, fixed=False, shape=contracts.ContourShape.RECTANGLE, attic=False):
    points = [(0, 0), (6, 0), (6, 4), (0, 4)]
    if shape is contracts.ContourShape.L_SHAPE:
        points = [(0, 0), (12, 0), (12, 5), (5, 5), (5, 10), (0, 10)]
    if shape is contracts.ContourShape.U_SHAPE:
        points = [(0, 0), (12, 0), (12, 10), (8, 10), (8, 4), (4, 4), (4, 10), (0, 10)]
    corners = [contracts.Point2D(x=x, y=y) for x, y in points]
    walls = [
        contracts.WallSegment(wall_id=f"wall-{j}", wing_id="W", start=a, end=b)
        for j, (a, b) in enumerate(zip(corners, corners[1:] + corners[:1], strict=True))
    ]
    openings = [_trajectory_opening(0, 1, 1.51276, 0.9143)]
    if fixed:
        openings.extend(
            _trajectory_opening(j, w, x, 1 + j / 1003)
            for j, (w, x) in enumerate([(0, 0.51), (0, 3.7), (2, 0.913), (2, 4.12), (3, 0.442)], 1)
        )
    base = contracts.PlanIR.model_validate(_trajectory_inputs()["PlanIR"])
    wing = contracts.WingSpec(wing_id="W", full_storeys=1, has_attic=attic, eave_height_m=2.7)
    mode = contracts.PlanMode.WITH_OPENINGS if fixed else contracts.PlanMode.BLANK_CUBE
    return base.model_copy(
        update=dict(
            wings=(wing,),
            openings=tuple(openings),
            walls=tuple(walls),
            mode=mode,
            contour_shape=shape,
            forbidden_zones_floor1=(),
        )
    )


def _trajectory_room(name, walls, attic=False):
    return contracts.RoomNode(
        room_id=name,
        role=contracts.RoomRole.BEDROOM,
        storey_index=1,
        in_attic=attic,
        wall_ids=tuple(f"wall-{w}" for w in walls),
        privacy_budget=1,
    )


def _trajectory_rays(names):
    return contracts.RayTable(
        delta_ulx=10,
        entries=tuple(
            contracts.RayEntry(
                slot_id=s, flux_ulx=51, local_attenuation_permille=500, class3_shade_ulx=20
            )
            for s in reversed(names)
        ),
    )


_TRAJECTORY_GRID = geometry.LatticeOptions(spacing_m=3, cap=2)


def _trajectory_context(api, plan, options=_TRAJECTORY_GRID, roof=contracts.RoofKind.FLAT):
    bundle = _trajectory_inputs()
    spec = contracts.HouseSpec.model_validate(bundle["HouseSpec"]).model_copy(
        update=dict(full_storeys=1, has_attic=plan.wings[0].has_attic, user_overrides=())
    )
    site = contracts.SiteIR.model_validate(bundle["SiteIR"])
    scene_options = geometry.SceneOptions(roof=geometry.RoofOptions(kind=roof, pitch_deg=57))
    scene = geometry.build_scene(plan, site, spec, scene_options)
    lattice = geometry.build_candidate_lattice(plan, scene, spec, options)
    names = [s.slot_id for s in lattice.lattice.slots]
    rays = _trajectory_rays(names)
    rooms = contracts.RoomGraph(rooms=(_trajectory_room("k", [0]),), adjacencies=())
    return api.CompileContext(
        plan=plan,
        scene=scene,
        lattice=lattice,
        rays=rays,
        rooms=rooms,
        spec=spec,
        provenance=site.provenance,
        min_flux_ulx={"k": 20},
        observers={s: frozenset() for s in names},
        views={s: frozenset() for s in names},
    )


def _trajectory_search(compiled, choices=None, budget=None):
    class Provider:
        variable_ids = tuple(compiled.domains)

        def score_step(self, prefix):
            scores = {}
            for name, count in compiled.domains.items():
                if name in prefix:
                    continue
                chosen = 0 if choices is None else choices[name]
                scores[name] = tuple(0.0 if j == chosen else -math.inf for j in range(count))
            return scores

    return inference.search_trajectories(
        Provider(),
        contracts.make_rng(896),
        inference.SMCOptions(8, 896, budget=budget),
        compiled.problem,
    )


def _trajectory_bench(plan, decoded):
    import facadebench

    marks = [
        facadebench.Opening(wall=o.wall_id, type="opening", x=o.offset_m, width=o.width_m)
        for o in plan.openings
    ]
    walls = _trajectory_walls(decoded, facadebench)
    report = facadebench.evaluate(
        facadebench.House(walls=walls),
        task=facadebench.Task(openings=marks),
        metrics=["task_openings"],
    )
    assert report.checks["task_openings"].status is facadebench.Status.PASS


def _trajectory_walls(decoded, facadebench):
    walls = []
    for wall in decoded.sheet.walls_2d:
        elems = [
            facadebench.Element(
                id=o.opening_id,
                type="opening",
                x=o.offset_m,
                y=o.sill_m,
                width=o.width_m,
                height=o.height_m,
                floor=1,
            )
            for o in decoded.plan.openings
            if o.wall_id == wall.wall_id
        ]
        walls.append(
            facadebench.Wall(
                id=wall.wall_id, width=wall.width_m, height=wall.height_m, elements=elems
            )
        )
    return walls


def _trajectory_svg(decoded):
    root = ElementTree.fromstring(decoded.svg_bytes)
    assert root.attrib["data-unit"] == "m"
    assert root.findtext(".//{*}text") == "0.000"
    assert "±" not in decoded.svg_bytes.decode()
    rects = root.findall(".//{*}rect[@data-opening]")
    assert len(rects) == 6
    by_id = {node.attrib["data-opening"]: node.attrib for node in rects}
    for op in decoded.plan.openings:
        item = by_id[op.opening_id]
        assert item["data-wall"] == op.wall_id
        assert float(item["x"]) == op.offset_m and float(item["width"]) == op.width_m
        assert float(item["y"]) == op.sill_m and float(item["height"]) == op.height_m


@pytest.mark.parametrize("fixed", [True, False])
def test_trajectory_six_exact_openings_and_floor_datum(fixed):
    api = _trajectory_api()
    source = _trajectory_plan(fixed=fixed)
    extra = geometry.ExactSize(width_m=1.1739, height_m=1.2)
    ctx = _trajectory_context(
        api, source, geometry.LatticeOptions(spacing_m=3, exact_sizes=(extra,))
    )
    graph = api.compile_constraints(ctx)
    outcome = _trajectory_search(graph)
    result = api.compile_solution(graph, outcome)
    again = api.compile_solution(api.compile_constraints(ctx), outcome)
    assert result.json_bytes == again.json_bytes and result.svg_bytes == again.svg_bytes
    doc = json.loads(result.json_bytes)
    assert contracts.PlanIR.model_validate(doc["plan"]) == result.plan
    assert contracts.FacadeSheet.model_validate(doc["sheet"]) == result.sheet
    assert result.sheet.walls_2d[0].width_m == 6 and len(result.sheet.walls_2d) == 4
    assert len(result.sheet.items) == len(result.plan.openings) == 6
    assert {o.opening_id for o in result.plan.openings} == {i.item_id for i in result.sheet.items}
    assert doc["z_floor0_abs_m"] == ctx.scene.scene.z_floor0_abs_m > 100
    assert result.result.search_status is contracts.SearchStatus.COMPLETED
    assert result.result.portfolio_sheet_ids == (result.sheet.sheet_id,)
    assert result.result.lattice_hash == ctx.lattice.lattice.lattice_hash
    assert result.score.full and result.score.flux_ulx == 90
    assert set(source.openings) <= set(result.plan.openings)
    if not fixed:
        assert all(
            o.width_m == extra.width_m for o in result.plan.openings if not o.is_main_entrance
        )
    _trajectory_svg(result)
    _trajectory_bench(source, result)


def test_trajectory_fixed_link_domain_and_alignment_tolerance():
    api = _trajectory_api()
    ctx = _trajectory_context(api, _trajectory_plan(fixed=True))
    for delta in (0.9e-8, 1.1e-8):
        first, *rest = ctx.lattice.slot_frames
        moved = first.model_copy(update={"center_m": first.center_m + delta})
        lat = ctx.lattice.model_copy(update={"slot_frames": (moved, *rest)})
        trial = replace(ctx, lattice=lat)
        if delta > 1e-8:
            with pytest.raises(ValueError):
                api.compile_constraints(trial)
        else:
            compiled = api.compile_constraints(trial)
            assert all(f.domain_size == 1 for f in compiled.graph.slot_factors_tact3)
            decoded = api.compile_solution(compiled, _trajectory_search(compiled))
            assert set(decoded.plan.openings) == set(ctx.plan.openings)
    links = ctx.lattice.fixed_openings
    wrong = links[0].model_copy(update={"candidate_id": "unknown"})
    for replacements in (links[1:], links * 2, (wrong, *links[1:])):
        with pytest.raises(ValueError):
            api.compile_constraints(
                replace(
                    ctx, lattice=ctx.lattice.model_copy(update={"fixed_openings": replacements})
                )
            )


def test_trajectory_mirror_mass_and_rejection_of_wrong_paths():
    api = _trajectory_api()
    ctx = _trajectory_context(api, _trajectory_plan())
    compiled = api.compile_constraints(ctx)
    assert isinstance(compiled.graph, contracts.ConstraintGraph)
    wings, walls, slots = compiled.groups
    assert wings == compiled.graph.wing_horizons_tact1
    assert walls == tuple(w.wall_id for w in ctx.plan.walls)
    assert slots == tuple(s.slot_id for s in ctx.lattice.lattice.slots)
    assert compiled.groups == compiled.problem.groups
    assert compiled.domains[walls[0]] == 2 and compiled.domains[slots[0]] == 2
    assert compiled.domains[ctx.lattice.fixed_openings[0].slot_id] == 1
    cert = compiled.problem.certificates
    assert cert.z_minus == pytest.approx((3 / 4) ** 2)
    path = dict.fromkeys(compiled.domains, 0)
    path[slots[1]] = 1
    assert compiled.problem.log_potential(3, path) == -math.inf
    path[walls[0]] = 1
    assert compiled.problem.log_potential(3, path) == 0
    assert compiled.problem.log_potential(1, {wings[0]: 0}) == 0
    for invalid in (-1, 2):
        bad = {**path, slots[1]: invalid}
        assert compiled.problem.log_potential(3, bad) == -math.inf
    assert compiled.problem.log_potential(3, {}) == -math.inf
    with pytest.raises(ValueError):
        compiled.problem.proposal(walls[0], {}, (1.0,))


def test_trajectory_horizon_minimum_witness_and_smc_weight():
    api = _trajectory_api()
    sizes = tuple(geometry.ExactSize(width_m=1, height_m=h) for h in (1.2, 1.32))
    ctx = _trajectory_context(
        api, _trajectory_plan(), geometry.LatticeOptions(cap=2, spacing_m=3, exact_sizes=sizes)
    )
    compiled = api.compile_constraints(ctx)
    wing = compiled.groups[0][0]
    assert compiled.domains[wing] == 2
    path = dict.fromkeys(compiled.domains, 0)
    for slot in ctx.lattice.lattice.slots:
        if compiled.domains[slot.slot_id] > 1:
            path[slot.slot_id] = next(
                j for j, c in enumerate(slot.candidates) if c.height_m == 1.32
            )
    assert compiled.problem.log_potential(3, path) == -math.inf
    path[wing] = 1
    outcome = _trajectory_search(compiled, path)
    assert all(math.isfinite(v) for v in outcome.batch.log_weights)
    result = api.compile_solution(compiled, outcome)
    assert all(o.height_m == 1.32 for o in result.plan.openings if not o.is_main_entrance)
    path[wing] = 0
    dead = _trajectory_search(compiled, path)
    assert dead.batch.log_weights[0] == -math.inf
    with pytest.raises(ValueError):
        api.compile_solution(compiled, dead)
    forged = replace(dead, batch=dead.batch.model_copy(update={"log_weights": (0.0,) * 8}))
    with pytest.raises(ValueError):
        api.compile_solution(compiled, forged)


def test_trajectory_periodic_chain_and_free_axes():
    api = _trajectory_api()
    widths = tuple(geometry.ExactSize(width_m=w, height_m=1.2) for w in (0.5, 0.6))
    for third, mode in ((3.4, contracts.RhythmMode.PERIODIC), (3.9, contracts.RhythmMode.FREE)):
        ops = tuple(_trajectory_opening(i, 0, x, 0.6) for i, x in enumerate((0.4, 1.9, third), 1))
        plan = _trajectory_plan(attic=True).model_copy(
            update={"openings": ops, "mode": contracts.PlanMode.WITH_OPENINGS}
        )
        ctx = _trajectory_context(
            api, plan, geometry.LatticeOptions(cap=2, exact_sizes=widths), contracts.RoofKind.GABLE
        )
        compiled = api.compile_constraints(ctx)
        assert compiled.graph.wall_rhythms_tact2[0].rhythm_mode is mode
        top = [
            f.slot_id for f in ctx.lattice.slot_frames if f.wall_id == "wall-0" and f.storey == 2
        ]
        assert len(top) == 3
        path = dict.fromkeys(compiled.domains, 0)
        path[top[1]] = 1
        if mode is contracts.RhythmMode.PERIODIC:
            assert compiled.problem.log_potential(3, path) == -math.inf
            path["wall-0"] = 1
            assert top[0] not in compiled.separators[compiled.groups[2].index(top[1])]
        assert compiled.problem.log_potential(3, path) == 0


@pytest.mark.parametrize("shape", [contracts.ContourShape.L_SHAPE, contracts.ContourShape.U_SHAPE])
def test_trajectory_separator_live_rooms_attic_and_preflight(shape):
    api = _trajectory_api()
    ctx = _trajectory_context(
        api, _trajectory_plan(shape=shape, attic=True), roof=contracts.RoofKind.MANSARD
    )
    ctx = _trajectory_loft_rooms(ctx)
    compiled = api.compile_constraints(ctx)
    assert compiled.graph.active_room_count == 2
    assert compiled.graph.max_separator_width == len(ctx.plan.walls) + 1 + 2
    assert set(compiled.separators[1]) == set(sum(compiled.groups[:2], ()) + compiled.groups[2][:2])
    assert not compiled.separators[-1]
    result = api.compile_solution(compiled, _trajectory_search(compiled))
    assert result.score.room_flux_ulx["loft"] > 0
    assert any(o.sill_m > 2.7 for o in result.plan.openings)
    for limits in (
        api.CompileLimits(max_rooms=1),
        api.CompileLimits(max_bytes=1),
        api.CompileLimits(max_width=compiled.graph.max_separator_width - 1),
    ):
        with pytest.raises(MemoryError):
            api.compile_constraints(ctx, limits)


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [
        (20, contracts.SearchStatus.COMPLETED),
        (30, contracts.SearchStatus.CERTIFICATE_INCONCLUSIVE),
        (31, contracts.SearchStatus.CERTIFICATE_INCONCLUSIVE),
        (41, contracts.SearchStatus.INFEASIBLE_ON_LATTICE),
    ],
)
def test_trajectory_independent_inner_exact_outer_and_conflict(threshold, expected):
    api = _trajectory_api()
    ctx = _trajectory_context(api, _trajectory_plan())
    compiled = api.compile_constraints(replace(ctx, min_flux_ulx={"k": threshold}))
    cert = compiled.problem.certificates
    assert (cert.z_minus > 0) is (threshold <= 20)
    assert (cert.z_exact > 0) is (threshold <= 30)
    assert (cert.z_plus_mask > 0) is (threshold <= 40)
    outcome = _trajectory_search(compiled)
    value = api.compile_solution(compiled, outcome)
    assert value.result.search_status is expected
    assert value.z_plus_mask == cert.z_plus_mask
    if expected is contracts.SearchStatus.INFEASIBLE_ON_LATTICE:
        assert value.result.quickxplain_core == ("k",)
    if expected is not contracts.SearchStatus.COMPLETED:
        assert value.sheet is None and not value.result.portfolio_sheet_ids


def test_trajectory_observer_bounds_and_cancellation():
    api = _trajectory_api()
    ctx = _trajectory_context(api, _trajectory_plan())
    observers = dict.fromkeys(ctx.observers, frozenset({"shared"}))
    compiled = api.compile_constraints(replace(ctx, observers=observers))
    cert = compiled.problem.certificates
    assert cert.z_minus == 0 < cert.z_exact == cert.z_plus_mask == cert.z_plus_max
    observers[next(iter(observers))] = frozenset({"other"})
    distinct = api.compile_constraints(replace(ctx, observers=observers)).problem.certificates
    assert distinct.z_plus_mask == 0 < distinct.z_plus_max
    for target in (compiled, api.compile_constraints(ctx)):
        stopped = _trajectory_search(target, budget=inference.Budget(0, 0, lambda: False))
        reply = api.compile_solution(target, stopped)
        assert reply.decision is inference.Decision.BUDGET_EXHAUSTED
        assert reply.result.search_status is contracts.SearchStatus.CANCELLED
        assert not reply.result.insolation_certified and reply.plan is None
    with pytest.raises(ValueError):
        api.compile_solution(compiled, _trajectory_search(target))


def test_trajectory_blocked_zones_and_collisions_without_moving_plan():
    api = _trajectory_api()
    zone = contracts.ForbiddenZone(
        wall_id="wall-0", start_m=0.6, end_m=2, reason=contracts.ForbiddenReason.INTERIOR_PARTITION
    )
    for fixed in (True, False):
        plan = _trajectory_plan(fixed=fixed).model_copy(update={"forbidden_zones_floor1": (zone,)})
        compiled = api.compile_constraints(_trajectory_context(api, plan))
        report = api.compile_solution(compiled, _trajectory_search(compiled))
        if fixed:
            assert report.sheet.warnings and set(plan.openings) == set(report.plan.openings)
        else:
            assert report.result.search_status is contracts.SearchStatus.INFEASIBLE_ON_LATTICE
    for width in (2.1, 25.0):
        size = geometry.ExactSize(width_m=width, height_m=1.2)
        ctx = _trajectory_context(
            api,
            _trajectory_plan(),
            geometry.LatticeOptions(spacing_m=2, cap=1, exact_sizes=(size,)),
        )
        assert api.compile_constraints(ctx).problem.certificates.z_plus_max == 0


def test_trajectory_invalid_inputs_and_roof_stack():
    api = _trajectory_api()
    ctx = _trajectory_context(api, _trajectory_plan())
    scene = ctx.scene.scene.model_copy(update={"z_floor0_abs_m": 112.3})
    for invalid in (
        replace(ctx, rays=ctx.rays.model_copy(update={"entries": ctx.rays.entries[1:]})),
        replace(ctx, scene=ctx.scene.model_copy(update={"scene": scene})),
        replace(ctx, spec=ctx.spec.model_copy(update={"full_storeys": 2})),
        replace(ctx, min_flux_ulx={}),
        replace(ctx, observers={}),
        replace(ctx, rooms=ctx.rooms.model_copy(update={"rooms": (_trajectory_room("k", [99]),)})),
        replace(ctx, lattice=ctx.lattice.model_copy(update={"slot_frames": ()})),
    ):
        with pytest.raises(ValueError):
            api.compile_constraints(invalid)
    compiled = api.compile_constraints(ctx)
    outcome = _trajectory_search(compiled)
    short = contracts.RoofStackRecord(
        stack_id="flue", kind=contracts.RoofStackKind.CHIMNEY, height_above_roof_m=1.999
    )
    with pytest.raises(ValueError):
        api.compile_solution(compiled, outcome, options=api.SheetOptions(roof_stacks=(short,)))
    valid = short.model_copy(update={"height_above_roof_m": 2.0})
    accepted = api.compile_solution(
        compiled, outcome, options=api.SheetOptions(roof_stacks=(valid,))
    )
    assert accepted.sheet.roof_stacks == (valid,)
    with pytest.raises(ValueError):
        api.compile_solution(compiled, outcome, index=-1)


def _trajectory_loft_rooms(ctx):
    last = len(ctx.plan.walls) - 1
    rooms = (
        _trajectory_room("down", [0, 2]),
        _trajectory_room("loft", [1, last], True),
        _trajectory_room("end", [last]),
    )
    return replace(
        ctx,
        rooms=contracts.RoomGraph(rooms=rooms, adjacencies=(("down", "loft"),)),
        min_flux_ulx={r.room_id: 1 for r in rooms},
    )


def test_trajectory_two_wings_nonuniform_logits_and_pair_collision():
    api = _trajectory_api()
    source = _trajectory_plan()
    side = source.wings[0].model_copy(update={"wing_id": "side", "eave_height_m": 3.2})
    walls = tuple(
        w.model_copy(update={"wing_id": "side"}) if i >= 2 else w
        for i, w in enumerate(source.walls)
    )
    plan = source.model_copy(update={"wings": (*source.wings, side), "walls": walls})
    extra = geometry.ExactSize(width_m=2.2, height_m=1.2)
    ctx = _trajectory_context(api, plan, geometry.LatticeOptions(spacing_m=2, exact_sizes=(extra,)))
    compiled = api.compile_constraints(ctx)
    assert len(compiled.groups[0]) == 2
    path = dict.fromkeys(compiled.domains, 0)
    for name in compiled.groups[2]:
        if compiled.domains[name] > 1:
            path[name] = 1
    assert compiled.problem.log_potential(3, path) == 0
    assert api.compile_solution(compiled, _trajectory_search(compiled, path)).score.full
    name = compiled.groups[2][0]
    scores = tuple(-0.2 * j for j in range(compiled.domains[name]))
    prefix = {k: path[k] for group in compiled.groups[:2] for k in group}
    guided = compiled.problem.proposal(name, prefix, scores)
    assert all(map(math.isfinite, guided)) and guided[0] - guided[1] < scores[0] - scores[1]
    path["wall-0"] = 1
    path[compiled.groups[2][1]] = 0
    assert compiled.problem.log_potential(3, path) == 0


def test_trajectory_reject_coincident_plan_windows():
    api = _trajectory_api()
    plan = _trajectory_plan(fixed=True)
    twin = plan.openings[1].model_copy(update={"opening_id": "twin"})
    plan = plan.model_copy(update={"openings": (*plan.openings, twin)})
    graph = api.compile_constraints(_trajectory_context(api, plan))
    assert graph.problem.certificates.z_plus_max == 0


def test_trajectory_malformed_domains_and_binding():
    api = _trajectory_api()
    ctx = _trajectory_context(api, _trajectory_plan())
    slot, *others = ctx.lattice.lattice.slots
    for candidates in ((), slot.candidates * 2):
        bad = slot.model_copy(update={"candidates": candidates})
        pool = ctx.lattice.lattice.model_copy(update={"slots": (bad, *others)})
        with pytest.raises(ValueError):
            api.compile_constraints(
                replace(ctx, lattice=ctx.lattice.model_copy(update={"lattice": pool}))
            )
    for plan in (
        ctx.plan.model_copy(update={"openings": ()}),
        ctx.plan.model_copy(update={"walls": ctx.plan.walls[1:]}),
    ):
        with pytest.raises(ValueError):
            api.compile_constraints(replace(ctx, plan=plan))
    for changes in (dict(wing_id="else"), dict(storey=4), dict(wall_id="absent")):
        frame, *tail = ctx.lattice.slot_frames
        bad_frames = (frame.model_copy(update=changes), *tail)
        with pytest.raises(ValueError):
            api.compile_constraints(
                replace(ctx, lattice=ctx.lattice.model_copy(update={"slot_frames": bad_frames}))
            )
