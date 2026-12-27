"""gf#912. Эталонный дом, контрпримеры и сопоставимость методов."""

from dataclasses import FrozenInstanceError, replace

import numpy
import pytest

from lume import contracts
from lume.data.cottages import cottage_plan, flat_site, house_spec
from lume.data.records import Recipe


def _case(blank=False):
    recipe = Recipe(full_storeys=2)
    rng = contracts.make_rng(12)
    plan = cottage_plan(recipe, rng)
    if blank:
        plan = plan.model_copy(update=dict(mode=contracts.PlanMode.BLANK_CUBE, openings=()))
    spec = house_spec(recipe, rng).model_copy(
        update=dict(palette=contracts.get_style_rule(1).palette)
    )
    return plan, flat_site(), spec


def _input():
    from lume.pipeline.baselines import run_rule_based_baseline

    return run_rule_based_baseline(*_case()).evaluation


def _score(case, **changes):
    from lume.metrics_core import evaluate_five_metric_groups

    return evaluate_five_metric_groups(replace(case, **changes))


def _change(obj, **fields):
    return obj.model_copy(update=fields)


def _plan(case, *openings):
    return _change(case.plan, openings=openings)


def test_methods_replay_and_comparison():
    from lume.metrics_core import FiveGroupMetricsReport
    from lume.pipeline import baselines

    args = _case(True)
    methods = (
        baselines.run_rule_based_baseline,
        baselines.run_random_valid_baseline,
        baselines.run_raster_vectorize_baseline,
    )
    runs = [method(*args, seed=7) for method in methods]
    assert runs == [method(*args, seed=7) for method in methods]
    assert runs[1].plan_with_openings != methods[1](*args, seed=8).plan_with_openings
    variants = {r.method_id: r for r in runs}
    table = baselines.compare_methods_on_case(
        variants | {"MaskGIT": runs[0].evaluation, "AR": runs[1].evaluation}
    )
    assert len(table) == 5 and table["AR"] == runs[1].metrics
    for run in runs:
        assert isinstance(table[run.method_id], FiveGroupMetricsReport)
        assert run.sheet.meshes_3d and run.details.opening_details
        assert run.metrics.geometry.valid_ratio == 1
        assert run.metrics.novelty.total_flux_ulx > 0
    with pytest.raises(FrozenInstanceError):
        runs[0].metrics.geometry = None


def test_components_and_fixed():
    from lume.pipeline.baselines import component_boxes, run_raster_vectorize_baseline

    mask = numpy.array([[1, 1, 0], [1, 0, 1]], dtype=numpy.uint8)
    assert list(component_boxes(mask)) == [(0, 0, 2, 2), (2, 1, 3, 2)]
    args = _case()
    result = run_raster_vectorize_baseline(*args)
    assert set(args[0].openings) <= set(result.plan_with_openings.openings)
    assert result.metrics.consistency.mode2_max_drift_m <= 1e-8


def test_geometry_and_overlap():
    case = _input()
    door, win, other, *_ = case.plan.openings
    zone = contracts.ForbiddenZone(
        wall_id=win.wall_id, start_m=1, end_m=4, reason=contracts.ForbiddenReason.STAIR_CORE
    )
    broken = _plan(
        case, _change(door, width_m=0.8, sill_m=0.1), win, _change(other, offset_m=2.1, height_m=8)
    )
    broken = _change(broken, forbidden_zones_floor1=(zone,))
    score = _score(case, plan=broken).geometry
    assert score.valid_ratio < _score(case).geometry.valid_ratio
    assert score.overlap_count == score.door_norm_violations == 1
    assert score.forbidden_zone_violations == 2 and score.rule_messages
    assert score.window_bounds_violations == 1
    tiny = _change(win, offset_m=0.1, width_m=0.15, sill_m=-0.1)
    result = _score(case, plan=_plan(case, tiny)).geometry
    assert result.corner_margin_violations == result.pane_size_violations == 1
    assert result.window_bounds_violations == 1


