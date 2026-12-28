"""Контакт деталей по сетке, которую читает студия."""

import pytest
from test_architecture import example

from lume import data
from lume.cad import model, solids
from lume.contracts import RoofKind, TerrainMode, make_rng
from lume.data.cottages import cottage_plan, house_spec


@pytest.fixture(scope="module")
def scene_parts():
    sheet, scene, inputs = example(8, RoofKind.GABLE, model.Lighting.DAY, True)
    views = model.elevations(sheet, scene, inputs)
    return solids.solids(views, sheet, inputs)


@pytest.fixture(scope="module")
def components(scene_parts):
    return {part.name: {p for tri in part.faces for p in tri} for part in scene_parts}


def test_all_foundations_on_slope(scene_parts):
    from test_bearing import unsupported_area

    terrain = next(p.faces for p in scene_parts if p.material == "terrain")
    bases = [p for p in scene_parts if p.category in ("step", "support")]
    assert bases
    for p in bases:
        assert unsupported_area(p.faces, terrain) < 1e-7, p.name


def test_downpipe_connects_to_wall_and_gutter(components):
    def depth(name):
        return [-y for _, y, _ in components[name]]

    assert max(depth("funnel:W0")) >= min(depth("gutter:W0"))
    assert min(depth("drain:W0:clamp:1")) <= 0.005
    assert min(z for x, y, z in components["drain:W0"]) > -0.5 + 0.045


def test_sill_drains_outward(components):
    sill = next(
        points
        for key, points in components.items()
        if key.endswith(":sill") and min(y for x, y, z in points) < -0.1
    )

    def top(y):
        return max(z for _, v, z in sill if v == y)

    depths = [y for _, y, _ in sill]
    assert top(min(depths)) < top(max(depths))


def test_stack_and_flashing_meet_pitched_surface(components):
    for name in ("stack:flue", "stack:flue:flashing"):
        # У трапециевидного фартука нижняя кромка шире верхней.
        sections = {}
        for _, y, z in components[name]:
            sections.setdefault(y, []).append(z)
        for y, zs in sections.items():
            height = 3 + (y + 0.4) * 2.5 / 5.4
            assert min(zs) <= height <= max(zs)


def test_porch_returns_leave_the_stair_open(components):
    # Слева стена свободна. Справа рельеф ставни O2 выступает на 0,11 м.
    for side, back in enumerate((0, -0.13)):
        rail = next(
            points
            for key, points in components.items()
            if key.startswith(f"attached:porch:side:{side}:")
        )
        assert max(y for x, y, z in rail) == pytest.approx(back)
        assert min(y for x, y, z in rail) == pytest.approx(-1.35)


def _plot(seed):
    recipe = data.Recipe()
    rng = make_rng(seed)
    return data.synthesize_yard(
        seed,
        rng,
        cottage_plan(recipe, rng),
        house_spec(recipe, rng),
        terrain_mode=TerrainMode.TERRACED_SLOPE,
    )


def test_steps_connect_terraces():
    yard = _plot(13)
    ground = solids._ground(yard, (0, 0, 0))
    parts = list(solids._yard(yard, model.Lighting.DAY, ground, 5))
    steps = [s for s in parts if "garden_steps" in s.name]
    heights = {round(z, 3) for step in steps for tri in step.faces for x, y, z in tri}
    assert max(heights) <= 0.045
    assert len(heights) >= 6


def test_yard_layout_and_shelter_are_specific():
    from lume.cad import landscape

    yard = _plot(9)
    ground = solids._ground(yard, (0, 0, 0))
    roofs = []
    for style in (1, 5, 13, 23):
        parts = solids._yard(yard, model.Lighting.DAY, ground, style)
        roof = next(s for s in parts if "outbuilding" in s.name and s.name.endswith(":roof"))
        roofs.append(roof.faces)
    assert len(set(roofs)) == 4

    def border(shape):
        return [
            (x, y)
            for kind, x, y, _ in landscape._groups(shape, landscape._garden(5))
            if kind == "grove"
        ]

    assert border(yard) != border(_plot(12))


