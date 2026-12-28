"""Детали площадки проверяются по геометрии, а не по цвету или имени."""

import pytest
import shapely
from test_architecture import example

from lume.cad import model, ornament, roof_dormers
from lume.contracts import AttachedKind, MaterialKind, PlanOpening, RoofKind, get_style_rule
from lume.contracts.detailing import ColumnKind, RailingKind


def _entry(profile, kind=AttachedKind.PORCH, width=2.6, wall=5.0):
    _, _, data = example(profile, RoofKind.GABLE, model.Lighting.DAY, True)
    rule = get_style_rule(profile)
    porch = data.details.attached_volumes[0]
    col = rule.porch_column_kind if kind == AttachedKind.PORCH else ColumnKind.NONE
    return porch.model_copy(
        update=dict(
            offset_m=(wall - width) / 2,
            width_m=width,
            kind=kind,
            column_kind=col,
            column_count=0 if col == ColumnKind.NONE else 2,
            railing_kind=rule.porch_railing_kind,
            railing_height_m=1,
            step_count=0 if kind == AttachedKind.BALCONY else 3,
        )
    )


def _parts(volume, profile):
    return list(ornament.attached(volume, -0.5, False, profile))


@pytest.mark.parametrize("profile", [1, 5, 8, 11, 19])
def test_double_door_has_full_passage(profile):
    a = _entry(profile)
    door = PlanOpening(
        opening_id="front",
        wall_id=a.wall_id,
        offset_m=1.7,
        width_m=1.6,
        sill_m=0,
        height_m=2.2,
        is_main_entrance=True,
    )
    items = list(ornament.attached(a, -0.5, False, profile, opening=door))
    landing = shapely.box(1.70, 0, 3.3, 1.90)
    for layer in items:
        if layer.kind in (a.railing_kind, a.column_kind, "order", "brace"):
            assert layer.shape.intersection(landing).area < 1e-8
    first = next(part for part in items if part.kind == "step")
    x, _, u, z = first.shape.bounds
    assert x <= 1.7 + 1e-8 and u >= 3.3 - 1e-8 and z == a.floor_z_m


def test_tapered_columns_bear_on_deck():
    a = _entry(19, wall=6)
    cols = [part for part in _parts(a, 19) if part.kind is ColumnKind.TAPERED_PIER]
    assert len(cols) == 2
    for col in cols:
        x, y, u, v = col.shape.bounds
        assert x >= a.offset_m and u <= a.offset_m + a.width_m
        assert (y, v) == pytest.approx((a.floor_z_m, a.top_z_m - 0.13))


@pytest.mark.parametrize("profile", [8, 21])
def test_balcony_tracery(profile):
    a = _entry(profile, AttachedKind.BALCONY)
    guard = next(part for part in _parts(a, profile) if part.kind is a.railing_kind)
    assert sum(len(p.interiors) for p in shapely.get_parts(guard.shape)) >= 3
    if a.railing_kind is RailingKind.WROUGHT_IRON:
        assert guard.material == MaterialKind.METAL_PANEL
    assert guard.shape.bounds[::2] == pytest.approx((a.offset_m, a.offset_m + a.width_m))


def test_deck_has_separate_boards_at_door_level():
    a = _entry(5, AttachedKind.TERRACE_DECK, width=3.6)
    items = _parts(a, 5)
    planes = [part for part in items if part.kind is AttachedKind.TERRACE_DECK]
    assert len(planes) >= 2
    boards = planes[-1]
    assert boards.shape.bounds[3] == a.floor_z_m
    assert len(list(shapely.get_parts(boards.shape))) > 10
    assert planes[0].shape.bounds[3] == pytest.approx(boards.shape.bounds[1])
    assert next(part for part in items if part.kind == "step").shape.bounds[3] == a.floor_z_m


def test_round_log_sections_are_round():
    a = _entry(7)
    pole = next(part for part in _parts(a, 7) if part.kind is ColumnKind.ROUND_LOG)
    assert isinstance(pole, roof_dormers.Folded)
    assert len({(x, d) for f in pole.faces for x, z, d in f}) >= 10


def _compact(profile):
    from lume import data
    from lume.pipeline import showcase

    options = data.RichHouseOptions(
        recipe=data.Recipe(style_profile_id=profile), compact=data.CompactSize(width_m=6, depth_m=5)
    )
    case = showcase.certify(503, options)
    assert case.solution.details is not None
    return case.solution.details.attached_volumes


def test_compact_entrances_follow_material():
    def front(profile):
        return next(v for v in _compact(profile) if v.kind == AttachedKind.PORCH)

    steel, log = front(1), front(7)
    assert steel.roof_kind == RoofKind.FLAT
    assert log.roof_kind == RoofKind.GABLE
    assert steel.depth_m < log.depth_m


def test_guard_returns_stop_before_sill():
    from lume.cad import architecture

    sheet, scene, inputs = example(8, RoofKind.GABLE, model.Lighting.DAY, True)
    view = model.elevations(sheet, scene, inputs)[0]
    a = _entry(8, AttachedKind.TERRACE_DECK, width=3.6)
    window = view.holes[0].model_copy(
        update=dict(offset_m=a.offset_m - 0.1, width_m=1, sill_m=0.25)
    )
    from dataclasses import replace

    changed = replace(view, holes=(window,))
    volumes = inputs.details.model_copy(update=dict(attached_volumes=(a,)))
    items = architecture.facade(changed, inputs.model_copy(update=dict(details=volumes)))
    panel = next(part for part in items if ":side:0:rail" in part.name)
    assert min(-d for f in panel.faces for _, _, d in f) > 0.15


def test_unanchored_platform_uses_same_stair_proportion():
    porch = _entry(5)
    terrace = porch.model_copy(update=dict(kind=AttachedKind.TERRACE_DECK))
    spans = [
        next(p.shape.bounds for p in _parts(a, 5) if p.kind == "step") for a in (porch, terrace)
    ]
    assert spans[0] == spans[1]


@pytest.mark.parametrize("slot_index", [34, 45, 48])
def test_balcony_clear_of_corner_windows(slot_index):
    import numpy

    from lume.pipeline import hundred_gallery_slots, showcase

    case = hundred_gallery_slots()[slot_index - 1].solve()
    plan = case.solution.plan
    assert set(case.compiled.context.plan.openings) <= set(plan.openings)
    _, _, parts = showcase._scene(case.rich, case.solution, model.Lighting.DAY)

    def bounds(part):
        points = numpy.asarray(part.faces).reshape((-1, 3))
        return points.min(axis=0), points.max(axis=0)

    sides = [bounds(p) for p in parts if ":balcony:" in p.name and ":side:" in p.name]
    windows = [bounds(p) for p in parts if p.category in ("frame", "sill")]
    assert sides and windows
    for a, b in sides:
        for x, y in windows:
            gap = numpy.maximum(a - y, x - b)
            assert gap.max() >= 0.02 - 1e-6
