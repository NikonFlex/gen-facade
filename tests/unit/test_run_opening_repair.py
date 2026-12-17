"""Один шаг коррекции проёмов под местным карнизом участка после сборки (gf#695).

Красные сценарии спеки `generation: Привязка к сетке`: флаг выключен по умолчанию,
правится только выход свободного окна или обычной двери за верх одного участка,
проверяются лист и SVG, трасса попытки и полный откат.
"""

from xml.etree import ElementTree

import pytest
from repair_helpers import assert_clean, hard_errors, with_layout

from genfacade import parts, pipeline, schema
from genfacade.models import stub
from genfacade.models.stub import ModelError
from genfacade.render.svg import sheet_svg
from genfacade.validate import door_min_m, errors, validate, validate_svg

RUN = pipeline.PlanRun(plan="house.svg", text="")
TRACE_KEYS = {"checked_candidates", "applied", "reverted", "moves",
              "initial_errors", "final_errors"}
OUTSIDE = [schema.Rule.OUTSIDE, schema.Rule.OUTSIDE]
EXPECTED = {
    "r0_w": {"y_m": 0.90},
    "r0_s_w": {"y_m": 0.84},
    "r0_d": {"h_m": 2.00},
}


def _case(cfg):
    from test_run_heights import opening_case
    return opening_case(cfg)


def _repair(sheet, cfg):
    from genfacade import run_opening_repair
    return run_opening_repair.repair(sheet, cfg)


def _enabled(cfg):
    return with_layout(cfg, run_opening_repair=True, attempts=1)


def _element(sheet, ident):
    return next(e for e in sheet.facades[0].elements if e.id == ident)


def _replace(sheet, changes):
    f = sheet.facades[0]
    elements = [e.model_copy(update=changes[e.id]) if e.id in changes else e
                for e in f.elements]
    return sheet.model_copy(update={"facades": [
        f.model_copy(update={"elements": elements}), *sheet.facades[1:]]})


def _with_side(sheet, **update):
    f = sheet.facades[0]
    side = f.side.model_copy(update=update)
    return sheet.model_copy(update={"facades": [
        f.model_copy(update={"side": side}), *sheet.facades[1:]]})


def _assert_trace(trace, *, initial_errors, final_errors):
    assert TRACE_KEYS <= trace.keys()
    assert all(type(trace[k]) is int for k in
               ("checked_candidates", "initial_errors", "final_errors"))
    assert isinstance(trace["applied"], bool) and isinstance(trace["reverted"], bool)
    assert isinstance(trace["moves"], list)
    assert trace["initial_errors"] == initial_errors
    assert trace["final_errors"] == final_errors
    assert 0 <= trace["checked_candidates"] <= 1


def _assert_initial(sheet, cfg, rules):
    assert [v.rule for v in hard_errors(sheet, cfg)] == rules
    drawn = sheet_svg(sheet, cfg, annotations=False)
    assert [v.rule for v in errors(validate_svg(drawn, sheet, cfg.checks))] == rules


def _assert_changes(before, after, changes):
    assert after.spec == before.spec
    assert after.facades[1:] == before.facades[1:]
    fb, fa = before.facades[0], after.facades[0]
    assert (fa.side, fa.runs, fa.silhouette, fa.zones) == (
        fb.side, fb.runs, fb.silhouette, fb.zones)
    assert [e.id for e in fa.elements] == [e.id for e in fb.elements]
    for old, new in zip(fb.elements, fa.elements, strict=True):
        update = changes.get(old.id, {})
        assert new.model_dump(exclude=set(update)) == old.model_dump(exclude=set(update))
        for field, value in update.items():
            assert getattr(new, field) == pytest.approx(value)


def _parts_call(bare, cfg, raw, calls):
    def answer(sub):
        calls.append(sub)
        return pipeline.Checked(raw, raw, validate(raw, cfg.checks),
                                {"model": "fake", "attempts": [{"seed": 7}]})
    return pipeline._layout_parts(bare, cfg, answer, from_stub=False)


def _refusal(exc_info, calls):
    assert len(calls) == 1
    assert exc_info.value.code is schema.Refusal.MODEL_NO_ANSWER
    return exc_info.value.attempts


def _applied(trace):
    _assert_trace(trace, initial_errors=2, final_errors=0)
    assert trace["applied"] is True and trace["reverted"] is False
    assert trace["checked_candidates"] == 1 and trace["moves"]


def _rolled_back(result, trace, sheet, rules):
    _assert_trace(trace, initial_errors=len(rules), final_errors=len(rules))
    assert result == sheet
    assert trace["applied"] is False and trace["reverted"] is True
    assert trace["moves"] == [] and trace["checked_candidates"] <= 1
    if trace["checked_candidates"]:
        assert isinstance(trace.get("errors"), list) and len(trace["errors"]) == len(rules)


