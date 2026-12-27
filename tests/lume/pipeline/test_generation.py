"""gf#904. Поведение наблюдаем на выходе сборки, включая файлы каждого листа."""

import hashlib
import json
from dataclasses import replace
from math import inf
from pathlib import Path

import pytest

from lume import compiler, contracts, geometry, inference, ingest, intent, metrics_core, model, rays
from lume.contracts.style_registry import CellEvidenceCode, RecipeOrigin


def _ring(left, bottom, right, top):
    return [
        dict(x=x, y=y)
        for x in (left, right)
        for y in ((bottom, top) if x == right else (top, bottom))
    ]


def _house(**fields):
    corners = _ring(0, 0, 8, 6)
    walls = [
        dict(wall_id=name, wing_id="main", start=corners[i - 1], end=corners[i])
        for i, name in enumerate(("north", "west", "south", "east"))
    ]
    openings = [
        dict(opening_id=name, wall_id=side, offset_m=x, width_m=w, height_m=h, sill_m=s)
        for name, side, x, w, h, s in (
            ("door", "south", 0.81, 0.92, 2.12, 0),
            ("a", "north", 3.100093109869646, 1.213, 1.41, 0.91),
            ("b", "east", 2.345, 1.757, 1.253, 0.827),
            ("c", "west", 1.763, 1.257, 1.65, 0.69),
        )
    ]
    rooms = [
        dict(
            room_id=role,
            role=role,
            storey_index=1,
            in_attic=False,
            wall_ids=sides,
            privacy_budget=1,
        )
        for role, sides in (("living", ["east", "south"]), ("bedroom", ["north", "west"]))
    ]
    base = dict(walls=walls, openings=openings, door_opening_ids=["door"], rooms=dict(rooms=rooms))
    return json.dumps(base | fields).encode()


def _site(**changes):
    parcel = _ring(-20, -20, 20, 20)
    samples = [dict(p, z=10 + p["x"] / 100) for p in parcel]
    return json.dumps(dict(parcel_polygon=parcel, terrain_samples=samples) | changes).encode()


def _request(**changes):
    from lume import pipeline

    return replace(
        pipeline.GenerationRequest(
            plan=_house(),
            mode=contracts.PlanMode.BLANK_CUBE,
            brief="стиль 19",
            seed=123,
            provider_mode=pipeline.ProviderMode.ANALYTIC_PRIOR,
            k=3,
            particles=24,
        ),
        **changes,
    )


def _run(**changes):
    from lume import pipeline

    result = pipeline.generate_portfolio(_request(**changes))
    assert isinstance(result, pipeline.Portfolio), result
    return result


def _digest(root, run):
    checks = []
    for name, manifest in zip(run.result.portfolio_sheet_ids, run.manifests, strict=True):
        folder = root / name
        assert set(manifest.artifacts) == set(contracts.REQUIRED_EXPORT_ARTIFACTS)
        assert len(list(folder.iterdir())) == 9
        exchange = contracts.GenPlan3DExchange.model_validate_json(
            (folder / "genplan3d_exchange.json").read_bytes()
        )
        assert exchange.source_sheet_id == name and exchange.openings_count > 1
        for path in sorted(folder.iterdir()):
            assert path.stat().st_size > 0
            checks.append((name, path.name, hashlib.sha256(path.read_bytes()).digest()))
    return checks