def _decor(case, item):
    palette = case.spec.palette
    return contracts.DecorPlacement(
        decor_id="panel",
        wall_id=case.plan.openings[1].wall_id,
        kind=contracts.DecorElementKind.PILASTER,
        catalog_item_id=item,
        polygon_m=tuple(contracts.Point2D(x=x, y=y) for x, y in ((2, 0), (3, 0), (3, 3), (2, 3))),
        color=palette.primary_color,
        material=palette.primary_material,
        projection_m=0.12,
        style_evidence=contracts.StyleEvidence.ATTESTED,
    )


def test_decor_evidence_and_overrides():
    from lume.contracts.style_registry import (
        RecipeOrigin,
        load_style_registry,
        resolve_profile_recipe,
    )

    case = _input()
    recipe = resolve_profile_recipe(load_style_registry(), 1)
    item = next(e.item_id for e in recipe if e.origin == RecipeOrigin.DETERMINISTIC_FALLBACK)
    panel = _decor(case, item)
    details = _change(case.details, decor_placements=(panel,))
    bad = _score(case, details=details)
    assert bad.geometry.overlap_count == 1 and bad.alignment.style_attested_ratio == 0
    override = contracts.UserOverride(
        target_id="house", field_name="catalog_item_id", value_text=str(item)
    )
    spec = _change(case.spec, user_overrides=(override,))
    explicit = _change(panel, style_evidence=contracts.StyleEvidence.USER_OVERRIDE)
    good = _score(case, spec=spec, details=_change(details, decor_placements=(explicit,)))
    assert good.alignment.style_attested_ratio == good.alignment.brief_clauses_satisfied_ratio == 1
    assert _score(case, spec=spec).alignment.brief_clauses_satisfied_ratio < 1
    shifted = tuple(contracts.Point2D(x=p.x + 2, y=p.y) for p in panel.polygon_m)
    clear = _change(details, decor_placements=(_change(panel, polygon_m=shifted),))
    assert _score(case, details=clear).geometry.overlap_count == 0


def test_door_platform_and_stack():
    case = _input()
    door = _change(case.plan.openings[0], sill_m=0.12)
    color = case.details.roof_color
    porch = contracts.AttachedVolume(
        volume_id="steps",
        wall_id=door.wall_id,
        anchor_opening_id=door.opening_id,
        kind=contracts.AttachedKind.PORCH,
        offset_m=6,
        width_m=2,
        depth_m=1,
        floor_z_m=0.12,
        top_z_m=3,
        roof_kind=contracts.RoofKind.SHED,
        step_count=3,
        column_kind=contracts.ColumnKind.NONE,
        column_count=0,
        railing_kind=contracts.RailingKind.NONE,
        railing_height_m=0,
        primary_color=color,
        trim_color=color,
    )
    stack = contracts.RoofStackRecord(
        stack_id="a", kind=contracts.RoofStackKind.CHIMNEY, height_above_roof_m=0.3
    )
    for roof in (contracts.RoofKind.FLAT, contracts.RoofKind.GABLE):
        sheet = _change(case.sheet, roof_kind=roof, roof_stacks=(stack,))
        details = _change(case.details, attached_volumes=(porch,))
        score = _score(case, sheet=sheet, details=details, plan=_plan(case, door)).geometry
        assert score.chimney_violations == 1 and score.door_norm_violations == 0


def test_corners_and_fixed_drift():
    case = _input()
    base = _score(case).consistency
    assert base.consistency_score == 1 and base.corner_phase_coherent
    wall, *rest = case.sheet.walls_2d
    sheet = _change(case.sheet, walls_2d=(_change(wall, height_m=7), *rest))
    zones = tuple(
        _change(
            z, corner_phase_m=0.023, polygon_m=tuple(_change(p, y=p.y + 0.12) for p in z.polygon_m)
        )
        if z.wall_id == wall.wall_id
        else z
        for z in case.details.finish_zones
    )
    details = _change(case.details, finish_zones=zones)
    door, win, *others = case.plan.openings
    plan = _plan(case, _change(win, offset_m=2.04), *others)
    result = _score(case, plan=plan, sheet=sheet, details=details).consistency
    assert result.corner_eave_mismatch_m == 1
    assert result.corner_plinth_mismatch_m == pytest.approx(0.12)
    assert result.corner_belt_mismatch_m == pytest.approx(0.12)
    assert result.mode2_missing_count == 1 and not result.corner_phase_coherent
    assert result.mode2_max_drift_m == pytest.approx(0.04)
    assert result.consistency_score < base.consistency_score