def test_disabled_by_default_keeps_sheet_and_pipeline_refusal(cfg):
    assert cfg.models.layout.run_opening_repair is False
    bare, raw, initial = _case(cfg)
    _assert_initial(initial, cfg, OUTSIDE)
    result, trace = _repair(initial, cfg)
    _assert_trace(trace, initial_errors=2, final_errors=2)
    assert result == initial
    assert trace["applied"] is False and trace["reverted"] is False
    assert trace["checked_candidates"] == 0 and trace["moves"] == []
    calls = []
    with pytest.raises(ModelError) as refused:
        _parts_call(bare, cfg, raw, calls)
    attempts = _refusal(refused, calls)
    assert len(attempts) == 2 and attempts[0]["seed"] == 7
    assert "seed" not in attempts[-1] and schema.Rule.OUTSIDE.value in attempts[-1]["error"]
    assert all("run_opening_repair" not in a for a in attempts)


def test_enabled_repairs_window_sill_and_door_under_low_cornice(cfg):
    enabled = _enabled(cfg)
    _, _, initial = _case(cfg)
    _assert_initial(initial, cfg, OUTSIDE)
    result, trace = _repair(initial, enabled)
    _applied(trace)
    assert isinstance(trace.get("errors"), list) and len(trace["errors"]) == 2
    assert any(schema.Rule.OUTSIDE.value in str(e) or "силуэт" in str(e)
               for e in trace["errors"])
    assert "r0_w" in str(trace["moves"]) and "r0_d" in str(trace["moves"])
    _assert_changes(initial, result, EXPECTED)
    window, sill, door = (_element(result, i) for i in ("r0_w", "r0_s_w", "r0_d"))
    assert (window.y_m, window.h_m, window.y_m + window.h_m) == (
        pytest.approx(0.90), pytest.approx(1.70), pytest.approx(2.60))
    assert (sill.y_m, sill.h_m, sill.y_m + sill.h_m) == (
        pytest.approx(0.84), pytest.approx(0.06), pytest.approx(0.90))
    assert (door.y_m, door.h_m, door.y_m + door.h_m) == (
        pytest.approx(0.60), pytest.approx(2.00), pytest.approx(2.60))
    assert (window.x_m, window.w_m) == (pytest.approx(1.0), pytest.approx(1.0))
    assert (door.x_m, door.w_m) == (pytest.approx(3.0), pytest.approx(0.90))
    assert window.y_m >= result.spec.plinth_m - schema.EPS
    norm = enabled.checks.norms[schema.GuidelineCheck.DOOR_HEIGHT]
    assert door.h_m >= door_min_m(norm, result.spec, door) - schema.EPS
    assert _element(result, "r1_o0") == _element(initial, "r1_o0")
    assert any(abs(o.x_m - 6.0) <= schema.EPS and abs(o.width_m - 1.0) <= schema.EPS
               for o in result.facades[0].side.openings)
    assert_clean(result, enabled)


def test_enabled_leaves_clean_sheet_untouched(cfg):
    enabled = _enabled(cfg)
    _, _, initial = _case(cfg)
    clean = _replace(initial, EXPECTED)
    _assert_initial(clean, cfg, [])
    result, trace = _repair(clean, enabled)
    _assert_trace(trace, initial_errors=0, final_errors=0)
    assert result == clean
    assert trace["applied"] is False and trace["reverted"] is False
    assert trace["checked_candidates"] == 0 and trace["moves"] == []


def test_pipeline_layout_parts_repairs_once_and_records_trace(cfg):
    enabled = _enabled(cfg)
    bare, raw, initial = _case(cfg)
    calls = []
    made = _parts_call(bare, enabled, raw, calls)
    assert len(calls) == 1 and not errors(made.violations)
    assert_clean(made.sheet, enabled)
    _assert_changes(initial, made.sheet, EXPECTED)
    # Checked.raw должен по-прежнему описывать весь дом, даже при одной группе этажности.
    floors, (_, pcs) = next(iter(parts.sub_sheets(bare).items()))
    assert made.raw == parts.merge(bare, {floors: raw}, {floors: pcs})
    assert _element(made.raw, "r0_d").h_m == _element(initial, "r0_d").h_m
    attempts = made.layout["attempts"]
    assert len(attempts) == 1 and attempts[0]["seed"] == 7
    _applied(attempts[0]["run_opening_repair"])


