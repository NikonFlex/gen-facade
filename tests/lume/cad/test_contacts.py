"""Стыки в готовой сетке после применения выноса и рельефа."""

import pytest
from test_architecture import example, garden

from lume.cad import model, solids
from lume.contracts import enums


def vertices(part):
    return {p for face in part.faces for p in face}


def test_paving_meets_sloping_ground():
    yard = garden(2)
    feature = yard.features[0].model_copy(update=dict(elevation_z_m=0))
    yard = yard.model_copy(update=dict(features=(feature,)))
    parts = list(solids._yard(yard, model.Lighting.DAY, solids._ground(yard, (5, 5, -0.5))))
    distances = [z + 0.5 + (y - 5) / 12 for _, y, z in vertices(parts[1])]
    assert min(distances) == pytest.approx(0)
    assert max(distances) == pytest.approx(0.045)


def test_corner_surfaces_meet():
    sheet, scene, data = example(8, enums.RoofKind.GABLE, "day")
    views = model.elevations(sheet, scene, data)
    parts = {p.name: vertices(p) for p in solids.solids(views, sheet, data)}
    for prefix, offset in [
        ("finish:", 0.005),
        ("plinth:", 0.03),
        ("wall:", -data.wall_thickness_m),
    ]:
        shared = parts[prefix + "W0"] & parts[prefix + "W1"]
        assert any(abs(x - 10 - offset) < 1e-8 and abs(y + offset) < 1e-8 for x, y, z in shared), (
            prefix
        )


def test_terrace_has_two_levels_and_grounded_wall():
    from lume.contracts import inputs, yard

    layout = garden(2)
    samples = tuple(
        inputs.Point3D(x=x, y=y, z=z)
        for x in (0, 10)
        for y, z in ((0, 0), (11, 0), (11.25, -2), (18, -2))
    )
    site = layout.site.model_copy(update=dict(terrain_samples=samples))
    wall = next(f for f in layout.features if f.kind is yard.YardZoneKind.RETAINING_WALL)
    layout = layout.model_copy(
        update=dict(site=site, features=(wall.model_copy(update=dict(height_m=2)),))
    )
    terrain, barrier, *_ = solids._yard(
        layout, model.Lighting.DAY, solids._ground(layout, (5, 5, -0.5))
    )
    heights = {round(z, 3) for _, _, z in vertices(terrain)}
    assert max(heights) == -0.5
    assert -2.5 in heights
    assert {z for _, _, z in vertices(barrier)} == {-2.5, -0.5}


def test_deck_has_support_but_balcony_is_clear():
    from lume.cad import ornament
    from lume.contracts.detailing import AttachedKind

    _, _, data = example(8, enums.RoofKind.GABLE, "day", True)
    for a in data.details.attached_volumes:
        if a.kind not in (
            AttachedKind.PORCH,
            AttachedKind.VERANDA,
            AttachedKind.TERRACE_DECK,
            AttachedKind.BALCONY,
        ):
            continue
        layers = list(ornament.attached(a, -0.52, False))
        supports = [layer for layer in layers if layer.name.endswith(":support")]
        if a.kind is AttachedKind.BALCONY:
            assert not supports
        else:
            assert len(supports) == 1
            assert supports[0].shape.bounds[1::2] == pytest.approx((-0.52, a.floor_z_m - 0.15))


def test_support_base_follows_ground_at_every_vertex():
    sheet, scene, data = example(8, enums.RoofKind.GABLE, "day", True)
    views = model.elevations(sheet, scene, data)
    parts = solids.solids(views, sheet, data)
    bases = [vertices(p) for p in parts if p.name.endswith(":support")]
    assert len(bases) == 3
    for points in bases:
        by_xy = {}
        for x, y, z in points:
            by_xy[x, y] = min(z, by_xy.get((x, y), z))
        for (_, y), base in by_xy.items():
            assert base == pytest.approx(-0.5 - y / 12)
