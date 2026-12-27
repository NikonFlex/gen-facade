"""gf#897. Граница чтения, воспроизводимость и физика выбранных окон."""

import hashlib
import json
from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from lume import geometry, rays
from lume.contracts import BuildingKind, ContourShape, RoofKind, SiteProvenance, make_rng
from lume.contracts.migration_registry import ProvenanceMark
from lume.contracts.style_registry import load_style_registry, resolve_profile_recipe


def _cottages_api():
    from lume import data

    if not hasattr(data, "synthesize_case") or not hasattr(data, "load_records"):
        pytest.fail("gf897: missing data loader and cottage synthesis API")
    return data


def _data_pin(api, body=b"broken", version="v1", source="manual"):
    return api.SourcePin(
        source_id=source, version=version, body_sha256=hashlib.sha256(body).hexdigest()
    )


def test_data_preflight_refuses_before_any_body():
    api = _cottages_api()
    read = Mock(return_value=b"broken")
    pin = _data_pin(api)
    train = api.Record(api.Split.TRAIN, pin, read)
    for purpose in api.Purpose:
        denied = [api.Split.TEST]
        if purpose in (api.Purpose.TRAIN, api.Purpose.CALIBRATE, api.Purpose.SYNTHESIZE):
            denied.append(api.Split.VAL)
        for split in denied:
            with pytest.raises(PermissionError):
                api.load_records([train, api.Record(split, pin, read)], purpose)
    read.assert_not_called()


def test_data_exam_requires_exact_frozen_pin_and_exam_purpose():
    api = _cottages_api()
    pin = _data_pin(api)
    permit = api.ExamPermit(pin=pin)
    read = Mock(return_value=b"broken")
    record = api.Record(api.Split.TEST, pin, read)
    with pytest.raises(ValidationError):
        permit.pin = _data_pin(api, version="v2")
    with pytest.raises(ValidationError):
        pin.version = "v2"
    for other in (_data_pin(api, b"x"), _data_pin(api, version="v2"), _data_pin(api, source="x")):
        with pytest.raises(PermissionError):
            api.load_records([record], api.Purpose.EXAM, api.ExamPermit(pin=other))
    for purpose in set(api.Purpose) - {api.Purpose.EXAM}:
        with pytest.raises(PermissionError):
            api.load_records([record], purpose, permit)
    for fake in (True, object(), pin):
        with pytest.raises(PermissionError):
            api.load_records([record], api.Purpose.EXAM, fake)
    read.assert_not_called()


def test_data_reject_mixed_lineage_even_for_lazy_iterators():
    api = _cottages_api()
    read = Mock()
    first = api.Record(api.Split.TRAIN, _data_pin(api), read)
    for pin in (_data_pin(api, version="v2"), _data_pin(api, source="resplan")):
        second = api.Record(api.Split.TRAIN, pin, read)
        with pytest.raises(ValueError) as error:
            api.load_records(iter([first, second]), api.Purpose.CALIBRATE)
        for label in ("manual", "v1", pin.source_id, pin.version):
            assert label in str(error.value)
    read.assert_not_called()


def test_data_bad_header_and_corrupt_body():
    api = _cottages_api()
    for field in ("version", "source_id", "body_sha256"):
        values = _data_pin(api).model_dump()
        values[field] = " "
        with pytest.raises(ValidationError):
            api.SourcePin(**values)
    read = Mock(return_value=b"not json")
    record = api.Record(api.Split.TEST, _data_pin(api), read)
    with pytest.raises(ValueError, match="SHA-256"):
        api.load_records([record], api.Purpose.EXAM, api.ExamPermit(pin=record.pin))
    read.assert_called_once()
    with pytest.raises(ValidationError):
        api.load_records(
            [api.Record(api.Split.TRAIN, _data_pin(api), lambda: b"broken")], api.Purpose.TRAIN
        )


def _data_flux(table):
    return sum(
        (row.flux_ulx - row.class3_shade_ulx) * (1000 - row.local_attenuation_permille) // 1000
        for row in table.entries
    )


def _data_case(api, seed=897, **options):
    return api.synthesize_case(seed, make_rng(seed), _data_flux, api.Recipe(**options))


