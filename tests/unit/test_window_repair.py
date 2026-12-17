# ruff: noqa: I001
import pytest

from genfacade import pipeline
from genfacade.models.stub import ModelError
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    EPS, BuildingType, Element, ElementClass, FacadeSheet, FixedField, ForbiddenZone, HouseSpec,
    Material, MaterialZone, Opening, OpeningKind, OpeningVariant, Roof, RoofKind, Rule, Side,
    SideFacade, VariantKind, ZoneRole,
)
from genfacade.token_error import TokenError
from genfacade.train.tokens import Answer
from genfacade.validate import errors, validate, validate_svg

EAVES, WIDTH = 3.25, 5.0
TRACE_KEYS = {"enabled", "initial_errors", "final_errors", "accepted_steps",
              "checked_candidates", "moves", "reverted"}
MOVE_KEYS = {"side", "element", "from_x_m", "to_x_m", "dx_m"}
RUN = pipeline.PlanRun(plan="house.svg", text="")


def _win(i, x, **kw):
    base = dict(id=i, cls=ElementClass.WINDOW, x_m=x, y_m=1.0, w_m=1.0, h_m=1.5, floor=1)
    return Element(**(base | kw))


def _sheet(elements, *, length=10.0, openings=(), forbidden=()):
    spec = HouseSpec(building_type=BuildingType.COTTAGE, floors=1, floor_heights_m=[2.75],
                     plinth_m=0.5, eaves_m=EAVES, roof=Roof(kind=RoofKind.FLAT),
                     materials=[Material(id="main", kind="plaster")])
    opens = list(openings) + [
        Opening(kind=OpeningKind.WINDOW, x_m=e.x_m, width_m=e.w_m) for e in elements
        if e.cls is ElementClass.WINDOW and FixedField.X in e.fixed
        and not any(abs(o.x_m - e.x_m) <= EPS and abs(o.width_m - e.w_m) <= EPS for o in openings)]
    sides = [(length, (0, -1), list(elements), opens, list(forbidden)),
             (WIDTH, (-1, 0), [], [], []), (length, (0, 1), [], [], []),
             (WIDTH, (1, 0), [], [], [])]
    facades = [SideFacade(
        side=Side(index=k, length_m=s, orientation=o, openings=op, forbidden=zs), elements=els,
        zones=[MaterialZone.rect(ZoneRole.MAIN, "main", (0.0, 0.0, s, EAVES))],
        silhouette=[(0.0, 0.0), (s, 0.0), (s, EAVES), (0.0, EAVES)])
        for k, (s, o, els, op, zs) in enumerate(sides)]
    return FacadeSheet(spec=spec, facades=facades)


def _hard(sheet, cfg):
    return errors(validate(sheet, cfg.checks))


def _assert_clean(sheet, cfg):
    assert _hard(sheet, cfg) == []
    svg = sheet_svg(sheet, cfg, annotations=False)
    assert errors(validate_svg(svg, sheet, cfg.checks)) == []


def _tuned(cfg, **layout):
    settings = cfg.models.layout.model_copy(update=layout)
    return cfg.model_copy(update={"models": cfg.models.model_copy(update={"layout": settings})})


def _enabled(cfg, max_candidates=8, **layout):
    return _tuned(cfg, window_repair=True, window_repair_max_candidates=max_candidates, **layout)


def _repair(sheet, cfg):
    from genfacade import window_repair
    return window_repair.repair(sheet, cfg)


def _assert_trace(trace):
    assert TRACE_KEYS <= trace.keys() and isinstance(trace["moves"], list)
    assert isinstance(trace["enabled"], bool) and isinstance(trace["reverted"], bool)
    assert all(isinstance(trace[k], int) for k in
               ("initial_errors", "final_errors", "accepted_steps", "checked_candidates"))
    assert all(MOVE_KEYS <= move.keys() for move in trace["moves"])


def _repaired(sheet, cfg):
    result, trace = _repair(sheet, cfg)
    _assert_trace(trace)
    _assert_clean(result, cfg)
    return result, trace


class _Fake:
    path = "fake-model.pt"

    def __init__(self, *answers):
        self.queue, self.calls = list(answers), 0

    def prompt(self, bare, mode, cfg):
        return "prompt"

    def answers(self, prompt, bare, seed, cfg, n):
        self.calls += 1
        return [i if isinstance(i, TokenError) else Answer([], i)
                for i in (self.queue.pop(0) for _ in range(n))]


