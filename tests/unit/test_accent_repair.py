"""Ограниченная привязка акцентной отделки к опорам (gf#688).

Красные сценарии спеки `generation: Привязка к сетке` и контракта задачи: флаг по умолчанию
выключен, правится только единственная прямоугольная зона accent на обычной стене, проверяются
лист и SVG, трасса отделена от `window_repair`.
"""

import pytest
import shapely
from repair_helpers import QueueModel, with_layout

from genfacade import pipeline
from genfacade.models.stub import ModelError
from genfacade.render.svg import sheet_svg
from genfacade.schema import (
    EPS,
    BuildingType,
    Element,
    ElementClass,
    FacadeSheet,
    ForbiddenZone,
    HouseSpec,
    Material,
    MaterialZone,
    Roof,
    RoofKind,
    Rule,
    Side,
    SideFacade,
    WallRun,
    ZoneRole,
)
from genfacade.token_error import TokenError
from genfacade.train.tokens import Answer
from genfacade.unfold import plan_corners
from genfacade.validate import errors, validate, validate_svg

EAVES, WALL = 3.0, 10.0
BASE_ACCENT = (2.18, 0.75, 3.68, 2.2)
RUN = pipeline.PlanRun(plan="house.svg", text="")
TRACE_KEYS = {"enabled", "checked_candidates", "applied", "reverted"}
APPLIED_KEYS = {"axis", "side", "zone_index", "deltas_m", "area_delta_m2"}
ORIENTATIONS = ((0, -1), (-1, 0), (0, 1), (1, 0))


def _win(i="w", x=2.0, y=1.0, w=1.5, h=1.4, floor=1):
    return Element(id=i, cls=ElementClass.WINDOW, x_m=x, y_m=y, w_m=w, h_m=h, floor=floor)


def _accent(box):
    return MaterialZone.rect(ZoneRole.ACCENT, "accent", box)


def _base_zones(length, eaves, plinth, with_plinth=True):
    if not with_plinth:
        return [MaterialZone.rect(ZoneRole.MAIN, "main", (0.0, 0.0, length, eaves))]
    return [
        MaterialZone.rect(ZoneRole.PLINTH, "plinth", (0.0, 0.0, length, plinth)),
        MaterialZone.rect(ZoneRole.MAIN, "main", (0.0, plinth, length, eaves)),
    ]


def _sheet(windows=(), *, accent=None, shape=None, extra_zones=(), length=WALL, floors=1,
           eaves=EAVES, plinth=0.5, side=0, forbidden=(), runs=(), with_plinth=True):
    heights = [(eaves - plinth) / floors] * floors
    spec = HouseSpec(
        building_type=BuildingType.COTTAGE, floors=floors, floor_heights_m=heights,
        plinth_m=plinth, eaves_m=eaves, roof=Roof(kind=RoofKind.FLAT),
        materials=[Material(id=i, kind="plaster") for i in ("main", "plinth", "accent")])
    facades = []
    for k, orientation in enumerate(ORIENTATIONS):
        size = length if k % 2 == side % 2 else 5.0
        zones = _base_zones(size, eaves, plinth, with_plinth)
        elements, fz, rs = [], [], []
        if k == side:
            elements, fz, rs = list(windows), list(forbidden), list(runs)
            if accent is not None:
                zones.append(_accent(accent))
            if shape is not None:
                zones.append(MaterialZone(role=ZoneRole.ACCENT, material="accent", shape=shape))
            zones.extend(extra_zones)
        facades.append(SideFacade(
            side=Side(index=k, length_m=size, orientation=orientation, forbidden=fz),
            elements=elements, zones=zones, runs=rs,
            silhouette=[(0.0, 0.0), (size, 0.0), (size, eaves), (0.0, eaves)]))
    plan_corners([f.side for f in facades])
    return FacadeSheet(spec=spec, facades=facades)


def _hard(sheet, cfg):
    return errors(validate(sheet, cfg.checks))


def _assert_clean(sheet, cfg):
    assert _hard(sheet, cfg) == []
    svg = sheet_svg(sheet, cfg, annotations=False)
    assert errors(validate_svg(svg, sheet, cfg.checks)) == []


def _repair(sheet, cfg):
    from genfacade import accent_repair
    return accent_repair.repair(sheet, cfg)


def _enabled(cfg, **layout):
    return with_layout(cfg, accent_repair=True, **layout)


