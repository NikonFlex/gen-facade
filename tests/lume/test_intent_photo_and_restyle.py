"""gf#911. Проверяем выход разбора и физический результат правок."""

import hashlib
import json
from io import BytesIO

import pytest

from lume import contracts, intent
from lume.contracts.style_palettes import get_style_rule
from lume.contracts.style_registry import load_style_registry


@pytest.fixture(scope="module")
def case():
    from lume import data, metrics_core

    return data.synthesize_case(42, contracts.make_rng(42), metrics_core.total_flux_ulx)


def test_materials(case):
    words = (
        "штукатурка кирпич вагонка гранит искусственный_камень бетон стукко клинкер "
        "металлокассеты стоячий_фальц фиброцемент стекло композит сланец черепица сруб побелка"
    )
    for kind, word in zip(contracts.MaterialKind, words.split(), strict=True):
        for name in (word, kind.value):
            parsed = intent.parse_brief(name.replace("_", " "), case.inputs.plan)
            assert parsed.palette.primary_material == kind
    assert isinstance(intent.parse_brief("кирпич бетон", case.inputs.plan), intent.IntentRefusal)


def test_profiles(case):
    for profile in load_style_registry().profiles:
        rule = get_style_rule(profile.profile_id)
        for text in (profile.label, f"style {profile.profile_id}"):
            parsed = intent.parse_brief(text, case.inputs.plan)
            assert parsed.style_profile_id == profile.profile_id
            assert (parsed.palette, parsed.texture) == (rule.palette, rule.texture)
    result = intent.parse_brief(
        "райт, молочная декоративная штукатурка, крыша графитовая, акцент красный, шаг 0.1",
        case.inputs.plan,
    )
    p = result.palette
    assert result.style_profile_id == 20 and result.texture.pitch_m == 0.1
    assert p.primary_material == contracts.MaterialKind.STUCCO
    assert p.primary_color.lightness > p.secondary_color.lightness
    assert p.accent_color.chroma > 0.1
    assert result.texture.muntin_rows == get_style_rule(20).texture.muntin_rows


def test_catalog(case):
    plan = case.inputs.plan
    for item in load_style_registry().items:
        if item.name in ("Craftsman", "Prairie"):
            continue
        result = intent.parse_brief(item.name, plan)
        assert str(item.item_id) in {o.value_text for o in result.user_overrides}, item.name
    text = "шале с жалюзийными ставнями, угловым рустом и мансардными окнами в скате"
    parsed = intent.parse_brief(text, plan)
    assert not parsed.clauses and parsed.roof_request is None
    assert {(o.field_name, o.value_text) for o in parsed.user_overrides} == {
        ("item", n) for n in ("46", "8", "124")
    }
    for bad in (
        "двускатные и односкатные слуховые окна",
        "1 и 3 этажа",
        "override 125; override 126",
    ):
        assert isinstance(intent.parse_brief(bad, plan), intent.IntentRefusal)


def _photo(fmt):
    from PIL import Image

    image = Image.new("RGB", (100, 10))
    image.putdata([(255, 0, 0)] * 600 + [(0, 255, 0)] * 300 + [(0, 0, 255)] * 100)
    output = BytesIO()
    image.save(output, format=fmt)
    return output.getvalue()


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "PPM"])
def test_photo(fmt, case):
    from lume.intent.photo_palette import extract_photo_palette

    photo = _photo(fmt)
    materials = tuple(contracts.MaterialKind)[:3]
    palette = extract_photo_palette(photo, materials)
    assert palette == extract_photo_palette(photo, materials)
    assert palette.primary_color.lightness == pytest.approx(0.628, abs=0.01)
    assert palette.secondary_color.hue_deg == pytest.approx(142.5, abs=2)
    assert palette.accent_color.hue_deg == pytest.approx(264, abs=3)
    options = intent.BriefOptions(photo=photo)
    parsed = intent.parse_brief("шале", case.inputs.plan, options)
    assert parsed.photo_reference_sha256 == hashlib.sha256(photo).hexdigest()
    assert parsed.palette.primary_color == palette.primary_color
    explicit = json.dumps(dict(palette=dict(accent_color=palette.primary_color.model_dump())))
    assert (
        intent.parse_brief(explicit, case.inputs.plan, options).palette.accent_color
        == palette.primary_color
    )


def test_bad_photo(case):
    empty = contracts.RoomGraph(rooms=(), adjacencies=())
    ctx = intent.IntentContext(graph=empty, north_azimuth_deg=0)
    for raw in (b"", b"bad", b"\xff\xd8intent\x00"):
        refusal = intent.parse_brief("", case.inputs.plan, intent.BriefOptions(photo=raw))
        assert refusal.fields == ("photo_reference",)
        assert intent.resolve_house_spec(refusal, case.inputs.plan, ctx) == refusal
    mono = intent.BriefOptions(photo=b"P6\n1 1\n255\n\xff\xff\xff")
    assert intent.parse_brief("", case.inputs.plan, mono).palette.primary_color.lightness > 0.99