def test_pipeline_refuses_when_candidate_svg_broken(cfg, monkeypatch):
    enabled = _enabled(cfg)
    bare, raw, _ = _case(cfg)
    calls = []
    monkeypatch.setattr(ElementTree, "tostring", lambda *args, **kwargs: "<broken")
    with pytest.raises(ModelError) as refused:
        _parts_call(bare, enabled, raw, calls)
    attempts = _refusal(refused, calls)
    assert schema.Rule.OUTSIDE.value in str(refused.value)
    assert len(attempts) == 2
    assert attempts[0]["seed"] == 7 and "seed" not in attempts[-1]
    trace = attempts[0]["run_opening_repair"]
    _assert_trace(trace, initial_errors=2, final_errors=2)
    assert trace["applied"] is False and trace["reverted"] is True
    assert trace["moves"] == [] and trace["checked_candidates"] <= 1


def test_enabled_stub_records_violations_without_repair(cfg, monkeypatch):
    assert "run_opening_repair" in type(cfg.models.layout).model_fields
    enabled = _enabled(cfg)
    assert enabled.models.layout.run_opening_repair is True
    bare, _, _ = _case(cfg)
    calls = []

    def stub_layout(sheet, ctx):
        from test_run_heights import opening_model
        calls.append(sheet.spec.floors)
        return opening_model(sheet)

    monkeypatch.setattr(stub, "layout_all", stub_layout)
    made = pipeline.layout(bare, RUN, enabled)
    assert calls == [1]
    assert made.layout["attempts"] == [] and made.layout["model"] == "stub"
    assert "run_opening_repair" not in made.layout
    assert "run_opening_repair" not in str(made.layout.get("parts", {}))
    assert [v.rule for v in errors(made.violations)] == OUTSIDE
    window, door = (_element(made.sheet, i) for i in ("r0_w", "r0_d"))
    assert (window.y_m, window.y_m + window.h_m) == (
        pytest.approx(1.10), pytest.approx(2.80))
    assert (door.y_m, door.h_m, door.y_m + door.h_m) == (
        pytest.approx(0.60), pytest.approx(2.10), pytest.approx(2.70))


def _window_too_tall(sheet):
    return _replace(sheet, {
        "r0_w": {"y_m": 0.60, "h_m": 2.10},
        "r0_s_w": {"y_m": 0.54},
        "r0_d": {"h_m": 2.00},
    })


def _door_below_min(sheet):
    return _replace(sheet, {
        "r0_w": {"y_m": 0.90},
        "r0_s_w": {"y_m": 0.84},
        "r0_d": {"y_m": 0.90, "h_m": 1.80},
    })


def _plan_window(sheet):
    f = sheet.facades[0]
    opening = schema.Opening(kind=schema.OpeningKind.WINDOW, x_m=1.0, width_m=1.0)
    sheet = _with_side(sheet, openings=[*f.side.openings, opening])
    return _replace(sheet, {
        "r0_w": {"fixed": [schema.FixedField.X, schema.FixedField.W]},
        "r0_d": {"h_m": 2.00},
    })


def _arched_window(sheet):
    return _replace(sheet, {
        "r0_w": {"variant": schema.OpeningVariant(kind=schema.VariantKind.ARCH)},
        "r0_d": {"h_m": 2.00},
    })


def _crossing_window(sheet):
    return _replace(sheet, {
        "r0_w": {"x_m": 4.30},
        "r0_s_w": {"x_m": 4.25},
        "r0_d": {"h_m": 2.00},
    })


def _extra_forbidden(sheet):
    zone = schema.ForbiddenZone(x0_m=1.0, x1_m=2.0)
    return _with_side(sheet, forbidden=[*sheet.facades[0].side.forbidden, zone])


@pytest.mark.parametrize(
    ("build", "rules"),
    [
        (_window_too_tall, [schema.Rule.OUTSIDE]),
        (_door_below_min, [schema.Rule.OUTSIDE]),
        (_plan_window, [schema.Rule.OUTSIDE]),
        (_arched_window, [schema.Rule.OUTSIDE]),
        (_crossing_window, [schema.Rule.OUTSIDE]),
        (_extra_forbidden, [*OUTSIDE, schema.Rule.FORBIDDEN]),
    ],
    ids=["window_too_tall", "door_below_min", "plan_window", "arched_window",
         "crossing_runs", "extra_error"],
)
def test_rolls_back_when_not_applicable(cfg, build, rules):
    enabled = _enabled(cfg)
    _, _, initial = _case(cfg)
    sheet = build(initial)
    _assert_initial(sheet, cfg, rules)
    result, trace = _repair(sheet, enabled)
    _rolled_back(result, trace, sheet, rules)


def test_partial_impossible_repair_rolls_back_whole_sheet(cfg):
    enabled = _enabled(cfg)
    _, _, initial = _case(cfg)
    sheet = _replace(initial, {
        "r0_w": {"y_m": 0.60, "h_m": 2.10},
        "r0_s_w": {"y_m": 0.54},
    })
    _assert_initial(sheet, cfg, OUTSIDE)
    result, trace = _repair(sheet, enabled)
    _rolled_back(result, trace, sheet, OUTSIDE)
    assert _element(result, "r0_w").y_m == pytest.approx(0.60)
    assert _element(result, "r0_d").y_m == pytest.approx(0.60)
    assert _element(result, "r0_d").h_m == pytest.approx(2.10)


