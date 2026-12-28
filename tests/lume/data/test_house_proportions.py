"""Размеры домов, привязка входа и ритм окон студии."""

from lume import contracts, data, geometry, metrics_core
from lume.data.garden import position


def _house(seed, profile=1):
    recipe = data.Recipe(style_profile_id=profile, full_storeys=2)
    return data.synthesize_rich_house(
        seed,
        contracts.make_rng(seed),
        metrics_core.total_flux_ulx,
        data.RichHouseOptions(recipe=recipe),
    )


def test_studio_proportions_follow_seed():
    houses = [_house(seed) for seed in range(12)]
    plans = [h.case.inputs.plan for h in houses]
    widths = {p.walls[0].end.x - p.walls[0].start.x for p in plans}
    assert min(widths) <= 10 and max(widths) >= 15
    assert len({p.walls[1].end.y for p in plans}) >= 4
    assert len({p.wings[0].eave_height_m for p in plans}) > 1
    assert (
        len({sum(o.wall_id == p.walls[0].wall_id for o in p.openings if o.sill_m) for p in plans})
        > 1
    )
    entries = set()
    for house in houses:
        plan = house.case.inputs.plan
        grid = house.case.grid
        assert geometry.decode_openings(grid, grid.fixed_openings) == plan.openings
        doors = {o.opening_id: position(plan, o)[0] for o in plan.openings if not o.sill_m}
        entries.add(doors["entry"])
        for name, kind in (
            ("entry", contracts.YardZoneKind.WICKET),
            ("garage", contracts.YardZoneKind.GATE),
        ):
            if name in doors:
                feature = next(f for f in house.yard.features if f.kind == kind)
                xs = [p.x for p in feature.polygon_m]
                assert abs(doors[name] - (min(xs) + max(xs)) / 2) < 1e-8
    assert len(entries) >= 3


def test_window_sizes_follow_style():
    def sizes(profile):
        plan = _house(3, profile).case.inputs.plan
        return {o.opening_id: (o.width_m, o.height_m) for o in plan.openings}

    plain, framed = sizes(1), sizes(16)
    assert plain["kitchen"] != framed["kitchen"]
    assert plain["wall-1-living"] != framed["wall-1-living"]


def test_studio_layout_refuses_existing_openings():
    import pytest

    from lume.contracts.style_palettes import get_style_rule
    from lume.data.cottages import cottage_plan
    from lume.data.rooms import fenestration

    recipe = data.Recipe()
    plan = cottage_plan(recipe, contracts.make_rng(1))
    with pytest.raises(ValueError, match="пустой оболочке"):
        fenestration(plan, recipe, get_style_rule(recipe.style_profile_id), 0.5, False)


def test_studio_dimensions_use_fractional_modules():
    from statistics import median

    from lume.data.cottages import studio_dimensions

    sizes = [studio_dimensions(data.Recipe(), contracts.make_rng(i), False) for i in range(2048)]
    assert all(8 <= d.depth <= min(12, d.width) and d.width <= 16 for d in sizes)
    assert all(round(x * 10) == x * 10 for d in sizes for x in (d.width, d.depth))
    assert len({d.width for d in sizes}) >= 50
    assert 10.5 <= median(d.width for d in sizes) <= 11.7
    assert sum(d.width >= 15 for d in sizes) < len(sizes) // 8


def test_studio_plan_preview_matches_certification(monkeypatch):
    from lume.data import houses

    options = data.RichHouseOptions(recipe=data.Recipe(template=data.Template.U))
    rich = data.synthesize_rich_house(
        4, contracts.make_rng(4), metrics_core.total_flux_ulx, options
    )

    def unexpected_trace(*args, **kwargs):
        raise AssertionError("Сводка планов не должна запускать трассировку")

    monkeypatch.setattr(houses, "certify_plan", unexpected_trace)
    assert data.synthesize_house_plan(4, contracts.make_rng(4), options) == rich.case.inputs.plan