def _item(n):
    return contracts.UserOverride(target_id="house", field_name="item", value_text=str(n))


def test_restyle(case):
    from lume.pipeline.editing import restyle_house

    for n in (1, 4, 8, 9, 11, 15, 19, 24):
        result = restyle_house(case, n, (_item(8),))
        assert result.plan == case.inputs.plan and result.result.z_minus > 0
        assert result.spec.palette == get_style_rule(n).palette
        details = result.detail_plan
        assert details.finish_zones and len(details.opening_details) == len(result.plan.openings)
        assert any(d.catalog_item_id == 8 for d in details.decor_placements)
    again = restyle_house(result.compiled, 24, (_item(8),))
    assert again.detail_plan == result.detail_plan
    for overrides in ((_item(125), _item(126)), (_item(184),)):
        with pytest.raises(ValueError):
            restyle_house(case, 4, overrides)
    with pytest.raises(ValueError):
        restyle_house(case, 25)


def test_locked(case):
    from lume.pipeline.editing import LockedEditRequest, edit_house_locked, restyle_house

    base = restyle_house(case, 9, (_item(8),))
    old = base.plan.openings[1]
    slot = next(f.slot_id for f in case.grid.slot_frames if f.opening_id == old.opening_id)
    changed = base.plan.openings[-1].model_copy(update={"width_m": 1.3})
    pins = dict(pinned_slot_ids=frozenset({slot}), pinned_catalog_ids=frozenset({8}))
    edit = LockedEditRequest(
        source=base,
        roof_kind=contracts.RoofKind.HIP,
        opening=changed,
        wing_storeys=(("main", 2),),
        **pins,
    )
    new = edit_house_locked(edit)
    assert old in new.plan.openings and changed in new.plan.openings
    assert new.plan.wings[0].full_storeys == 2
    assert new.compiled.context.scene.roofs[0].kind == contracts.RoofKind.HIP
    assert new.result.z_minus > 0 and new.compiled.context.rays != base.compiled.context.rays
    assert new.compiled.context.lattice != base.compiled.context.lattice
    assert new.detail_plan.finish_zones != base.detail_plan.finish_zones
    for d in base.detail_plan.decor_placements:
        if d.catalog_item_id == 8:
            assert d in new.detail_plan.decor_placements
    _reject_invalid(base, old, pins)


def _reject_invalid(base, old, pins):
    from lume.pipeline.editing import LockedEditRequest, edit_house_locked

    for patch in (
        dict(opening=old.model_copy(update={"width_m": 1})),
        dict(opening=old.model_copy(update={"opening_id": "missing"})),
        dict(pinned_slot_ids=frozenset({"bad"})),
        dict(pinned_catalog_ids=frozenset({184})),
        dict(wing_storeys=(("bad", 2),)),
        dict(wing_storeys=(("main", 3),)),
    ):
        with pytest.raises(ValueError):
            edit_house_locked(LockedEditRequest(source=base, **(pins | patch)))


def test_capacity(case):
    from lume.pipeline.editing import LockedEditRequest, edit_house_locked, restyle_house

    base = restyle_house(case, 8, (_item(46),))
    tight = base.plan.openings[1].model_copy(update={"offset_m": 0.2})
    edited = edit_house_locked(LockedEditRequest(source=base, opening=tight))
    assert edited.removed_decor_reasons
    assert any(d.catalog_item_id == 46 for d in edited.detail_plan.removed_decor)
    with pytest.raises(ValueError):
        edit_house_locked(
            LockedEditRequest(source=base, opening=tight, pinned_catalog_ids=frozenset({46}))
        )


def test_invalid_geometry_and_light(case):
    from dataclasses import replace

    from lume.pipeline.editing import LockedEditRequest, edit_house_locked, restyle_house

    base = restyle_house(case, 5)
    bad = base.plan.openings[1].model_copy(update={"offset_m": 100})
    with pytest.raises(ValueError):
        edit_house_locked(LockedEditRequest(source=base, opening=bad))
    context = base.compiled.context
    dark = replace(context, min_flux_ulx={key: 10**15 for key in context.min_flux_ulx})
    with pytest.raises(ValueError):
        restyle_house(replace(base.compiled, context=dark), 5)
    with pytest.raises(ValueError):
        edit_house_locked(LockedEditRequest(source=base, overrides=(_item(125), _item(126))))


def test_joinery_names(case):
    for text, number in (
        ("переплёт Craftsman", 50),
        ("дверь Craftsman", 63),
        ("переплет Prairie", 51),
    ):
        parsed = intent.parse_brief(text, case.inputs.plan)
        assert parsed.user_overrides == (_item(number),)
    for words in (
        "white plaster, secondary brown wood, accent black",
        "усадьба, белый, коричневый, чёрный",
    ):
        colors = intent.parse_brief(words, case.inputs.plan).palette
        assert (
            colors.primary_color.lightness
            > colors.secondary_color.lightness
            > colors.accent_color.lightness
        )