def test_replay_three_certified_sheets_with_all_artifacts(tmp_path):
    font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf").read_bytes()
    first = _run(export_dir=tmp_path / "one", font_bytes=font)
    replay = _run(export_dir=tmp_path / "two", font_bytes=font)
    result = contracts.GenerationResult.model_validate_json(first.result.model_dump_json())
    assert result.search_status is contracts.SearchStatus.COMPLETED
    assert result.site_provenance is contracts.SiteProvenance.ASSUMED_FLAT_FREE
    assert not result.insolation_certified
    assert 0 < result.z_minus <= first.z_plus_mask <= result.z_plus_max
    assert len(first.outcome.steps) == len(first.solutions) == 3
    assert first.outcome.batch.seed == 123
    assert len({s.sheet.items for s in first.solutions}) == 3
    assert result.portfolio_sheet_ids == tuple(s.sheet.sheet_id for s in first.solutions)
    assert result.model_dump_json() == replay.result.model_dump_json()
    assert first.trace_bytes == replay.trace_bytes and first.trace_bytes
    assert first.outcome == replay.outcome
    assert _digest(tmp_path / "one", first) == _digest(tmp_path / "two", replay)
    for left, right in zip(first.solutions, replay.solutions, strict=True):
        assert left.sheet.model_dump_json() == right.sheet.model_dump_json()
        assert left.json_bytes == right.json_bytes and left.svg_bytes == right.svg_bytes
        assert left.score.full and left.score.flux_ulx == metrics_core.total_flux_ulx(
            first.compiled.context.rays
        )
        ids = {o.opening_id for o in left.plan.openings}
        assert "door" in ids and ids.isdisjoint({"a", "b", "c"}) and len(ids) > 1


def test_fixed_windows_are_bit_exact_and_rhythm_paths_are_not_extra_sheets():
    run = _run(mode=contracts.PlanMode.WITH_OPENINGS, lattice=geometry.LatticeOptions(cap=1))
    (only,) = run.solutions
    expected = {o["opening_id"]: o for o in json.loads(_house())["openings"]}
    assert len(only.plan.openings) == len(expected)
    for op in only.plan.openings:
        assert op.model_dump(exclude={"is_main_entrance"}) == expected[op.opening_id]
    assert all(len(s.pool) == 1 for s in run.compiled.slots.values())
    assert len(run.resolved.recipe) == 183
    e, v = run.resolved.recipe[124:126]
    assert e.enabled and e.evidence is CellEvidenceCode.ATTESTED_E
    assert not v.enabled and v.evidence is CellEvidenceCode.ATTESTED_V
    assert any(r.origin is RecipeOrigin.DETERMINISTIC_FALLBACK for r in run.resolved.recipe)


def test_dialog_scope_exact_sizes_and_palette_reach_drawing():
    brief = "стиль 19; на севере без окон, кроме спальни с окном 1.237x1.41; на востоке окно"
    run = _run(brief=brief, dialogue=intent.BriefOptions(turns=("override 126; плоская крыша",)))
    resolved = run.resolved
    assert len(resolved.clauses) == 3 and not resolved.clauses[0].targets
    assert resolved.recipe[125].origin is RecipeOrigin.DIRECT_USER_OVERRIDE
    assert 126 in resolved.spec.selected_catalog_item_ids
    palette = resolved.spec.palette
    assert (palette.primary_pct, palette.secondary_pct, palette.accent_pct) == (60, 30, 10)
    for item in run.solutions:
        assert item.sheet.roof_kind is contracts.RoofKind.FLAT
        assert b"oklch(" in item.svg_bytes
        north = [o for o in item.plan.openings if o.wall_id == "north"]
        assert north and {(o.width_m, o.height_m) for o in north} == {(1.237, 1.41)}
        assert any(o.width_m != 1.237 for o in item.plan.openings if o.wall_id == "east")


@pytest.mark.parametrize("plan", [b"?", _house(full_storeys=3), _house(building_kind="mkd")])
def test_bad_plan_cannot_reach_the_model(plan):
    from lume import pipeline

    refused = pipeline.generate_portfolio(
        _request(plan=plan, provider_mode=pipeline.ProviderMode.AR)
    )
    assert isinstance(refused, ingest.InputRefusal)
    assert refused.code is contracts.RefusalCode.INVALID_PLAN


@pytest.mark.parametrize("site", [b"invalid", _site(terrain_samples=[])])
def test_invalid_site_is_not_replaced_by_assumed(site):
    from lume import pipeline

    failed = pipeline.generate_portfolio(_request(site=site))
    assert (
        isinstance(failed, ingest.InputRefusal)
        and failed.code is contracts.RefusalCode.INVALID_SITE
    )


