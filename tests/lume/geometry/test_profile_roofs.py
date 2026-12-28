"""Высота на границе стены и продолжение того же ската на свесе."""

import pytest

from lume import data, geometry
from lume.contracts import PlanIR, RoofKind, make_rng
from lume.data.cottages import flat_site, house_spec


def _scene(kind, style, span, attic=False, **kwargs):
    from lume.data.cottages import Dimensions, plan_for_size

    recipe = data.Recipe(roof=kind, style_profile_id=style, has_attic=attic)
    rng = make_rng(12)
    plan = plan_for_size(recipe, Dimensions(14, span, 3))
    options = geometry.SceneOptions(roof=geometry.RoofOptions(kind=kind, **kwargs))
    options = geometry.SceneOptions.model_validate_json(options.model_dump_json())
    return geometry.build_scene(plan, flat_site(), house_spec(recipe, rng), options)


def test_shed_rise_measured_at_wall_and_continued_to_eave():
    built = _scene(RoofKind.SHED, 3, 9.25)
    assert built.roofs[0].rise_mm == 1300
    panel = next(s for s in built.surfaces if s.kind == geometry.SurfaceKind.ROOF)
    assert {z for _, _, z in panel.vertices_mm} == {2944, 4356}
    assert _scene(RoofKind.SHED, 3, 12).roofs[0].rise_mm <= 1600
    assert _scene(RoofKind.SHED, 3, 9.25, pitch_deg=45).roofs[0].rise_mm == 9250


def test_roof_character_and_limits():
    rises = [_scene(RoofKind.GABLE, p, 10).roofs[0].rise_mm for p in (20, 5, 4)]
    assert 0 < rises[0] < rises[1] < rises[2] <= 3500


@pytest.mark.parametrize("kind", [k for k in RoofKind if k != RoofKind.FLAT])
def test_attic_headroom_and_limit(kind):
    for span in (8, 12):
        roof = _scene(kind, 3, span, True).roofs[0]
        assert roof.has_attic and 2200 <= roof.rise_mm <= 3500


def test_shed_level_on_sheet_and_mesh():
    from lume.cad import drawing
    from lume.cad.model import Lighting
    from lume.pipeline import showcase

    case = showcase.certify(3, showcase._options(3))
    inputs, views, parts = showcase._scene(case.rich, case.solution, Lighting.DAY)
    roof = [part for part in parts if part.name.startswith("roof:main:")]
    peak = max(p[2] for part in roof for tri in part.faces for p in tri)
    assert case.solution.sheet is not None
    page = drawing.pages(case.solution.sheet, inputs, views)[0]
    assert f"{peak:+.3f}".encode() in drawing.svg(page)
    assert any(part.name.startswith("roof:edge:") for part in parts)


def _shed_bay():
    from lume.data.cottages import Dimensions, plan_for_size

    recipe = data.Recipe(roof=RoofKind.SHED, template=data.Template.BAY, has_attic=True)
    plan = plan_for_size(recipe, Dimensions(14, 9.25, 3))
    options = geometry.SceneOptions(roof=geometry.RoofOptions(kind=recipe.roof))
    return plan, house_spec(recipe, make_rng(11)), options


def test_shed_over_bay_has_proportional_pitch():
    from lume.contracts import WingRole

    plan, spec, options = _shed_bay()
    built = geometry.build_scene(plan, flat_site(), spec, options)
    panels = [s for s in built.surfaces if s.kind == geometry.SurfaceKind.ROOF]
    branch = next(w for w in plan.wings if w.role is WingRole.REAR)
    end = next(p for p in panels if p.wing_id == branch.wing_id)
    heights = [z for _, _, z in end.vertices_mm]
    assert 0 < max(heights) - min(heights) <= 500
    shared = [p for p in end.vertices_mm if p[2] == max(heights)]
    assert plan.main_wing is not None
    main = [
        point
        for panel in panels
        if panel.wing_id == plan.main_wing.wing_id
        for point in panel.vertices_mm
    ]
    rear = [p for p in main if p[1] == max(q[1] for q in main)]
    assert len(shared) == 2
    for x, y, z in shared:
        assert min(p[0] for p in rear) <= x <= max(p[0] for p in rear)
        assert all((y, z) == p[1:] for p in rear)


@pytest.mark.parametrize("names", [("main", "annex"), ("zzz", "aaa"), ("rear-7", "main")])
def test_joined_roofs_ignore_wing_ids_and_order(names):
    plan, spec, options = _shed_bay()
    ids = {w.wing_id: name for w, name in zip(plan.wings, names, strict=True)}

    def renamed(obj):
        return obj.model_copy(update={"wing_id": ids[obj.wing_id]})

    candidate = plan.model_copy(
        update={
            "walls": tuple(map(renamed, plan.walls)),
            "wings": tuple(map(renamed, reversed(plan.wings))),
        }
    )
    restored = type(plan).model_validate_json(candidate.model_dump_json())
    original = geometry.build_scene(plan, flat_site(), spec, options)
    rebuilt = geometry.build_scene(restored, flat_site(), spec, options)
    assert {(ids[s.wing_id], s.kind, s.vertices_mm) for s in original.surfaces} == {
        (s.wing_id, s.kind, s.vertices_mm) for s in rebuilt.surfaces
    }
    assert tuple(map(renamed, original.roofs)) == rebuilt.roofs


def _bay_document():
    from lume.data.cottages import Dimensions, plan_for_size

    plan = plan_for_size(data.Recipe(template=data.Template.BAY), Dimensions(14, 9.25, 3))
    return plan.model_dump()


@pytest.mark.parametrize("role", ["rear", "main"])
def test_joined_roof_requires_unique_main(role):
    from lume.contracts import WingRole

    raw = _bay_document()
    for wing in raw["wings"]:
        wing["role"] = WingRole(role)
    with pytest.raises(ValueError, match="одно главное крыло"):
        PlanIR.model_validate(raw)


def test_independent_roofs_keep_old_wire_format():
    from lume.contracts import WingRole

    raw = _bay_document()
    for wing in raw["wings"]:
        del wing["role"]
    independent = PlanIR.model_validate(raw)
    assert independent.main_wing is None
    assert independent.model_dump() == raw
    assert all(w.role is WingRole.INDEPENDENT for w in independent.wings)