def test_candidate_with_new_hard_error_rolls_back_whole_sheet(cfg):
    enabled = _enabled(cfg)
    _, _, initial = _case(cfg)
    low = schema.Element(id="low", cls=schema.ElementClass.WINDOW, x_m=1.0, y_m=0.60,
                         w_m=1.0, h_m=0.40, floor=1)
    sheet = _replace(initial, {"r0_d": {"h_m": 2.00}})
    elements = [*sheet.facades[0].elements, low]
    sheet = sheet.model_copy(update={"facades": [
        sheet.facades[0].model_copy(update={"elements": elements}),
        *sheet.facades[1:]]})
    _assert_initial(sheet, cfg, [schema.Rule.OUTSIDE])
    moved = _replace(sheet, EXPECTED)
    assert {v.rule for v in hard_errors(moved, cfg)} == {schema.Rule.OVERLAP}
    result, trace = _repair(sheet, enabled)
    _rolled_back(result, trace, sheet, [schema.Rule.OUTSIDE])


@pytest.mark.parametrize("changes", [
    {"r0_w": {"h_m": 2.005}, "r0_d": {"h_m": 2.0}},
    {"r0_w": {"y_m": 0.9}, "r0_s_w": {"y_m": 0.84}, "r0_d": {"y_m": 0.805}},
])
def test_floor_and_door_minimum_cannot_be_undercut_by_five_mm(cfg, changes):
    """Допуск к совпадению разметки не разрешает строить новый объект ниже предела."""
    _, _, initial = _case(cfg)
    sheet = _replace(initial, changes)
    rules = [schema.Rule.OUTSIDE]
    _assert_initial(sheet, cfg, rules)
    result, trace = _repair(sheet, _enabled(cfg))
    _rolled_back(result, trace, sheet, rules)


def test_door_from_plan_and_its_canopy_follow_the_local_top(cfg):
    _, _, initial = _case(cfg)
    door = schema.Opening(kind=schema.OpeningKind.DOOR, x_m=3.0, width_m=0.9)
    sheet = _with_side(initial, openings=[door, *initial.facades[0].side.openings])
    sheet = _replace(sheet, {"r0_d": {"fixed": [schema.FixedField.X, schema.FixedField.W]},
                             "r0_w": {"y_m": 0.9}, "r0_s_w": {"y_m": 0.84}})
    canopy = schema.Element(id="cap", cls=schema.ElementClass.CANOPY, parent="r0_d", floor=1,
                            x_m=2.95, y_m=2.7, h_m=0.1, w_m=1.0)
    sheet.facades[0].elements.append(canopy)
    _assert_initial(sheet, cfg, OUTSIDE)
    result, trace = _repair(sheet, _enabled(cfg))
    _applied(trace)
    _assert_changes(sheet, result, {"r0_d": {"h_m": 1.9}, "cap": {"y_m": 2.5}})
    assert_clean(result, cfg)


def test_window_in_plan_stays_put_without_fixed_fields(cfg):
    _, _, initial = _case(cfg)
    sheet = _replace(_plan_window(initial), {"r0_w": {"fixed": []}})
    result, trace = _repair(sheet, _enabled(cfg))
    _rolled_back(result, trace, sheet, [schema.Rule.OUTSIDE])


def test_free_window_above_a_plan_window_can_move(cfg):
    _, _, initial = _case(cfg)
    sheet = _replace(_plan_window(initial), {
        "r0_w": {"floor": 2, "y_m": 1.65, "h_m": 1.1, "fixed": []},
        "r0_s_w": {"floor": 2, "y_m": 1.59},
    })
    sheet = sheet.model_copy(update={"spec": sheet.spec.model_copy(update={
        "floors": 2, "floor_heights_m": [0.85, 2.25]})})
    for f in sheet.facades:
        f.runs[:] = [r.model_copy(update={"floors": 2}) for r in f.runs]
    ground = schema.Element(id="ground", cls=schema.ElementClass.WINDOW,
                            x_m=1., y_m=0.65, w_m=1., h_m=0.7, floor=1)
    sheet.facades[0].elements.append(ground)
    _assert_initial(sheet, cfg, [schema.Rule.OUTSIDE])
    result, trace = _repair(sheet, _enabled(cfg))
    assert trace["applied"]
    _assert_changes(sheet, result, {"r0_w": {"y_m": 1.5}, "r0_s_w": {"y_m": 1.44}})
    assert_clean(result, cfg)
