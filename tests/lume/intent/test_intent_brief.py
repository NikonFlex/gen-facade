"""Договор разбора и привязки намерений gf#888."""

import hashlib
import json

import pytest

from lume.contracts.enums import (
    MaterialKind,
    PlanMode,
    RefusalCode,
    RoofKind,
    RoomRole,
    TextureOrientation,
)
from lume.contracts.inputs import HouseSpec, PlanIR, RoomGraph, UserOverride
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.style_registry import (
    CellEvidenceCode,
    FallbackKind,
    RecipeOrigin,
    load_style_registry,
)


def _intent_api():
    from lume import intent

    if not hasattr(intent, "parse_brief") or not hasattr(intent, "resolve_house_spec"):
        pytest.fail("gf888: отсутствует API разбора и привязки intent")
    return intent


def _intent_walls():
    points = [(0, 0), (8, 0), (8, 5), (0, 5)]
    walls = [
        dict(wall_id=name, wing_id="A", start=dict(x=x, y=y), end=dict(x=u, y=v))
        for name, (x, y), (u, v) in zip("senw", points, points[1:] + points[:1], strict=True)
    ]
    return walls


def _intent_plan(fixed=False):
    opening = dict(
        opening_id="win",
        wall_id="n",
        offset_m=2,
        width_m=1.2,
        height_m=1.4,
        sill_m=0.9,
        is_main_entrance=False,
    )
    return PlanIR.model_validate(
        dict(
            plan_id="dacha",
            input_format="metric_json",
            contour_shape="rectangle",
            mode=PlanMode.WITH_OPENINGS if fixed else PlanMode.BLANK_CUBE,
            building_kind="cottage",
            scale_origin="metric_native",
            walls=_intent_walls(),
            wings=[
                dict(wing_id=name, full_storeys=count, has_attic=False, eave_height_m=count * 3)
                for name, count in (("A", 1), ("B", 2))
            ],
            openings=[opening] if fixed else [],
            forbidden_zones_floor1=[],
        )
    )


def _intent_context(api, **changes):
    rooms = [
        dict(
            room_id=key,
            role=role,
            wall_ids=list(walls),
            privacy_budget=1,
            storey_index=1,
            in_attic=False,
        )
        for key, role, walls in (
            ("kid", RoomRole.BEDROOM, "ne"),
            ("adult", RoomRole.BEDROOM, "nw"),
            ("food", RoomRole.KITCHEN, "se"),
        )
    ]
    data = dict(
        graph=RoomGraph.model_validate(dict(rooms=rooms, adjacencies=[])),
        north_azimuth_deg=0,
        room_names=(("nursery", "kid"), ("детская спальня", "kid")),
    )
    return api.IntentContext(**(data | changes))


def _intent_result(api, brief, fixed=False, **changes):
    plan = _intent_plan(fixed)
    parsed = api.parse_brief(brief, plan)
    if isinstance(parsed, api.IntentRefusal):
        return parsed
    return api.resolve_house_spec(parsed, plan, _intent_context(api, **changes))


@pytest.mark.parametrize(
    "brief",
    [
        "на северной стене без окон, кроме детской спальни; в кухне окно 1,237×1,41 м",
        "no windows on the north wall except the nursery; in the kitchen window 1237 x 1410 mm",
    ],
)
def test_intent_scope_intersection(brief):
    api = _intent_api()
    parsed = api.parse_brief(brief, _intent_plan())
    ban, request = parsed.clauses
    assert ban.action is api.Action.FORBID and ban.side is api.Side.NORTH
    assert ban.exception and ban.size is None
    assert request.action is api.Action.REQUIRE and request.room
    result = _intent_result(api, brief)
    assert result.clauses[0].targets == (api.Target(wall_id="n", room_id="adult"),)
    (exact,) = result.exact_openings
    assert (exact.size.width_m, exact.size.height_m) == (1.237, 1.41)
    assert {(t.wall_id, t.room_id) for t in exact.targets} == {("s", "food"), ("e", "food")}


@pytest.mark.parametrize(
    "brief",
    [
        "на западе окно 1.33x1.2, а на востоке без окон и в кухне окно 0.94х1.19 на юге",
        "west window 1.33×1.2, but no windows on east and in kitchen south window 0.94x1.19",
    ],
)
def test_intent_independent_actions(brief):
    api = _intent_api()
    result = _intent_result(api, brief)
    assert [c.action for c in result.clauses] == [
        api.Action.REQUIRE,
        api.Action.FORBID,
        api.Action.REQUIRE,
    ]
    assert [c.size.width_m for c in result.exact_openings] == [1.33, 0.94]
    assert [{t.wall_id for t in c.targets} for c in result.clauses] == [{"w"}, {"e"}, {"s"}]