def test_brief_and_palette():
    case = _input()
    base = _score(case)
    assert base.alignment.style_palette_match
    assert base.alignment.brief_clauses_satisfied_ratio == 1
    assert base.harmony.palette_60_30_10_exact
    assert base.harmony.glazing_to_wall_ratio > 0
    assert 0 < base.harmony.svd_rank1_ratio <= 1
    assert base.harmony.axis_alignment_error_m == pytest.approx(0)
    assert base.harmony.horizon_alignment_error_m == pytest.approx(0)
    color = _change(case.spec.palette.primary_color, chroma=0.4)
    palette = _change(case.spec.palette, primary_color=color, primary_pct=70, secondary_pct=20)
    details = _change(
        case.details,
        roof_color=color,
        opening_details=tuple(
            _change(d, trim_color=color, frame_color=color) for d in case.details.opening_details
        ),
    )
    score = _score(
        case,
        spec=_change(case.spec, palette=palette, full_storeys=1),
        details=details,
        requested_roof=contracts.RoofKind.FLAT,
    )
    assert score.alignment.alignment_score < base.alignment.alignment_score
    assert not score.alignment.style_palette_match
    assert not score.harmony.palette_60_30_10_exact
    assert score.harmony.wall_trim_delta_l == score.harmony.wall_roof_delta_l == 0
    assert score.harmony.oklch_harmony_score < base.harmony.oklch_harmony_score


def test_physics_novelty_and_layout():
    from lume.metrics_core import RoomTarget, house_signature

    case = _input()
    original = house_signature(case.plan)
    copy = _score(case, train_signatures=(original,))
    assert not copy.novelty.memorization_free and copy.novelty.nearest_train_distance == 0
    changed = list(case.plan.openings)
    changed[3] = _change(changed[3], offset_m=2.25, sill_m=4.1)
    plan = _plan(case, *changed)
    target = RoomTarget("dark", (case.samples[0].slot_id,), 10**15, 0)
    result = _score(
        case,
        plan=plan,
        targets=(target,),
        train_signatures=(original,),
        portfolio=(case.plan, plan, case.plan),
    )
    assert result.novelty.memorization_free and result.novelty.nearest_train_distance > 0
    assert 0 < result.novelty.portfolio_diversity_score < 1
    assert not result.novelty.light_privacy_full
    assert result.harmony.axis_alignment_error_m == pytest.approx(0.25)
    assert result.harmony.horizon_alignment_error_m == pytest.approx(0.2)
    empty = _score(case, plan=_plan(case), samples=(), targets=(), rays=None, reference_plan=None)
    assert empty.harmony.svd_rank1_ratio == empty.novelty.total_flux_ulx == 0
    assert not empty.novelty.light_privacy_full


def test_blocked_slot_and_unmeasured_input():
    from lume.metrics_core import MetricsEvaluationInput
    from lume.pipeline.baselines import run_random_valid_baseline

    plan, site, spec = _case(True)
    zone = contracts.ForbiddenZone(
        wall_id="wall-1", start_m=0, end_m=11, reason=contracts.ForbiddenReason.INTERIOR_PARTITION
    )
    result = run_random_valid_baseline(_change(plan, forbidden_zones_floor1=(zone,)), site, spec)
    assert result.metrics.geometry.forbidden_zone_violations == 0
    data = MetricsEvaluationInput(
        plan=result.plan_with_openings, spec=spec, sheet=result.sheet, details=result.details
    )
    assert not _score(data).novelty.light_privacy_full
    assert _score(data).harmony.glazing_to_wall_ratio > 0
    override = contracts.UserOverride(target_id="missing", field_name="width_m", value_text="1.2")
    assert (
        _score(data, spec=_change(spec, user_overrides=(override,))).alignment.alignment_score < 1
    )
