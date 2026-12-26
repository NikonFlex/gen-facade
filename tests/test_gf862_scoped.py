"""TDD-тесты детерминированного пост-этапа scoped.py (gf#862 Блок 4)."""

from tools.hybrid.gf862.parser import scoped


def test_round_window_conflicts_with_text_zone_without_autoshrink() -> None:
    res = scoped.check_round_opening_fit("круг 1.6 м в зоне 1.1 м")
    assert res["parsed_refusal"] == "none"
    assert res["requested_diameter_m"] == 1.6
    assert res["allowed_max_m"] == 1.1
    assert res["limit_source"] == "text_zone"
    assert res["status"] == scoped.ScopedStatus.CONFLICT.value
    assert res["conflict_code"] == scoped.ScopedConflictCode.DIAMETER_EXCEEDS_ZONE.value
    assert res["auto_shrink"] is False
    assert res["applied_diameter_m"] is None


def test_round_window_cm_and_comma_with_free_zone_and_wall_bearings() -> None:
    res_cm = scoped.check_round_opening_fit("круглое окно диаметром 160 см", free_zone_m=1.1)
    assert res_cm["requested_diameter_m"] == 1.6
    assert res_cm["allowed_max_m"] == 1.1
    assert res_cm["limit_source"] == "free_zone_param"
    assert res_cm["conflict_code"] == scoped.ScopedConflictCode.DIAMETER_EXCEEDS_ZONE.value
    assert res_cm["auto_shrink"] is False
    assert res_cm["applied_diameter_m"] is None

    res_wall = scoped.check_round_opening_fit("круглое окно диаметром 1,6 м", wall_width_m=1.8)
    assert res_wall["requested_diameter_m"] == 1.6
    assert res_wall["allowed_max_m"] == 1.5
    assert res_wall["bearing_reserve_m"] == 0.15
    assert res_wall["limit_source"] == "wall_width_minus_bearings"
    assert (
        res_wall["conflict_code"] == scoped.ScopedConflictCode.DIAMETER_EXCEEDS_WALL_NET_WIDTH.value
    )
    assert res_wall["auto_shrink"] is False
    assert res_wall["applied_diameter_m"] is None


def test_round_window_mm_boundary_reversed_order_and_non_positive_zone() -> None:
    ok_mm = scoped.check_round_opening_fit("круглое окно диаметром 1600 мм", free_zone_m=1.6)
    assert ok_mm["requested_diameter_m"] == 1.6
    assert ok_mm["allowed_max_m"] == 1.6
    assert ok_mm["status"] == scoped.ScopedStatus.OK.value
    assert ok_mm["applied_diameter_m"] == 1.6

    ok_rev = scoped.check_round_opening_fit("в зоне 1,1 м круглое окно 900 мм")
    assert ok_rev["requested_diameter_m"] == 0.9
    assert ok_rev["allowed_max_m"] == 1.1
    assert ok_rev["status"] == scoped.ScopedStatus.OK.value
    assert ok_rev["applied_diameter_m"] == 0.9

    ok_wall = scoped.check_round_opening_fit("круглое окно диаметром 160 см", wall_width_m=1.9)
    assert ok_wall["requested_diameter_m"] == 1.6
    assert ok_wall["allowed_max_m"] == 1.6
    assert ok_wall["status"] == scoped.ScopedStatus.OK.value
    assert ok_wall["applied_diameter_m"] == 1.6

    non_pos = scoped.check_round_opening_fit("круглое окно диаметром 1,6 м", wall_width_m=0.2)
    assert non_pos["allowed_max_m"] == -0.1
    assert non_pos["status"] == scoped.ScopedStatus.CONFLICT.value
    assert non_pos["conflict_code"] == scoped.ScopedConflictCode.NON_POSITIVE_ZONE.value
    assert non_pos["auto_shrink"] is False
    assert non_pos["applied_diameter_m"] is None


def test_feature_scope_forbid_except_applies_per_wall_zone() -> None:
    scope = scoped.build_feature_scope("без рустов, кроме цоколя")
    assert "руст" in scope["forbid_features"]
    assert scoped.ScopeZone.PLINTH.value in scope["except_zones"]

    wall_rust = scoped.apply_feature_to_zone(scope, scoped.ScopeZone.WALL, "русты")
    upper_rust = scoped.apply_feature_to_zone(scope, scoped.ScopeZone.UPPER_WALL, "русты")
    plinth_rust = scoped.apply_feature_to_zone(scope, scoped.ScopeZone.PLINTH, "русты")
    wall_trim = scoped.apply_feature_to_zone(scope, scoped.ScopeZone.WALL, "наличники")

    assert wall_rust["allowed"] is False
    assert wall_rust["conflict_code"] == scoped.ScopedConflictCode.FEATURE_FORBIDDEN_IN_ZONE.value
    assert upper_rust["allowed"] is False
    assert upper_rust["status"] == scoped.ScopedStatus.FORBIDDEN.value
    assert plinth_rust["allowed"] is True
    assert plinth_rust["status"] == scoped.ScopedStatus.ALLOWED_EXCEPTION.value
    assert wall_trim["allowed"] is True
    assert wall_trim["status"] == scoped.ScopedStatus.OK.value

    entry_scope = scoped.build_feature_scope("без пилястр, кроме входной зоны")
    wall_pil = scoped.apply_feature_to_zone(entry_scope, scoped.ScopeZone.WALL, "пилястры")
    entry_pil = scoped.apply_feature_to_zone(entry_scope, scoped.ScopeZone.ENTRY_ZONE, "пилястры")
    assert wall_pil["allowed"] is False
    assert entry_pil["status"] == scoped.ScopedStatus.ALLOWED_EXCEPTION.value