def test_intent_exception_with_own_dimensions_and_rotated_site():
    api = _intent_api()
    result = _intent_result(
        api, "без окон на севере, кроме детской спальни с окном 1.07x1.4", north_azimuth_deg=90
    )
    assert result.clauses[0].targets == (api.Target(wall_id="e", room_id="food"),)
    (exact,) = result.exact_openings
    assert exact.targets == (api.Target(wall_id="e", room_id="kid"),)
    assert exact.size.width_m == 1.07


@pytest.mark.parametrize(
    "brief",
    [
        "в спальне без окон",
        "in garage no windows",
        "на севере окно; на севере без окон",
        "на юге без окон, кроме детской спальни",
        "north and south window 1x2",
    ],
)
def test_intent_unresolved_or_contradictory_targets(brief):
    api = _intent_api()
    failure = _intent_result(api, brief)
    assert failure.status is RefusalCode.NEEDS_INPUT and failure.fields


def test_intent_named_room_required():
    api = _intent_api()
    failure = _intent_result(api, "north no windows except nursery", room_names=())
    assert failure.reason is api.Reason.ADDRESS


@pytest.mark.parametrize(
    "brief",
    [
        "дом 1 этаж и 3 этажа",
        "one storey; three floors",
        "3 этажа",
        '{"full_storeys":1,"text":"3 floors"}',
        "крыло A 1 этаж; крыло A 2 этажа",
        '{"user_overrides":[{"target_id":"A","field_name":"full_storeys","value_text":"3"}]}',
    ],
)
def test_intent_storey_refusal_at_parse(brief):
    api = _intent_api()
    failure = api.parse_brief(brief, _intent_plan())
    assert failure.status is RefusalCode.NEEDS_INPUT
    assert failure.reason is api.Reason.STOREYS
    assert "full_storeys" in failure.fields


@pytest.mark.parametrize("brief", ["крыло A 1 этаж; крыло B 2 этажа", "1+2 этажа"])
def test_intent_wing_storeys(brief):
    api = _intent_api()
    result = _intent_result(api, brief)
    assert dict(result.wing_storeys) == {"A": 1, "B": 2}
    assert result.spec.full_storeys == 2


def test_intent_dialogue_and_photo():
    api = _intent_api()
    plan = _intent_plan()
    photo = b"P6\n1 1\n255\n\xb8\x5c\x42"
    options = api.BriefOptions(photo=photo, turns=("gable roof; на западе окно 1.01x1.25",))
    parsed = api.parse_brief("Craftsman, 2 floors with attic; кирпич", plan, options)
    result = api.resolve_house_spec(parsed, plan, _intent_context(api))
    assert result.spec.photo_reference_sha256 == hashlib.sha256(photo).hexdigest()
    assert result.spec.style_profile_id == 19 and result.spec.has_attic
    assert result.spec.palette.primary_material is MaterialKind.BRICK
    assert result.roof_request is RoofKind.GABLE
    assert result.exact_openings[0].size.height_m == 1.25
    assert HouseSpec.model_validate_json(result.spec.model_dump_json()) == result.spec


def test_intent_free_text_texture():
    api = _intent_api()
    result = _intent_result(api, "двускатная крыша; шаг 0,17 м вертикально фаза 0,03 м; сетка 3×4")
    texture = result.spec.texture
    assert result.roof_request is RoofKind.GABLE and not result.exact_openings
    assert (texture.pitch_m, texture.corner_phase_m) == (0.17, 0.03)
    assert texture.orientation is TextureOrientation.VERTICAL
    assert (texture.muntin_cols, texture.muntin_rows) == (3, 4)
    assert texture.muntin_overrides_pitch and api.WarningCode.GRID_PRIORITY in result.warnings