def _assert_trace(trace, *, enabled):
    assert TRACE_KEYS <= trace.keys()
    assert trace["enabled"] is enabled
    assert isinstance(trace["checked_candidates"], int)
    assert 0 <= trace["checked_candidates"] <= 8
    assert isinstance(trace["applied"], bool) and isinstance(trace["reverted"], bool)


def _assert_applied(trace, *, axis, side, zone_index, deltas, area_delta):
    _assert_trace(trace, enabled=True)
    assert trace["applied"] is True and trace["reverted"] is False
    assert APPLIED_KEYS <= trace.keys() and trace["axis"] == axis
    assert (trace["side"], trace["zone_index"]) == (side, zone_index)
    assert isinstance(trace["deltas_m"], list) and len(trace["deltas_m"]) == 2
    assert trace["deltas_m"] == pytest.approx(list(deltas))
    assert trace["area_delta_m2"] == pytest.approx(area_delta)


def _bounds(zone):
    xs, ys = zip(*zone.shape, strict=True)
    return (min(xs), min(ys), max(xs), max(ys))


def _assert_preserved(before, after, side, zone_index):
    assert after.spec == before.spec
    others = [k for k in range(len(before.facades)) if k != side]
    assert [after.facades[k] for k in others] == [before.facades[k] for k in others]
    fb, fa = before.facades[side], after.facades[side]
    assert fa.side == fb.side and fa.elements == fb.elements
    assert fa.silhouette == fb.silhouette and fa.runs == fb.runs
    assert len(fa.zones) == len(fb.zones)
    kept_after = [z for k, z in enumerate(fa.zones) if k != zone_index]
    kept_before = [z for k, z in enumerate(fb.zones) if k != zone_index]
    assert kept_after == kept_before
    za, zb = fa.zones[zone_index], fb.zones[zone_index]
    assert (za.role, za.material) == (zb.role, zb.material)


def _uncovered(sheet, side):
    f = sheet.facades[side]
    covered = shapely.unary_union([shapely.Polygon(z.shape) for z in f.zones])
    return shapely.Polygon(f.silhouette).difference(covered).area


class Fake(QueueModel):
    def answers(self, prompt, bare, seed, cfg, n):
        self.calls += 1
        return [self._next() for _ in range(n)]


def _answer(sheet):
    return Answer([], sheet)


def test_accent_repair_default_is_off_and_independent(cfg):
    assert cfg.models.layout.accent_repair is False
    enabled = _enabled(cfg)
    assert enabled.models.layout.accent_repair is True
    assert enabled.models.layout.window_repair is False
    windows = with_layout(cfg, window_repair=True)
    assert windows.models.layout.accent_repair is False


def test_disabled_keeps_accent_and_clean_sheet_makes_zero_checks(cfg):
    bad = _sheet([_win()], accent=BASE_ACCENT)
    assert [v.rule for v in _hard(bad, cfg)] == [Rule.FINISH]
    result, trace = _repair(bad, cfg)
    _assert_trace(trace, enabled=False)
    assert result == bad and trace["checked_candidates"] == 0
    assert trace["applied"] is False and trace["reverted"] is False

    good = _sheet([_win()])
    result, trace = _repair(good, _enabled(cfg))
    _assert_trace(trace, enabled=True)
    assert result == good and trace["checked_candidates"] == 0
    assert trace["applied"] is False and trace["reverted"] is False


def test_two_edges_snap_along_x_with_minimal_correction(cfg):
    enabled = _enabled(cfg)
    sheet = _sheet([_win()], accent=BASE_ACCENT)
    assert [v.rule for v in _hard(sheet, enabled)] == [Rule.FINISH]
    result, trace = _repair(sheet, enabled)
    _assert_clean(result, enabled)
    _assert_applied(trace, axis="x", side=0, zone_index=2,
                    deltas=(-0.18, -0.18), area_delta=0.0)
    assert 1 <= trace["checked_candidates"] <= 8
    _assert_preserved(sheet, result, 0, 2)
    assert _bounds(result.facades[0].zones[2]) == pytest.approx((2.0, 0.75, 3.5, 2.2))
    assert _uncovered(result, 0) <= _uncovered(sheet, 0) + EPS