@pytest.mark.parametrize(
    "brief",
    [
        "три этажа",
        "на севере без окон",
        "override 125; override 126",
        "2 этажа",
    ],
    ids=("scope", "fixed", "excludes", "mismatch"),
)
def test_intent_refusal_survives(brief):
    from lume import pipeline

    refused = pipeline.generate_portfolio(
        _request(brief=brief, mode=contracts.PlanMode.WITH_OPENINGS)
    )
    assert isinstance(refused, intent.IntentRefusal)
    assert refused.status is contracts.RefusalCode.NEEDS_INPUT


def test_slope_and_three_classes_of_shading():
    from lume import pipeline

    cover = rays.ShadeMesh(
        element_id="canopy",
        triangles_floor_m=(((-12, 6, 2), (20, 6, 2), (4, 16, 2)),),
    )
    shading = pipeline.Lighting(local=rays.LocalShade(shutter_permille=175), attached=(cover,))
    run = _run(site=_site(), lighting=shading)
    ctx = run.compiled.context
    scene = ctx.scene.scene
    assert scene.z_floor0_abs_m > 10.45 and scene.ifc_transform.matrix[2][3] == scene.z_floor0_abs_m
    assert len({w.z_terrain_m for w in scene.wall_terrains}) > 1
    assert scene.genplan3d_transform.matrix[2][3] == 0
    assert {e.shading_class for e in scene.shading_elements} == {
        contracts.ShadingClass.ATTACHED,
        contracts.ShadingClass.ENVELOPE,
    }
    assert any(e.class3_shade_ulx > 0 for e in ctx.rays.entries)
    assert all(e.local_attenuation_permille == 175 for e in ctx.rays.entries)
    assert all(type(e.flux_ulx) is int and 0 <= e.flux_ulx < 2**63 for e in ctx.rays.entries)
    assert run.solutions[0].score.full


def _empty(run, status, root):
    assert run.result.search_status is status and not run.result.portfolio_sheet_ids
    assert not run.solutions and not run.manifests and not root.exists()
    assert len(run.result.lattice_hash) == 64


def test_active_height_interrupts_before_search(tmp_path):
    block = dict(neighbor_id="tower", footprint=_ring(-80, 6.1, 80, 14), h_min_m=0, h_max_m=90)
    path = tmp_path / "no-cad"
    run = _run(site=_site(neighbors=[block]), export_dir=path)
    _empty(run, contracts.SearchStatus.NEEDS_INPUT, path)
    assert run.result.uncertainty_kinds == {contracts.UncertaintyKind.NEIGHBOR_HEIGHT}
    assert run.outcome is None and not run.result.insolation_certified
    query = next(a for a in run.assessments if a.status is rays.LightStatus.QUERY)
    assert query.neighbor_id == "tower" and 0 < query.critical_height_m < 90


def test_quantization_gap_preserves_half_upper_mass(tmp_path):
    from lume import pipeline

    plan = json.loads(_house())
    plan["openings"].pop()
    impossible = geometry.ExactSize(width_m=99, height_m=1)
    options = geometry.LatticeOptions(spacing_m=10, cap=2, exact_sizes=(impossible,))
    folder = tmp_path / "gap"
    run = _run(
        mode=contracts.PlanMode.WITH_OPENINGS,
        plan=json.dumps(plan).encode(),
        lattice=options,
        lighting=pipeline.Lighting(delta_ulx=10**10),
        export_dir=folder,
    )
    _empty(run, contracts.SearchStatus.CERTIFICATE_INCONCLUSIVE, folder)
    assert run.result.z_minus == 0 and run.z_plus_mask == pytest.approx(0.5)
    assert run.outcome.status is inference.Decision.CERTIFICATE_INCONCLUSIVE


def test_no_light_has_proof_and_conflict_core(tmp_path):
    from lume import pipeline

    path = tmp_path / "dark"
    run = _run(lighting=pipeline.Lighting(threshold_ulx=10**12), export_dir=path)
    _empty(run, contracts.SearchStatus.INFEASIBLE_ON_LATTICE, path)
    assert run.result.z_plus_max == run.z_plus_mask == 0
    assert run.result.lattice_hash == run.compiled.context.lattice.lattice.lattice_hash
    core = run.result.quickxplain_core
    assert core == run.outcome.core and len(core) == 1
    assert not run.compiled.problem.conflict.feasible(core)


