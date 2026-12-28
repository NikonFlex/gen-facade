"""Регрессии по геометрии витрины gf#936."""

from dataclasses import replace

from lume import contracts, pipeline
from lume.metrics_core.inputs import MetricsEvaluationInput
from lume.metrics_core.rules import geometry_rules


def case(number):
    h = pipeline.hundred_gallery_slots()[number - 1].solve().project()
    return MetricsEvaluationInput(
        plan=h.plan, sheet=h.sheet, spec=h.rich_case.case.inputs.spec, details=h.details
    )


def test_rear_openings_clear_corners():
    assert not geometry_rules(case(2)).corner_margin_violations


def test_pane_width_counts_each_sash():
    data = case(14)
    assert not geometry_rules(data).pane_size_violations
    parts = data.details.opening_details
    broken = tuple(
        d.model_copy(update=dict(muntin_cols=3, sash_count=2))
        if d.opening_id.endswith("-bath")
        else d
        for d in parts
    )
    altered = replace(data, details=data.details.model_copy(update=dict(opening_details=broken)))
    assert geometry_rules(altered).pane_size_violations == 2


def test_attic_in_gable_and_outside_slope():
    data = case(12)
    zones = data.details.finish_zones
    assert any(z.role is contracts.WallZoneRole.GABLE_FIELD for z in zones)
    assert not geometry_rules(data).window_bounds_violations
    moved = tuple(
        o.model_copy(update=dict(offset_m=0)) if o.opening_id.endswith("-attic") else o
        for o in data.plan.openings
    )
    altered = replace(data, plan=data.plan.model_copy(update=dict(openings=moved)))
    assert geometry_rules(altered).window_bounds_violations == 2


def test_decor_contact_at_near_coincident_heights():
    # У дома 33 две высоты различаются в пределах округления float.
    data = case(33)
    assert geometry_rules(data).overlap_count == 0


def test_bay_generated_axes_clear_corners():
    assert not geometry_rules(case(5)).corner_margin_violations