def test_one_edge_on_other_side_keeps_second_support(cfg):
    enabled = _enabled(cfg)
    sheet = _sheet([_win(x=1.5)], accent=(0.0, 0.8, 1.3, 2.0),
                   length=8.0, side=2, with_plinth=False)
    assert [v.rule for v in _hard(sheet, enabled)] == [Rule.FINISH]
    result, trace = _repair(sheet, enabled)
    _assert_clean(result, enabled)
    _assert_applied(trace, axis="x", side=2, zone_index=1,
                    deltas=(0.0, 0.2), area_delta=0.24)
    _assert_preserved(sheet, result, 2, 1)
    assert _bounds(result.facades[2].zones[1]) == pytest.approx((0.0, 0.8, 1.5, 2.0))
    assert _uncovered(result, 2) <= _uncovered(sheet, 2) + EPS


def test_one_edge_snaps_along_y(cfg):
    enabled = _enabled(cfg)
    sheet = _sheet([_win(x=1.5)], accent=(2.0, 0.5, 2.5, 2.2), length=8.0)
    assert [v.rule for v in _hard(sheet, enabled)] == [Rule.FINISH]
    result, trace = _repair(sheet, enabled)
    _assert_clean(result, enabled)
    _assert_applied(trace, axis="y", side=0, zone_index=2,
                    deltas=(0.0, 0.2), area_delta=0.1)
    _assert_preserved(sheet, result, 0, 2)
    assert _bounds(result.facades[0].zones[2]) == pytest.approx((2.0, 0.5, 2.5, 2.4))


@pytest.mark.parametrize(("accent", "low", "high"), [
    pytest.param((4.5, 1.0, 5.5, 2.0), 0, 0, id="beyond_limit"),
    pytest.param((4.5, 0.8, 5.5, 2.0), 1, 8, id="leftover_error"),
    pytest.param((2.8, 1.0, 3.0, 2.0), 0, 8, id="collapse"),
])
def test_unusable_candidates_revert_to_original(cfg, accent, low, high):
    enabled = _enabled(cfg)
    sheet = _sheet([_win(x=2.0, w=1.0)], accent=accent)
    assert [v.rule for v in _hard(sheet, enabled)] == [Rule.FINISH]
    result, trace = _repair(sheet, enabled)
    _assert_trace(trace, enabled=True)
    assert result == sheet and trace["applied"] is False
    assert trace["reverted"] is True and low <= trace["checked_candidates"] <= high


def test_ineligible_sheets_are_not_touched(cfg):
    enabled = _enabled(cfg)
    window = _win()
    two = _sheet([window], accent=BASE_ACCENT,
                 extra_zones=[_accent((4.5, 1.0, 5.5, 2.0))])
    bent = [(2.18, 0.75), (3.68, 0.75), (3.68, 2.2), (3.0, 2.2), (3.0, 1.5), (2.18, 1.5)]
    nonrect = _sheet([window], shape=bent)
    stepped = _sheet([window], accent=BASE_ACCENT, runs=[
        WallRun(x0_m=0.0, x1_m=5.0, part=0, floors=1, eaves_m=3.0),
        WallRun(x0_m=5.0, x1_m=10.0, part=1, floors=1, eaves_m=4.0)])
    other = _sheet([window], accent=BASE_ACCENT,
                   forbidden=[ForbiddenZone(x0_m=1.5, x1_m=2.5)])
    assert len(_hard(two, enabled)) == 2
    assert len(_hard(nonrect, enabled)) == 1
    assert len(_hard(stepped, enabled)) == 1
    assert {v.rule for v in _hard(other, enabled)} == {Rule.FINISH, Rule.FORBIDDEN}
    for sheet in (two, nonrect, stepped, other):
        result, trace = _repair(sheet, enabled)
        _assert_trace(trace, enabled=True)
        assert result == sheet and trace["checked_candidates"] == 0
        assert trace["applied"] is False and trace["reverted"] is False


def test_candidate_limit_eight_stops_before_valid_pair(cfg):
    enabled = _enabled(cfg)
    windows = [
        _win(f"a{k}", x=2.16 + 0.02 * k, y=1.0 + 1.5 * k, w=0.2, h=0.4, floor=k + 1)
        for k in range(4)]
    windows += [
        _win(f"b{k}", x=3.58 + 0.02 * k, y=1.0 + 1.5 * k, w=0.2, h=0.4, floor=k + 1)
        for k in range(4)]
    sheet = _sheet(windows, accent=(2.0, 0.7, 4.0, 2.2), floors=4, eaves=6.5)
    assert [v.rule for v in _hard(sheet, enabled)] == [Rule.FINISH]
    result, trace = _repair(sheet, enabled)
    _assert_trace(trace, enabled=True)
    assert result == sheet and trace["applied"] is False
    assert trace["reverted"] is True and trace["checked_candidates"] == 8