@pytest.mark.parametrize(
    "options",
    [
        dict(budget=inference.Budget(24, 1, lambda: False)),
        dict(limits=compiler.CompileLimits(max_width=0)),
    ],
)
def test_cancel_on_budget_or_separator_limit(options, tmp_path):
    target = tmp_path / "stopped"
    run = _run(export_dir=target, **options)
    _empty(run, contracts.SearchStatus.CANCELLED, target)
    if "budget" in options:
        assert run.outcome.batch is None and len(run.outcome.steps) == 1
        assert run.result.z_minus > 0
    else:
        assert run.outcome is None and run.compiled is None


def _layout(solution):
    shapes = {e.item_id: e.label for e in solution.sheet.items}
    return {o.opening_id: (o, shapes[o.opening_id]) for o in solution.plan.openings}


def test_inpaint_retraces_and_only_reopens_unlocked_domains():
    from lume import pipeline

    first = _run()
    base = first.solutions[0]
    slots = first.compiled.slots
    key = next(k for k, s in slots.items() if s.frame.wall_id == "west")
    mask = pipeline.Inpainting(reference=base, slots={key}, walls={"east", "south"})
    local = rays.LocalShade(lamella_permille=250)
    changed = _run(seed=207, mask=mask, lighting=pipeline.Lighting(local=local))
    assert changed.result.lattice_hash != first.result.lattice_hash
    assert changed.compiled.context.rays != first.compiled.context.rays
    assert changed.outcome.certificates == changed.compiled.problem.certificates
    assert len(changed.solutions) >= 2
    for name, slot in changed.compiled.slots.items():
        fixed = name == key or slot.frame.wall_id in mask.walls
        assert (len(slot.pool) == 1) == fixed
        if fixed:
            origin = slot.frame.opening_id
            assert all(_layout(s)[origin] == _layout(base)[origin] for s in changed.solutions)
    assert changed.solutions[0].score.flux_ulx < base.score.flux_ulx


def test_stale_masks_and_incompatible_candidates_fail_loudly():
    from lume import pipeline

    ref = _run().solutions[0]
    frozen = pipeline.Inpainting(reference=ref, walls={"north"})
    for wrong in (replace(frozen, slots={"unknown"}), replace(frozen, walls={"unknown"})):
        with pytest.raises(ValueError):
            _run(mask=wrong)
    for spacing in (4, 10):
        with pytest.raises(ValueError):
            _run(mask=frozen, lattice=geometry.LatticeOptions(width_m=0.65, spacing_m=spacing))
    with pytest.raises(ValueError):
        _run(mask=replace(frozen, reference=replace(ref, plan=None)))


@pytest.mark.parametrize("architecture", list(model.Architecture))
def test_checked_neural_provider_is_required(tmp_path, architecture, monkeypatch):
    from lume import pipeline

    mode = pipeline.ProviderMode(architecture.value)
    path = tmp_path / "weights"
    with pytest.raises(model.CheckpointError) as missing:
        _run(provider_mode=mode)
    assert missing.value.reason is model.CheckpointReason.MISSING
    with pytest.raises(model.CheckpointError):
        _run(provider_mode=mode, checkpoint=path)
    network = model.build_model(model.ModelConfig.compact(architecture), contracts.make_rng(83))
    digest = model.save_checkpoint(network, path)
    other = next(a for a in model.Architecture if a is not architecture)
    with pytest.raises(model.CheckpointError) as mismatch:
        _run(provider_mode=pipeline.ProviderMode(other.value), checkpoint=path)
    assert mismatch.value.reason is model.CheckpointReason.FORMAT
    with pytest.raises(model.CheckpointError) as corrupt:
        _run(provider_mode=mode, checkpoint=path, expected_sha256="0" * 64)
    assert corrupt.value.reason is model.CheckpointReason.CHECKSUM
    monkeypatch.setattr(model, "AnalyticPrior", pytest.fail)
    run = _run(provider_mode=mode, checkpoint=path, expected_sha256=digest, k=1, particles=4)
    assert len(run.solutions) == 1 and run.solutions[0].score.full
    assert len(run.outcome.steps) == 3