@pytest.mark.parametrize("material", list(MaterialKind))
def test_intent_palette_and_json_texture(material):
    api = _intent_api()
    color = dict(lightness=0.62, chroma=0.083, hue_deg=210)
    brief = json.dumps(
        dict(
            palette=dict(primary_material=material, accent_color=color),
            texture=dict(
                orientation="grid", pitch_m=0.32, corner_phase_m=0.08, muntin_cols=4, muntin_rows=2
            ),
            roof_request="hip",
        )
    )
    result = _intent_result(api, brief)
    palette = result.spec.palette
    assert (palette.primary_pct, palette.secondary_pct, palette.accent_pct) == (60, 30, 10)
    assert palette.primary_material is material and palette.accent_color.model_dump() == color
    assert result.spec.photo_reference_sha256 == ""
    assert result.roof_request is RoofKind.HIP
    texture = result.spec.texture
    assert texture.orientation is TextureOrientation.GRID
    assert (texture.pitch_m, texture.corner_phase_m, texture.muntin_cols, texture.muntin_rows) == (
        0.32,
        0.08,
        4,
        2,
    )
    assert texture.muntin_overrides_pitch and api.WarningCode.GRID_PRIORITY in result.warnings


@pytest.mark.parametrize(
    "brief",
    [
        "{bad",
        '{"palette":{"primary_pct":70}}',
        '{"texture":{"pitch_m":0}}',
        '{"texture":{"muntin_rows":0,"muntin_cols":2}}',
        '{"texture":{"muntin_cols":2}}',
        '{"style_profile_id":25}',
        '{"unknown":1}',
        "окно 0x2",
        "style 99",
        "gable roof; hip roof",
        "крыло Z 1 этаж",
        "1+2+1 этажа",
        '{"user_overrides":[{"target_id":"house","field_name":"bad","value_text":"3"}]}',
    ],
)
def test_intent_invalid_brief(brief):
    api = _intent_api()
    failure = _intent_result(api, brief)
    assert isinstance(failure, api.IntentRefusal)
    assert failure.status is RefusalCode.NEEDS_INPUT and failure.fields


def _intent_override(target, field, value):
    return UserOverride(target_id=target, field_name=field, value_text=str(value))


def _intent_json(*overrides):
    return json.dumps(dict(style_profile_id=19, user_overrides=[o.model_dump() for o in overrides]))


@pytest.mark.parametrize(
    "brief",
    [
        "north no windows",
        "на севере окно 1.25x1.4",
        _intent_json(_intent_override("win", "width_m", 1.3)),
        _intent_json(_intent_override("win", "offset_m", 1.8)),
        _intent_json(_intent_override("missing", "width_m", 1.2)),
    ],
)
def test_intent_fixed_mode_refuses_changes(brief):
    api = _intent_api()
    refusal = _intent_result(api, brief, True)
    assert refusal.status is RefusalCode.NEEDS_INPUT
    assert refusal.reason is api.Reason.FIXED_OPENING


def test_intent_fixed_room_binding():
    api = _intent_api()
    text = "north no windows except nursery"
    allowed = _intent_result(api, text, True, opening_rooms=(("win", "kid"),))
    assert isinstance(allowed, api.ResolvedIntent)
    assert _intent_result(api, text, True).reason is api.Reason.ADDRESS
    assert _intent_result(api, "north window 1.2x1.4", True).spec
    same = _intent_override("win", "width_m", 1.2)
    assert _intent_result(api, _intent_json(same), True).spec.user_overrides == (same,)


def test_intent_recipe_over_all_profiles():
    api = _intent_api()
    registry = load_style_registry()
    assert len(registry.profiles) == 24
    for profile in registry.profiles:
        brief = json.dumps(dict(style_profile_id=profile.profile_id))
        result = _intent_result(api, brief)
        assert _intent_result(api, brief) == result
        assert result.spec.style_profile_id == profile.profile_id
        assert len(result.recipe) == 183 and not result.hard_catalog_ids
        rule_grid = get_style_rule(profile.profile_id).texture.muntin_overrides_pitch
        assert result.spec.texture.muntin_overrides_pitch is rule_grid
        assert (api.WarningCode.GRID_PRIORITY in result.warnings) is rule_grid
        selected = set(result.spec.selected_catalog_item_ids)
        for item, entry in zip(registry.items, result.recipe, strict=True):
            assert entry.item_id == item.item_id
            assert entry.enabled == (item.item_id in selected)
            assert not (entry.enabled and selected.intersection(item.excludes))
            assert entry.evidence is item.evidence_by_profile[str(profile.profile_id)]
            _intent_evidence(entry, item)


def _intent_evidence(entry, item):
    if entry.evidence in (CellEvidenceCode.HYPOTHESIS_H, CellEvidenceCode.UNATTESTED):
        assert entry.origin is RecipeOrigin.DETERMINISTIC_FALLBACK
        assert entry.enabled == (item.fallback_policy is FallbackKind.BASE_CONSTRUCTIVE)
    else:
        assert entry.origin is RecipeOrigin.ATTESTED_SOURCE
        assert entry.enabled or item.item_id == 126