def test_disabled_by_default_keeps_sheet_and_refuses(cfg):
    assert cfg.models.layout.window_repair is False
    assert cfg.models.layout.window_repair_max_candidates == 8
    bad = _sheet([_win("f", 2.0, fixed=[FixedField.X, FixedField.W]), _win("w", 2.6)])
    assert any(v.rule is Rule.OVERLAP for v in _hard(bad, cfg))
    fixed_cfg = _tuned(cfg, attempts=1)
    result, trace = _repair(bad, fixed_cfg)
    _assert_trace(trace)
    assert trace["enabled"] is False and result == bad
    assert trace["accepted_steps"] == trace["checked_candidates"] == 0 and trace["moves"] == []
    model = _Fake(bad)
    with pytest.raises(ModelError) as refused:
        pipeline.layout(_sheet([]), RUN, fixed_cfg, model)
    attempt = refused.value.attempts[0]
    assert model.calls == 1 and "ошибок валидатора" in attempt["error"] and "repair" not in attempt
    good = _sheet([_win("a", 1.0), _win("b", 4.0)])
    _assert_clean(good, _enabled(cfg))
    result, trace = _repair(good, _enabled(cfg))
    _assert_trace(trace)
    assert result == good and trace["enabled"] is True and trace["reverted"] is False
    assert trace["moves"] == [] and trace["initial_errors"] == trace["final_errors"] == 0
    assert trace["accepted_steps"] == trace["checked_candidates"] == 0


def test_nearest_x_with_child_and_tie_break(cfg):
    enabled = _enabled(cfg)
    fixed = _win("f", 2.0, fixed=[FixedField.X, FixedField.W])
    free = _win("w", 2.6)
    sill = Element(id="s", cls=ElementClass.SILL, x_m=2.6, y_m=0.94, w_m=1.0, h_m=0.06,
                   floor=1, parent="w")
    sheet = _sheet([fixed, free, sill],
                   openings=[Opening(kind=OpeningKind.WINDOW, x_m=2.0, width_m=1.0)])
    assert [v.rule for v in _hard(sheet, enabled)] == [Rule.OVERLAP]
    result, trace = _repaired(sheet, enabled)
    assert trace["enabled"] is True and (trace["initial_errors"], trace["final_errors"]) == (1, 0)
    assert trace["accepted_steps"] == 1 and 1 <= trace["checked_candidates"] <= 8
    m = trace["moves"][0]
    assert (m["side"], m["element"]) == (0, "w") and m["from_x_m"] == pytest.approx(2.6)
    assert m["to_x_m"] == pytest.approx(3.0) and m["dx_m"] == pytest.approx(0.4)
    front = result.facades[0]
    assert front.elements == [
        fixed, free.model_copy(update={"x_m": 3.0}), sill.model_copy(update={"x_m": 3.0})]
    assert front.zones == sheet.facades[0].zones
    assert result.facades[1:] == sheet.facades[1:] and result.spec == sheet.spec
    tie = _sheet([fixed, _win("w", 2.0)])
    assert [v.rule for v in _hard(tie, enabled)] == [Rule.OVERLAP]
    _, tie_trace = _repaired(tie, enabled)
    tie_move = tie_trace["moves"][0]
    assert tie_move["element"] == "w" and tie_move["to_x_m"] == pytest.approx(1.0)
    assert tie_move["dx_m"] == pytest.approx(-1.0)
    a = _win("a", 2.0, fixed=[FixedField.X, FixedField.W])
    b = _win("b", 3.5, fixed=[FixedField.X, FixedField.W])
    third = _sheet([a, b, _win("c", 2.6)])
    assert [v.rule for v in _hard(third, enabled)] == [Rule.OVERLAP] * 2
    result, trace = _repaired(third, enabled)
    assert trace["accepted_steps"] == 1
    move = trace["moves"][0]
    assert move["element"] == "c" and move["to_x_m"] == pytest.approx(1.0)
    by = {e.id: e for e in result.facades[0].elements}
    assert by["a"] == a and by["b"] == b and by["c"].x_m == pytest.approx(1.0)


UNCHANGED = [
    (Rule.OVERLAP, 10.0, [], {"fixed": [FixedField.X]}, []),
    (Rule.OVERLAP, 10.0, [], {"fixed": [FixedField.W]}, []),
    (Rule.OVERLAP, 10.0, [], {"variant": OpeningVariant(kind=VariantKind.ARCH)}, []),
    (Rule.OVERLAP, 10.0, [], {}, [Opening(kind=OpeningKind.WINDOW, x_m=2.6, width_m=1.0)]),
    (Rule.FORBIDDEN, 4.0, [ForbiddenZone(x0_m=1.0, x1_m=3.0)], {}, []),
]


