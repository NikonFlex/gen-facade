"""gf#908. Проверка на фиксированных проёмах с реальным декодированием решётки."""

from dataclasses import replace
from math import ceil
from xml.etree import ElementTree

import shapely
from test_trajectory_sheet import _trajectory_context, _trajectory_plan

from lume import contracts
from lume.contracts.style_registry import load_style_registry, resolve_profile_recipe


def _api():
    from lume import compiler

    assert hasattr(compiler, "compile_facade_details"), "missing detail compiler"
    return compiler


def _house(api, roof, floors, changes):
    plan = _trajectory_plan(fixed=True)
    ops = tuple(
        o.model_copy(update=changes[i]) if i in changes else o for i, o in enumerate(plan.openings)
    )
    wing = plan.wings[0].model_copy(update=dict(full_storeys=floors, eave_height_m=3 * floors))
    plan = plan.model_copy(update=dict(openings=ops, wings=(wing,)))
    ctx = _trajectory_context(api, plan, roof=roof)
    return api.compile_constraints(
        replace(ctx, spec=ctx.spec.model_copy(update=dict(full_storeys=floors)))
    )


def _styled(base, profile, extra=()):
    rule = contracts.get_style_rule(profile)
    recipe = resolve_profile_recipe(load_style_registry(), profile)
    ids = {e.item_id for e in recipe if e.enabled}
    overrides = tuple(
        contracts.UserOverride(target_id="house", field_name="catalog_item_id", value_text=str(n))
        for n in extra
    )
    spec = base.context.spec.model_copy(
        update=dict(
            style_profile_id=profile,
            palette=rule.palette,
            texture=rule.texture,
            selected_catalog_item_ids=tuple(sorted(ids.union(extra))),
            user_overrides=overrides,
        )
    )
    return replace(base, context=replace(base.context, spec=spec))


def _render(api, house, options):
    from lume.compiler.drawing import draw

    path = dict.fromkeys(house.domains, 0)
    drawing = draw(house, path, options)
    assert set(house.context.plan.openings) <= set(drawing.plan.openings)
    assert drawing.details == api.compile_facade_details(house, path, options)
    svg = drawing.svg()
    assert svg == draw(house, path, options).svg()
    assert b"0.000" in svg and "±".encode() not in svg
    assert ElementTree.fromstring(svg).attrib["data-unit"] == "m"
    return drawing


def _check_decor(drawing):
    widths = {w.wall_id: w.width_m for w in drawing.sheet.walls_2d}
    holes = [
        (
            o.wall_id,
            shapely.box(o.offset_m, o.sill_m, o.offset_m + o.width_m, o.sill_m + o.height_m),
        )
        for o in drawing.plan.openings
    ]
    items = {i.item_id: i.style_evidence for i in drawing.sheet.items}
    for d in drawing.details.decor_placements:
        poly = shapely.Polygon([(p.x, p.y) for p in d.polygon_m])
        assert poly.is_valid and poly.area > 0
        assert poly.bounds[0] >= -1e-8 and poly.bounds[2] <= widths[d.wall_id] + 1e-8
        assert all(poly.intersection(h).area < 1e-10 for w, h in holes if w == d.wall_id)
        assert items[f"catalog:{d.catalog_item_id}"] == d.style_evidence


def test_all_profiles():
    api = _api()
    base = _house(api, contracts.RoofKind.GABLE, 2, {})
    kinds = set()
    volumes = set()
    for profile in range(1, 25):
        drawing = _render(api, _styled(base, profile), api.SheetOptions())
        _check_decor(drawing)
        details = drawing.details
        assert details.style_profile_id == profile
        kinds.update(d.kind for d in details.decor_placements)
        volumes.update(v.kind for v in details.attached_volumes)
        zones = {z.role: z for z in details.finish_zones}
        assert contracts.WallZoneRole.GABLE_FIELD in zones
        assert contracts.WallZoneRole.PLINTH in zones
        rule = contracts.get_style_rule(profile)
        if rule.upper_storey_distinct_material:
            assert (
                zones[contracts.WallZoneRole.UPPER_STOREY].material
                == rule.palette.secondary_material
            )
        if profile == 9:
            assert contracts.DecorElementKind.TIMBER_BRACE in {
                d.kind for d in details.decor_placements
            }
        assert len(details.opening_details) == len(drawing.plan.openings)
    # Технические элементы требуют явного выбора, даже когда стиль их допускает.
    active = _render(api, _styled(base, 3, (124, 136, 178)), api.SheetOptions())
    _check_decor(active)
    kinds.update(d.kind for d in active.details.decor_placements)
    assert set(contracts.DecorElementKind) <= kinds
    assert contracts.AttachedKind.BALCONY in volumes


