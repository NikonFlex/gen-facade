"""Сборка смешанной кровли и допустимые профили под фронтоном."""

import pytest
import shapely


def test_no_implicit_slope_before_span_is_known():
    from lume.geometry import RoofOptions

    with pytest.raises(ValueError, match="уклон ската"):
        _ = RoofOptions().slope
    assert RoofOptions(pitch_deg=45).slope == pytest.approx(1)


def test_independent_roof_survives_join_of_other_wings():
    from lume import contracts, data, geometry
    from lume.data.cottages import Dimensions, flat_site, house_spec, plan_for_size

    recipe = data.Recipe(template=data.Template.U)
    plan = plan_for_size(recipe, Dimensions(14, 8, 3))
    main, rear, separate = plan.wings
    independent = separate.model_copy(update={"role": contracts.WingRole.INDEPENDENT})
    mixed = plan.model_copy(update={"wings": (main, rear, independent)})
    spec = house_spec(recipe, contracts.make_rng(4))
    scene = geometry.build_scene(mixed, flat_site(), spec)
    options = geometry.SceneOptions(by_wing={independent.wing_id: geometry.RoofOptions()})
    unjoined = geometry.build_scene(mixed, flat_site(), spec, options)

    def roof(shell):
        return [
            s.vertices_mm
            for s in shell.surfaces
            if s.wing_id == independent.wing_id and s.kind is geometry.SurfaceKind.ROOF
        ]

    assert roof(scene) and roof(scene) == roof(unjoined)
    assert {s.wing_id for s in scene.surfaces if s.kind is geometry.SurfaceKind.ROOF} == {
        w.wing_id for w in mixed.wings
    }


def test_disjoint_or_broken_gable_cannot_define_window_head():
    from lume.contracts import PlanOpening
    from lume.geometry.window_heads import head_profile

    opening = PlanOpening(
        opening_id="bay",
        wall_id="east",
        offset_m=1,
        width_m=2,
        height_m=1.5,
        sill_m=3,
        is_main_entrance=False,
    )
    simple = shapely.Polygon([(0, 3), (4, 3), (4, 4.5), (2, 5.5), (0, 4.5)])
    assert len(head_profile(simple, opening)) == 3
    split = simple.union(shapely.box(1, 6, 3, 7))
    broken = shapely.Polygon([(0, 3), (4, 3), (4, 4.5), (2.5, 5.4), (1.5, 5.4), (0, 4.5)])
    assert head_profile(split, opening) == ()
    assert head_profile(broken, opening) == ()