@pytest.mark.parametrize(
    ("rule", "length", "forbidden", "extra", "openings"), UNCHANGED,
    ids=["fixed_x", "fixed_w", "arch", "plan", "forbidden_wall"])
def test_fixed_immovable_and_forbidden_not_moved(cfg, rule, length, forbidden, extra, openings):
    enabled = _enabled(cfg)
    free = _win("w", 2.6).model_copy(update=extra) if rule is Rule.OVERLAP else _win(
        "w", 0.9, w_m=1.2)
    elements = ([_win("f", 2.0, fixed=[FixedField.X, FixedField.W]), free]
                if rule is Rule.OVERLAP else [free])
    sheet = _sheet(elements, length=length, openings=openings, forbidden=forbidden)
    assert any(v.rule is rule for v in _hard(sheet, enabled))
    result, trace = _repair(sheet, enabled)
    _assert_trace(trace)
    assert result == sheet and trace["accepted_steps"] == 0 and trace["moves"] == []
    assert trace["final_errors"] == len(_hard(sheet, enabled)) == trace["initial_errors"]


@pytest.mark.parametrize(("limit", "fully_fixed"), [(1, False), (8, True)])
def test_multiple_conflicts_respect_candidate_limit(cfg, limit, fully_fixed):
    enabled = _enabled(cfg, max_candidates=limit)
    sheet = _sheet([
        _win("f1", 1.0, fixed=[FixedField.X, FixedField.W]), _win("w1", 1.6),
        _win("f2", 6.0, fixed=[FixedField.X, FixedField.W]), _win("w2", 6.6)])
    before = _hard(sheet, enabled)
    assert len(before) == 2 and all(v.rule is Rule.OVERLAP for v in before)
    result, trace = _repair(sheet, enabled)
    _assert_trace(trace)
    assert trace["checked_candidates"] <= limit and trace["initial_errors"] == 2
    if not fully_fixed:
        assert result == sheet and trace["final_errors"] == 2
        return
    _assert_clean(result, enabled)
    assert trace["final_errors"] == 0 and trace["accepted_steps"] == 2
    moves = {m["element"]: m["to_x_m"] for m in trace["moves"]}
    assert moves["w1"] == pytest.approx(2.0) and moves["w2"] == pytest.approx(7.0)


def test_pipeline_repair_and_token_error_calls(cfg):
    enabled = _enabled(cfg, attempts=3)
    bad = _sheet([_win("f", 2.0, fixed=[FixedField.X, FixedField.W]), _win("w", 2.6)])
    assert any(v.rule is Rule.OVERLAP for v in _hard(bad, enabled))
    model = _Fake(bad, bad, bad)
    result = pipeline.layout(_sheet([]), RUN, enabled, model)
    assert model.calls == 1 and result.raw == bad
    _assert_clean(result.sheet, enabled)
    assert result.sheet.facades[0].elements[1].x_m == pytest.approx(3.0)
    attempt = result.layout["attempts"][0]
    assert len(result.layout["attempts"]) == 1 and attempt["error"] is None
    _assert_trace(attempt["repair"])
    assert attempt["repair"]["moves"][0]["to_x_m"] == pytest.approx(3.0)
    good = _sheet([_win("a", 1.0)])
    model = _Fake(TokenError("последовательность оборвалась"), good)
    result = pipeline.layout(_sheet([]), RUN, _enabled(cfg, attempts=2), model)
    assert model.calls == 2
    _assert_clean(result.sheet, enabled)
    first, second = result.layout["attempts"]
    assert first["error"] == "ответ не разобран: последовательность оборвалась"
    assert "repair" not in first and "repair" not in second


def test_conflict_with_zone_moves_to_boundary_and_preserves_other_window(cfg):
    free, other = _win("w", 3.8), _win("q", 8.0)
    sheet = _sheet([free, other], forbidden=[ForbiddenZone(x0_m=2.0, x1_m=4.0)])
    assert [v.rule for v in _hard(sheet, cfg)] == [Rule.FORBIDDEN]
    result, trace = _repaired(sheet, _enabled(cfg))
    assert trace["moves"][0]["to_x_m"] == pytest.approx(4.0)
    assert result.facades[0].elements[1] == other