def test_capacity():
    api = _api()
    changes = {1: dict(offset_m=0.03, height_m=2.06), 2: dict(offset_m=1.36), 3: dict(sill_m=0.05)}
    house = _styled(_house(api, contracts.RoofKind.GABLE, 1, changes), 16, (45, 39, 54, 70))
    drawing = _render(api, house, api.SheetOptions())
    _check_decor(drawing)
    records = drawing.details.removed_decor
    assert {45, 39, 54, 70} <= {r.catalog_item_id for r in records}
    assert all(any(r.reason in why for why in drawing.sheet.removed_decor_reasons) for r in records)
    op = next(d for d in drawing.details.opening_details if d.opening_id == "o&1")
    assert op.shutter_kind is contracts.ShutterKind.NONE
    assert op.pediment_kind is contracts.PedimentKind.NONE
    assert b"data-decor" in drawing.svg()


def _stacks(api, doors):
    pipes = tuple(
        contracts.RoofStackRecord(
            stack_id=n, kind=contracts.RoofStackKind.VENT_SHAFT, height_above_roof_m=1.1
        )
        for n in ("A", "B")
    )
    return api.SheetOptions(door_kinds=doors, roof_stacks=pipes, stack_bases={"A": (3, 1, 4)})


def test_portal_and_roof():
    api = _api()
    changes = {0: dict(offset_m=1, width_m=1.9, height_m=2.4), 3: dict(sill_m=0, height_m=2.2)}
    base = _house(api, contracts.RoofKind.GABLE, 2, changes)
    door = contracts.DoorKind
    opts = _stacks(api, {"o&3": door.TERRACE_GLASS})
    extra = (61, 62, 67, 81, 107, 125, 136, 137, 140, 178, 180)
    drawing = _render(api, _styled(base, 16, extra), opts)
    _check_decor(drawing)
    details = drawing.details
    main = next(d for d in details.opening_details if d.opening_id == "o&0")
    assert main.door_kind is door.DOUBLE_PORTAL and main.has_transom and main.has_sidelights
    volumes = {v.kind: v for v in details.attached_volumes}
    porch = volumes[contracts.AttachedKind.PORCH]
    assert abs(porch.offset_m + porch.width_m / 2 - 1.95) < 1e-8
    scene = base.context.scene
    soil = next(p for p in scene.profiles if p.wall_id == porch.wall_id)
    assert porch.step_count == ceil((scene.scene.z_floor0_abs_m - soil.at(1.95)) / 0.18)
    assert contracts.AttachedKind.VERANDA in volumes
    assert contracts.AttachedKind.DORMER_GABLE in volumes
    assert b"data-zone" in drawing.svg() and b"data-attached" in drawing.svg()
    assert len(details.roof_stacks_3d) == 2 and details.roof_stacks_3d[0].base_z_m == 4
    ids = [d.catalog_item_id for d in details.decor_placements]
    assert ids.count(136) == 2 and 178 in ids and 180 in ids
    assert any(
        i.style_evidence is contracts.StyleEvidence.USER_OVERRIDE for i in drawing.sheet.items
    )


def test_variants():
    api = _api()
    door = contracts.DoorKind
    changes = {1: dict(sill_m=0, width_m=2.6, height_m=2.2), 2: dict(sill_m=0, height_m=2.1)}
    opts = _stacks(api, {"o&1": door.GARAGE_GATE, "o&2": door.SERVICE_SIDE})
    for roof in contracts.RoofKind:
        base = _house(api, roof, 1, changes)
        house = _styled(base, 3, (124, 126, 127, 132, 175, 71, 138, 179))
        drawing = _render(api, house, opts)
        _check_decor(drawing)
        assert {door.GARAGE_GATE, door.SERVICE_SIDE, door.MAIN_ENTRANCE} <= {
            d.door_kind for d in drawing.details.opening_details
        }
        ids = {i.item_id for i in drawing.sheet.items}
        assert "catalog:175" in ids
        if roof is contracts.RoofKind.FLAT:
            assert {"catalog:132", "catalog:127"} <= ids
        if roof is contracts.RoofKind.GABLE:
            assert "catalog:126" in ids


def test_catalog_hosts():
    api = _api()
    changes = {0: dict(offset_m=2.3, height_m=2.86), 3: dict(sill_m=0, height_m=2.21)}
    base = _house(api, contracts.RoofKind.GABLE, 2, changes)
    for extra in (
        range(1, 184),
        (47, 40, 37, 43, 74, 98, 124, 133, 141, 142, 143, 144, 177, 182, 183),
    ):
        drawing = _render(api, _styled(base, 8, extra), api.SheetOptions())
        _check_decor(drawing)
        assert any(r.catalog_item_id == 74 for r in drawing.details.removed_decor)
        assert any(
            v.kind in (contracts.AttachedKind.TERRACE_DECK, contracts.AttachedKind.VERANDA)
            for v in drawing.details.attached_volumes
        )