@pytest.mark.parametrize("k", [0, 4])
def test_bad_portfolio_size(k):
    with pytest.raises(ValueError):
        _run(k=k)


def _paths(compiled):
    wings, walls, slots = compiled.groups
    free = [k for k in slots if compiled.slots[k].fixed is None]
    # Нижний горизонт подтверждён хотя бы одним коротким окном у всех трёх путей.
    consistent = dict.fromkeys(wings + slots, 0) | {w: compiled.domains[w] - 1 for w in walls}
    near = consistent | {free[0]: 1}
    far = consistent | dict.fromkeys(free[1:], 1)
    return near, consistent, far, consistent, consistent | {free[0]: 2}


def test_rest_indices_scoring_diversity_and_physical_filter():
    size = geometry.ExactSize(width_m=1.115, height_m=1.0)
    grid = geometry.LatticeOptions(cap=3, exact_sizes=(size,), spacing_m=3)
    run = _run(lattice=grid)
    from lume.pipeline.selection import select_portfolio

    compiled = run.compiled
    batch = run.outcome.batch.model_copy(
        update={
            "trajectories": _paths(compiled),
            "log_weights": (0.0, -0.1, -0.5, -0.3, -inf),
        }
    )
    search = replace(run.outcome, batch=batch)
    ranked = select_portfolio(compiled, search, 3)
    assert [i for i, _ in ranked] == [1, 2, 0]
    assert ranked[0][1].score.horizon_error_m == 0
    assert ranked[-1][1].score.horizon_error_m > 0
    for index, result in ranked:
        assert result == compiler.compile_solution(compiled, search, index)
    stricter = tuple(replace(t, min_flux_ulx=10**14) for t in compiled.targets)
    assert not select_portfolio(replace(compiled, targets=stricter), search, 1)
    zero = search.certificates.model_copy(update={"z_minus": 0.0})
    assert not select_portfolio(compiled, replace(search, certificates=zero), 2)


def test_no_live_particle_does_not_authorize_output(monkeypatch, tmp_path):
    original = inference.search_trajectories

    def exhausted(provider, rng, options, problem):
        outcome = original(provider, rng, options, problem)
        assert outcome.batch is not None
        empty = outcome.batch.model_copy(update={"log_weights": (-inf,) * options.particles})
        return replace(outcome, batch=empty)

    monkeypatch.setattr(inference, "search_trajectories", exhausted)
    target = tmp_path / "dead"
    _empty(_run(export_dir=target), contracts.SearchStatus.CANCELLED, target)


def test_blank_wall_request_cannot_silently_leave_windows():
    from lume import pipeline

    output = pipeline.generate_portfolio(_request(brief="на востоке без окон"))
    if isinstance(output, intent.IntentRefusal):
        assert output.status is contracts.RefusalCode.NEEDS_INPUT
    else:
        assert isinstance(output, pipeline.Portfolio) and output.solutions
        assert all(o.wall_id != "east" for s in output.solutions for o in s.plan.openings)


def test_constraints_survive_a_freeze_and_impossible_relighting(tmp_path):
    from lume import pipeline

    source = _run(mode=contracts.PlanMode.WITH_OPENINGS).solutions[0]
    mask = pipeline.Inpainting(reference=source, walls={"north"})
    blackout = pipeline.Lighting(local=rays.LocalShade(shutter_permille=1000))
    path = tmp_path / "edit"
    stopped = _run(
        mode=contracts.PlanMode.WITH_OPENINGS, mask=mask, lighting=blackout, export_dir=path
    )
    _empty(stopped, contracts.SearchStatus.INFEASIBLE_ON_LATTICE, path)
    assert stopped.result.z_plus_max == 0 < source.result.z_minus


def test_preflight_invalid_binding():
    from lume import pipeline

    plan = json.loads(_house())
    plan["rooms"]["rooms"][0]["storey_index"] = 2
    answer = pipeline.generate_portfolio(_request(plan=json.dumps(plan).encode()))
    assert isinstance(answer, ingest.InputRefusal)
    assert answer.code is contracts.RefusalCode.INVALID_PLAN
