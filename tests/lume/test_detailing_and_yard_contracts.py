"""Проверка публичного обмена деталями фасадов и вариантами двора."""

from importlib import import_module

import pytest
from pydantic import ValidationError

COLOR = dict(lightness=0.76, chroma=0.04, hue_deg=70)
POLYGON = tuple(dict(x=x, y=y) for x, y in ((0, 0), (3, 0), (3, 2), (0, 2)))


def _public(name):
    api = import_module("lume.contracts")
    assert name in api.__all__, f"missing contract {name}"
    return getattr(api, name)


def _reject(record, **changes):
    with pytest.raises(ValidationError):
        type(record).model_validate(record.model_dump() | changes)


def _check(*records):
    for record in records:
        cls = _public(type(record).__name__)
        assert cls.model_validate_json(record.model_dump_json()) == record
        _reject(record, extra_flag=True)
        field = next(iter(cls.model_fields))
        with pytest.raises(ValidationError, match="frozen_instance"):
            setattr(record, field, getattr(record, field))


def _opening():
    return _public("OpeningDetail")(
        opening_id="w",
        wall_id="south",
        shape="rectangular",
        is_door=False,
        sash_count=2,
        muntin_cols=2,
        muntin_rows=3,
        frame_width_m=0.08,
        frame_color=COLOR,
        trim_kind="flat_casing",
        casing_width_m=0.12,
        sill_projection_m=0.08,
        sill_thickness_m=0.04,
        shutter_kind="paneled",
        shutter_leaf_width_m=0.55,
        pediment_kind="straight_hood",
        pediment_rise_m=0.1,
        trim_color=COLOR,
        shutter_color=COLOR,
    )


def test_opening_constraints():
    window = _opening()
    _reject(window, is_door=True)
    _reject(window, door_kind="service_side")
    for field in ("casing_width_m", "shutter_leaf_width_m", "pediment_rise_m", "frame_width_m"):
        _reject(window, **{field: 0})
    _reject(window, sash_count=7)
    _reject(window, muntin_cols=9)
    _reject(window, muntin_rows=0)
    for door in _public("DoorKind"):
        data = window.model_dump() | dict(is_door=True, door_kind=door)
        assert type(window).model_validate(data).door_kind is door
    for shape in _public("OpeningShape"):
        assert type(window).model_validate(window.model_dump() | dict(shape=shape)).shape is shape


def _porch():
    return _public("AttachedVolume")(
        volume_id="p",
        wall_id="south",
        kind="porch",
        offset_m=1,
        width_m=2,
        depth_m=1,
        floor_z_m=0,
        top_z_m=3,
        roof_kind="shed",
        step_count=3,
        column_kind="square_timber",
        column_count=2,
        railing_kind="wood_balusters",
        railing_height_m=1,
        primary_color=COLOR,
        trim_color=COLOR,
    )


def _wall_parts():
    base = dict(wall_id="south", polygon_m=POLYGON, material="timber_cladding", color=COLOR)
    zone = _public("WallFinishZone")(
        **base,
        zone_id="z",
        role="upper_storey",
        pitch_m=0.15,
        orientation="horizontal",
        corner_phase_m=0,
    )
    decor = _public("DecorPlacement")(
        **base,
        decor_id="b",
        catalog_item_id=1,
        kind="timber_beam_v",
        projection_m=0.12,
        style_evidence="attested",
    )
    return zone, decor


def test_facade_geometry():
    zone, decor = _wall_parts()
    removal = _public("RemovedDecorRecord")(
        catalog_item_id=3,
        wall_id="south",
        target_id="w",
        predicate_id="span",
        reason="Недостаточная ширина простенка",
    )
    stack = _public("StackPlacement3D")(
        stack_id="c",
        kind="chimney",
        center_xy_m=POLYGON[1],
        base_z_m=5,
        width_m=0.4,
        depth_m=0.6,
        height_above_roof_m=1,
        material="brick",
        color=COLOR,
    )
    plan = _plan(zone, decor, removal, stack)
    _check(zone, decor, removal, stack, plan, plan.opening_details[0], plan.attached_volumes[0])
    _reject(zone, polygon_m=POLYGON[:2])
    _reject(decor, catalog_item_id=184)
    _reject(removal, reason="x")
    _reject(stack, height_above_roof_m=0)
    _reject(plan.attached_volumes[0], top_z_m=0)
    _reject(plan.attached_volumes[0], column_count=13)
    _reject(plan, style_profile_id=25)