def test_porch_last_step_stands_above_sloping_path(components):
    points = components["attached:porch:step:3"]
    for x, y, _ in points:
        heights = [h for u, v, h in points if x == u and y == v]
        grade = -0.5 - y / 12
        assert min(heights) == pytest.approx(grade)
        assert max(heights) > grade + 0.045


def test_stair_is_independent_of_route():
    from lume.cad import site
    from lume.contracts import YardZoneKind
    from lume.pipeline.gallery_100 import hundred_gallery_slots

    slot = hundred_gallery_slots()[5]
    yard = data.house_layout(slot.seed, make_rng(slot.seed), slot.options)[3]
    route = next(c for c in yard.candidates if c.option_id == yard.chosen_option_id)
    assert route.garden_steps_count == 0
    stair = next(f for f in yard.features if f.kind is YardZoneKind.GARDEN_STEPS)
    assert stair.step_count == 6
    stair = stair.model_copy(update=dict(step_count=4))
    layout = yard.model_copy(update=dict(features=(stair,)))
    layers = list(site.features(layout, model.Lighting.DAY))
    assert sum(layer.kind == "tread" for layer in layers) == 3
    parts = solids._yard(layout, model.Lighting.DAY, solids._ground(layout, (0, 0, 0)))
    steps = next(p for p in parts if p.category == YardZoneKind.GARDEN_STEPS)
    assert len({round(z, 3) for tri in steps.faces for _, _, z in tri}) == 5


def test_concrete_shelter_roof_keeps_yard_layer():
    sheet, scene, inputs = example(3, RoofKind.GABLE, model.Lighting.DAY, True)
    inputs = inputs.model_copy(update=dict(yard=_plot(13)))
    views = model.elevations(sheet, scene, inputs)
    parts = solids.solids(views, sheet, inputs)
    cover = next(p for p in parts if p.layer == "yard" and p.name.endswith(":roof"))
    assert cover.kind == model.Part.DETAIL
    assert cover.material == "concrete"
    assert cover.category == "roof"


def test_glazed_entrance_has_operable_leaf():
    from lume.cad import architecture, joinery
    from lume.contracts.detailing import DoorKind

    sheet, scene, inputs = example(2, RoofKind.GABLE, model.Lighting.DAY, True)
    views = model.elevations(sheet, scene, inputs)
    hole, cut, detail = next(
        row
        for view in views
        for row in architecture.cuts(view, inputs)
        if row[0].opening_id in inputs.door_opening_ids
    )
    detail = detail.model_copy(update=dict(door_kind=DoorKind.TERRACE_GLASS))
    layers = {p.kind: p for p in joinery.components(hole, cut, detail, inputs)}
    assert {"door", "glass", "handle", "threshold"} <= layers.keys()
    assert layers["glass"].material == "glass"
    assert layers["door"].shape.intersection(layers["handle"].shape).area > 0
    assert layers["door"].shape.intersection(layers["glass"].shape).area == 0


def test_import_terrace_stair_before_step_count():
    from lume.contracts import YardLayout, YardZoneKind

    yard = _plot(13)
    payload = yard.model_dump(mode="json")
    for item in payload["features"]:
        item.pop("step_count", None)
    imported = YardLayout.model_validate(payload)
    assert imported == yard
    flight = next(f for f in imported.features if f.kind is YardZoneKind.GARDEN_STEPS)
    assert flight.step_count == 6
    assert YardLayout.model_validate_json(imported.model_dump_json()) == imported


def test_terrace_reaches_garden_without_crossing_stair():
    from lume.cad import landscape, layers
    from lume.contracts import AttachedKind, YardZoneKind
    from lume.pipeline.gallery_100 import hundred_gallery_slots
    from lume.pipeline.showcase import _inputs

    item = hundred_gallery_slots()[2].solve()
    inputs = _inputs(item.rich, item.solution, model.Lighting.DAY)
    stair = next(f for f in inputs.yard.features if f.kind is YardZoneKind.GARDEN_STEPS)
    terraces = [
        v
        for v in inputs.details.attached_volumes
        if v.kind in (AttachedKind.VERANDA, AttachedKind.TERRACE_DECK)
    ]
    assert terraces and all(v.step_count > 0 for v in terraces)
    for area in landscape.deck_areas(inputs):
        assert area.intersection(layers.polygon(stair.polygon_m)).area < 1e-8