def test_pipeline_disabled_uses_standard_retry_without_checks(cfg):
    assert cfg.models.layout.accent_repair is False
    sheet = _sheet([_win()], accent=BASE_ACCENT)
    model = Fake(_answer(sheet), _answer(sheet))
    with pytest.raises(ModelError) as refused:
        pipeline.layout(_sheet(), RUN, with_layout(cfg, attempts=2), model)
    assert model.calls == 2 and len(refused.value.attempts) == 2
    for attempt in refused.value.attempts:
        assert "ошибок валидатора" in attempt["error"]
        trace = attempt.get("accent_repair")
        if trace is not None:
            _assert_trace(trace, enabled=False)
            assert trace["checked_candidates"] == 0 and trace["applied"] is False


@pytest.mark.parametrize("window_repair", [False, True],
                         ids=["accent_only", "with_window_repair"])
def test_pipeline_repairs_accent_in_one_attempt_with_separate_trace(cfg, window_repair):
    enabled = _enabled(cfg, window_repair=window_repair, attempts=1)
    bad = _sheet([_win()], accent=BASE_ACCENT)
    model = Fake(_answer(bad))
    result = pipeline.layout(_sheet(), RUN, enabled, model)
    assert model.calls == 1
    _assert_clean(result.sheet, enabled)
    _assert_preserved(bad, result.sheet, 0, 2)
    assert _bounds(result.sheet.facades[0].zones[2]) == pytest.approx((2.0, 0.75, 3.5, 2.2))
    attempt = result.layout["attempts"][0]
    assert attempt["error"] is None
    trace = attempt["accent_repair"]
    _assert_applied(trace, axis="x", side=0, zone_index=2,
                    deltas=(-0.18, -0.18), area_delta=0.0)
    if not window_repair:
        assert "repair" not in attempt
    else:
        assert attempt.get("repair", {}).get("moves", []) == []


def test_pipeline_unfixable_accent_retries_then_refuses_with_trace(cfg):
    enabled = _enabled(cfg, attempts=2)
    bad = _sheet([_win(x=2.0, w=1.0)], accent=(4.5, 1.0, 5.5, 2.0))
    model = Fake(_answer(bad), _answer(bad))
    with pytest.raises(ModelError) as refused:
        pipeline.layout(_sheet(), RUN, enabled, model)
    assert model.calls == 2 and len(refused.value.attempts) == 2
    for attempt in refused.value.attempts:
        assert "ошибок валидатора" in attempt["error"]
        trace = attempt["accent_repair"]
        _assert_trace(trace, enabled=True)
        assert trace["applied"] is False and trace["checked_candidates"] == 0
        assert trace["reverted"] is True


def test_pipeline_token_error_is_not_repaired_and_good_attempt_has_zero_trace(cfg):
    enabled = _enabled(cfg, attempts=2)
    good = _sheet([_win()])
    model = Fake(TokenError("оборвался"), _answer(good))
    result = pipeline.layout(_sheet(), RUN, enabled, model)
    assert model.calls == 2
    first, second = result.layout["attempts"]
    assert first["error"].startswith("ответ не разобран:")
    first_trace = first.get("accent_repair")
    if first_trace is not None:
        _assert_trace(first_trace, enabled=True)
        assert first_trace["checked_candidates"] == 0 and first_trace["applied"] is False
    trace = second["accent_repair"]
    _assert_trace(trace, enabled=True)
    assert trace["checked_candidates"] == 0 and trace["applied"] is False
    assert trace["reverted"] is False and result.sheet == good


def test_accent_limit_independent_of_window_threshold(cfg):
    enabled = _enabled(cfg)
    # Настройка вертикального скачка окон не должна расширять область поиска отделки.
    larger = enabled.checks.model_copy(update={"window_jump_m": 1.0})
    adjusted = enabled.model_copy(update={"checks": larger})
    sheet = _sheet([_win()], accent=(0.0, 0.8, 1.6, 2.0))
    assert [v.rule for v in _hard(sheet, adjusted)] == [Rule.FINISH]
    result, trace = _repair(sheet, adjusted)
    assert result == sheet
    assert trace["applied"] is False


def test_accent_configuration_cannot_exceed_budget(cfg):
    from pydantic import ValidationError

    settings = cfg.models.layout
    with pytest.raises(ValidationError, match="accent_repair_max_candidates"):
        type(settings).model_validate({**settings.model_dump(), "accent_repair_max_candidates": 9})