def test_data_authorized_reads_with_pinned_provenance():
    api = _cottages_api()
    example = _data_case(api).inputs
    body = example.model_dump_json().encode()
    pin = _data_pin(api, body)
    read = Mock(return_value=body)
    for purpose in api.Purpose:
        split = api.Split.TRAIN
        permit = None
        if purpose is api.Purpose.EXAM:
            split = api.Split.TEST
            permit = api.ExamPermit(pin=pin)
        elif purpose is api.Purpose.VALIDATE:
            split = api.Split.VAL
        row = api.Record(split, pin, read)
        loaded = api.load_records([row, row], purpose, permit)
        assert len(loaded) == 2
        assert loaded[0].inputs == example
        assert loaded[1].pin == pin and loaded[1].split is split
        assert loaded[0].manifest == example.manifest
    assert read.call_count == len(api.Purpose) * 2


def _data_digest(model):
    raw = json.dumps(model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


def test_data_replay_and_input_digests():
    api = _cottages_api()
    case = _data_case(api)
    assert case.model_dump_json() == _data_case(api).model_dump_json()
    inputs = case.inputs
    manifest = inputs.manifest
    assert manifest.seed == 897
    assert manifest.mark is ProvenanceMark.CODE
    assert manifest.site_provenance is inputs.site.provenance is SiteProvenance.ASSUMED_FLAT_FREE
    assert manifest.style_profile_id == inputs.spec.style_profile_id
    assert manifest.lattice_hash == case.grid.lattice.lattice_hash
    assert len(bytes.fromhex(manifest.lattice_hash)) == 32
    assert manifest.plan_sha256 == _data_digest(inputs.plan)
    assert manifest.site_sha256 == _data_digest(inputs.site)
    assert manifest.spec_sha256 == _data_digest(inputs.spec)
    assert manifest.recipe_sha256 == _data_digest(case.recipe)
    changed = inputs.site.model_copy(update={"lat_deg": 51.0})
    assert inputs.model_copy(update={"site": changed}).manifest.site_sha256 != manifest.site_sha256
    assert _data_case(api, 898).inputs.manifest.spec_sha256 != manifest.spec_sha256
    rng = Mock()
    rng.random.return_value = 0.125
    altered = api.synthesize_case(897, rng, _data_flux)
    assert rng.random.called and altered.inputs.plan.walls != inputs.plan.walls


def test_data_all_profiles_share_colours_for_same_draw():
    api = _cottages_api()
    registry = load_style_registry()
    colours = set()
    for index in range(1, 25):
        case = _data_case(api, style_profile_id=index)
        spec = case.inputs.spec
        assert case.inputs.manifest.style_profile_id == index
        recipe = resolve_profile_recipe(registry, index)
        selected = spec.selected_catalog_item_ids
        omitted = {19: {126}, 23: {86}}
        excluded = omitted[index] if index in omitted else set()
        assert selected == tuple(
            item.item_id for item in recipe if item.enabled and item.item_id not in excluded
        )
        for item in registry.items:
            if item.item_id in selected:
                assert set(item.excludes).isdisjoint(selected)
                assert set(item.requires).issubset(selected)
        if index == 19:
            assert 125 in selected and 126 not in selected
        colours.add(spec.palette.primary_color)
    assert len(colours) == 1


def test_data_six_distinct_footprints_and_roof_shells():
    api = _cottages_api()
    shapes = (
        ContourShape.RECTANGLE,
        ContourShape.L_SHAPE,
        ContourShape.COMPLEX,
        ContourShape.U_SHAPE,
        ContourShape.COMPLEX,
        ContourShape.COMPLEX,
    )
    polygons = set()
    for template, kind, shape in zip(api.Template, RoofKind, shapes, strict=True):
        attic = kind is not RoofKind.FLAT
        case = _data_case(api, template=template, roof=kind, has_attic=attic, full_storeys=2)
        plan = case.inputs.plan
        assert plan.building_kind is BuildingKind.COTTAGE and plan.contour_shape is shape
        assert case.shell.scene.roof_kind is kind
        assert any(roof.has_attic for roof in case.shell.roofs) is attic
        assert case.inputs.spec.has_attic is attic
        assert {w.wing_id for w in plan.walls} == {w.wing_id for w in plan.wings}
        assert all(
            w.end == v.start
            for w, v in zip(plan.walls, plan.walls[1:] + plan.walls[:1], strict=True)
        )
        polygons.add(tuple(w.start for w in plan.walls))
        levels = {wing.full_storeys for wing in plan.wings}
        assert levels == ({1, 2} if template is api.Template.EXTENSION else {2})
        assert case.certificates.z_minus > 0
    assert len(polygons) == 6


def test_data_out_of_domain_and_one_storey_attic():
    api = _cottages_api()
    for options in (
        dict(full_storeys=0),
        dict(full_storeys=3),
        dict(style_profile_id=25),
        dict(roof=RoofKind.FLAT, has_attic=True),
        dict(threshold_ulx=0),
        dict(full_storeys=1, template=api.Template.EXTENSION),
    ):
        with pytest.raises(ValidationError):
            api.Recipe(**options)
    case = _data_case(api, full_storeys=1, roof=RoofKind.MANSARD, has_attic=True)
    assert case.inputs.plan.wings[0].full_storeys == 1
    assert case.shell.roofs[0].has_attic
    assert any(frame.storey == 2 for frame in case.grid.slot_frames)


def test_data_physical_replay_and_effective_flux():
    api = _cottages_api()
    metric = Mock(side_effect=_data_flux)
    case = api.synthesize_case(12, make_rng(12), metric)
    metric.assert_called_once_with(case.table)
    assert case.total_flux_ulx == _data_flux(case.table) > 0
    assert case.total_flux_ulx < sum(e.flux_ulx for e in case.table.entries)
    assert any(e.class3_shade_ulx > 0 for e in case.table.entries)
    assert any(e.local_attenuation_permille > 0 for e in case.table.entries)
    plan = case.inputs.plan
    assert geometry.decode_openings(case.grid, case.grid.fixed_openings) == plan.openings
    assert sum(o.is_main_entrance for o in plan.openings) == 1
    assert len(plan.openings) > 1
    assert case.options.meshes and case.options.frames
    table = rays.build_ray_table(
        case.shell.scene, case.grid.lattice, case.inputs.site, case.options
    )
    assert table == case.table
    assert {s.slot_id for s in case.grid.fixed_openings} == {
        f.slot_id for f in case.grid.slot_frames if f.is_main_entrance
    } | {assessment.entry.slot_id for assessment in case.windows}
    for assessment in case.windows:
        assert assessment.status is rays.LightStatus.PASS
        assert assessment.e_min_ulx >= case.recipe.threshold_ulx > 0
        assert not assessment.city_certificate_allowed
        assert assessment.limitation is rays.Limitation.ASSUMED_FLAT_FREE


def test_data_threshold_one_micro_lux_and_bad_metric():
    api = _cottages_api()
    case = _data_case(api)
    minimum = min(a.e_min_ulx for a in case.windows)
    assert case.total_flux_ulx > minimum + 1
    assert _data_case(api, threshold_ulx=minimum).certificates.z_minus > 0
    with pytest.raises(api.UncertifiedCase):
        _data_case(api, threshold_ulx=minimum + 1)
    with pytest.raises(ValueError, match="flux"):
        api.synthesize_case(897, make_rng(897), lambda table: _data_flux(table) + 1)


def test_data_untyped_labels_fail_closed():
    api = _cottages_api()
    read = Mock()
    pin = _data_pin(api)
    with pytest.raises(PermissionError):
        api.load_records([api.Record(api.Split.TEST.value, pin, read)], api.Purpose.TRAIN)
    with pytest.raises(PermissionError):
        api.load_records([api.Record(api.Split.TRAIN, pin, read)], object())
    read.assert_not_called()


def test_data_invalid_draw_or_negative_seed():
    api = _cottages_api()
    rng = Mock()
    for draw in (-0.1, 1.0, float("nan")):
        rng.random.return_value = draw
        with pytest.raises(ValueError):
            api.synthesize_case(1, rng, _data_flux)
    with pytest.raises(ValueError):
        api.synthesize_case(-1, make_rng(2), _data_flux)