def _plan(zone, decor, removal, stack):
    return _public("FacadeDetailPlan")(
        house_id="h",
        style_profile_id=9,
        style_label="Фахверк",
        roof_material="slate",
        roof_color=COLOR,
        plinth_material="natural_stone",
        plinth_color=COLOR,
        finish_zones=(zone,),
        opening_details=(_opening(),),
        decor_placements=(decor,),
        attached_volumes=(_porch(),),
        roof_stacks_3d=(stack,),
        removed_decor=(removal,),
    )


def _site():
    return _public("SiteIR")(
        site_id="site",
        provenance="geojson_explicit",
        parcel_polygon=POLYGON,
        street_red_line=POLYGON[:2],
        fence_segments=(),
        street_setback_m=3,
        neighbor_setback_m=2,
        lat_deg=55,
        lon_deg=38,
        north_azimuth_deg=0,
        terrain_samples=(),
        neighbors=(),
        trees=(),
        view_zones=(),
    )


def _features():
    return tuple(
        _public("YardFeature")(
            feature_id=kind.value,
            kind=kind,
            polygon_m=POLYGON,
            elevation_z_m=0,
            material="concrete",
        )
        for kind in _public("YardZoneKind")
    )


def _yard():
    option = _public("YardOptionMetrics")(
        option_id="a",
        placement_side="rear",
        path_length_m=6,
        direct_sun_pct=45,
        street_visibility_pct=10,
        window_view_pct=91,
    )
    return _public("YardLayout")(
        yard_id="y",
        site=_site(),
        parcel_shape="side_notch",
        terrain_mode="flat",
        slope_drop_m=0,
        house_footprint_m=POLYGON,
        features=_features(),
        candidates=(option,),
        chosen_option_id="a",
        priority="window_view",
    )


def test_yard_choice_and_relief():
    yard = _yard()
    option = yard.candidates[0]
    _check(yard, option, *yard.features)
    _reject(option, direct_sun_pct=101)
    _reject(option, street_visibility_pct=-1)
    _reject(option, window_view_pct=120)
    _reject(yard.features[0], polygon_m=POLYGON[:2])
    _reject(yard, features=yard.features[:3])
    _reject(yard, house_footprint_m=POLYGON[:3])
    _reject(yard, candidates=())
    _reject(yard, chosen_option_id="b")
    _reject(yard, slope_drop_m=1)
    for mode in ("gentle_slope", "terraced_slope"):
        _reject(yard, terrain_mode=mode)
        data = yard.model_dump() | dict(terrain_mode=mode, slope_drop_m=-1)
        assert type(yard).model_validate(data).slope_drop_m == -1


def test_style_registry():
    rules = _public("all_style_rules")()
    lookup = _public("get_style_rule")
    registry = import_module("lume.contracts.style_registry").load_style_registry()
    assert [r.profile_id for r in rules] == list(range(1, 25))
    assert rules == _public("all_style_rules")()
    _check(*rules)
    materials, shapes, decor = set(), set(), set()
    for profile, rule in zip(registry.profiles, rules, strict=True):
        assert lookup(profile.profile_id) == rule
        assert rule.label == profile.label
        p = rule.palette
        assert (p.primary_pct, p.secondary_pct, p.accent_pct) == (60, 30, 10)
        assert all(
            isinstance(c, _public("OklchColor"))
            for c in (p.primary_color, p.secondary_color, p.accent_color)
        )
        materials.update((p.primary_material, p.secondary_material, p.accent_material))
        shapes.update(rule.preferred_window_shapes)
        decor.update(rule.decor_kinds)
        assert rule.texture.muntin_cols and rule.texture.muntin_rows
    assert len(materials) >= 10 and len(shapes) >= 6 and len(decor) >= 10
    for invalid in (0, 25):
        with pytest.raises(ValueError):
            lookup(invalid)
    _reject(rules[0], label=rules[1].label)
    _reject(rules[0], preferred_roofs=())
    _reject(rules[0], preferred_window_shapes=())
    palette = rules[0].palette.model_dump() | dict(primary_pct=50, secondary_pct=40)
    _reject(rules[0], palette=palette)


def test_style_signatures_and_ir():
    rule = _public("get_style_rule")
    assert rule(8).upper_storey_distinct_material
    assert {"timber_beam_v", "timber_beam_h", "timber_brace"} <= set(rule(9).decor_kinds)
    assert rule(10).trim_kind == "carved_wood"
    assert rule(22).shutter_kind == "louvered"
    assert rule(22).pediment_kind == "keystone_lintel"
    original = (
        "PlanIR SiteIR RoomGraph HouseSpec SceneIR CandidateLattice ConstraintGraph RayTable "
        "LogitProvider SampleBatch GenerationResult FacadeSheet ExportManifest BenchmarkInput"
    )
    assert _public("ALL_IR_CONTRACTS") == tuple(map(_public, original.split()))