def test_intent_profile_without_evidence():
    api = _intent_api()
    registry = load_style_registry()
    items = tuple(
        item.model_copy(
            update={
                "evidence_by_profile": {
                    "1": CellEvidenceCode.HYPOTHESIS_H
                    if item.item_id % 2
                    else CellEvidenceCode.UNATTESTED
                }
            }
        )
        for item in registry.items
    )
    empty = registry.model_copy(update={"profiles": registry.profiles[:1], "items": items})
    result = _intent_result(api, "style 1", registry=empty)
    assert not result.hard_catalog_ids
    assert all(e.origin is RecipeOrigin.DETERMINISTIC_FALLBACK for e in result.recipe)
    assert set(result.spec.selected_catalog_item_ids) == {
        i.item_id for i in items if i.fallback_policy is FallbackKind.BASE_CONSTRUCTIVE
    }
    direct = _intent_result(api, "style 1; override 5", registry=empty)
    assert direct.recipe[4].origin is RecipeOrigin.DIRECT_USER_OVERRIDE
    assert direct.hard_catalog_ids == (5,) and direct.recipe[4].enabled


def test_intent_exclusion_priority():
    api = _intent_api()
    auto = _intent_result(api, "стиль 19")
    assert auto.recipe[124].enabled and not auto.recipe[125].enabled
    assert api.WarningCode.E_BEFORE_V in auto.warnings
    choice = _intent_override("house", "catalog_item_id", 126)
    preferred = _intent_result(api, _intent_json(choice))
    assert preferred.spec.user_overrides == (choice,)
    assert preferred.recipe[125].origin is RecipeOrigin.DIRECT_USER_OVERRIDE
    assert preferred.hard_catalog_ids == (126,) and not preferred.recipe[124].enabled
    assert api.WarningCode.USER_PRIORITY in preferred.warnings
    both = _intent_json(choice, _intent_override("house", "catalog_item_id", 125))
    refusal = _intent_result(api, both)
    assert refusal.reason is api.Reason.EXCLUDES
    assert {"125", "126"} <= set(refusal.fields)
    assert _intent_result(api, "override 184").status is RefusalCode.NEEDS_INPUT


def test_intent_explicit_wing_override():
    api = _intent_api()
    change = _intent_override("B", "full_storeys", 1)
    result = _intent_result(api, _intent_json(change))
    assert dict(result.wing_storeys) == {"A": 1, "B": 1}
    assert result.spec.full_storeys == 1
    assert result.spec.user_overrides == (change,)


def test_intent_aliases_and_coordination():
    api = _intent_api()
    text = "в кабинете окно 1x1 и на юге не ставить окна"
    result = _intent_result(api, text, room_names=(("кабинет", "adult"),))
    assert {t.room_id for t in result.clauses[0].targets} == {"adult"}
    assert result.clauses[1].action is api.Action.FORBID
    assert _intent_result(api, "без окон в кабинете").reason is api.Reason.ADDRESS


@pytest.mark.parametrize(
    "text",
    [
        "окно на севере 1x1 и на севере окно 2x2",
        "style 1; style 2",
        "override 125; override 126",
        "без окон в кухне; окно на юге",
        "крыло A 1 этаж; 2 этажа",
        "окно 1x1 2x2",
        "окно 1x",
        "окно -1x2",
        "на севере без окон кроме",
        "north window in bedroom",
        '{"texture":{"orientation":"invalid"}}',
        '{"palette":{"primary_pct":50,"accent_pct":20}}',
        '{"style_profile_id":1,"text":"style 2"}',
        '{"roof_request":"flat","text":"hip roof"}',
        _intent_json(_intent_override("win", "width_m", "bad")),
        _intent_json(_intent_override("house", "catalog_item_id", "bad")),
        _intent_json(_intent_override("house", "full_storeys", "bad")),
    ],
)
def test_intent_ambiguous_values(text):
    api = _intent_api()
    assert _intent_result(api, text, True).status is RefusalCode.NEEDS_INPUT


def test_intent_empty_wall_and_missing_direction():
    api = _intent_api()
    empty = RoomGraph(rooms=(), adjacencies=())
    result = _intent_result(api, "north window", graph=empty)
    assert result.clauses[0].targets == (api.Target(wall_id="n", room_id=None),)
    assert _intent_result(api, "north window", north_azimuth_deg=None).reason is api.Reason.ADDRESS
