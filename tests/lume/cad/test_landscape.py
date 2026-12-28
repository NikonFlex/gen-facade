"""Декоративные посадки не занимают проходы и не меняют расчёт сцены."""

import numpy as np
import pytest
import shapely

from lume import data
from lume.cad.layers import polygon
from lume.cad.model import Lighting
from lume.contracts import TerrainMode, make_rng
from lume.data.cottages import cottage_plan, house_spec


@pytest.mark.parametrize("terrain", list(TerrainMode))
def test_garden_at_grade_clear_of_routes(terrain):
    from lume.cad.solids import _ground, _yard

    recipe = data.Recipe()
    rng = make_rng(12)
    yard = data.synthesize_yard(
        12, rng, cottage_plan(recipe, rng), house_spec(recipe, rng), terrain_mode=terrain
    )
    original = yard.model_dump_json()
    ground = _ground(yard, (0, 0, -0.5))
    parcel = polygon(yard.site.parcel_polygon)
    reserved = shapely.union_all(
        [polygon(yard.house_footprint_m), *(polygon(f.polygon_m) for f in yard.features)]
    )
    poses = []
    for style in (1, 5, 13, 23):
        solids = list(_yard(yard, Lighting.DAY, ground, style))
        assert len({s.name for s in solids}) == len(solids)
        types = {"shrub", "stone", "flower", "grove", "hedge"}
        garden = [s for s in solids if s.name.split(":")[1] in types]
        assert {s.name.split(":")[1] for s in garden} == types
        poses.append(tuple((s.name, s.color, len(s.faces)) for s in garden))
        for solid in garden:
            points = [p for tri in solid.faces for p in tri]
            if solid.name.startswith("yard:grove:") and solid.material == "foliage":
                trunks = next(s for s in garden if s.material == "wood")
                axes = {(x, y) for tri in trunks.faces for x, y, z in tri}
                assert any((x, y) in axes for x, y, z in points)
            else:
                assert min(z - ground(x, y) for x, y, z in points) <= 0.001
            shapes = shapely.convex_hull(shapely.multipoints(np.asarray(solid.faces)[:, :, :2]))
            assert shapely.covers(parcel, shapes).all() and shapely.disjoint(reserved, shapes).all()
    assert len(set(poses)) == 4
    assert yard.model_dump_json() == original


def test_shelter_and_rail_fence():
    from lume.cad.solids import _ground, _yard

    rng = make_rng(12)
    recipe = data.Recipe()
    yard = data.synthesize_yard(12, rng, cottage_plan(recipe, rng), house_spec(recipe, rng))
    solids = list(_yard(yard, Lighting.DAY, _ground(yard, (0, 0, 0))))
    assert any("outbuilding" in s.name and s.name.endswith(":roof") for s in solids)
    assert any("fence" in s.name and s.name.endswith(":posts") for s in solids)


def test_porch_trim_follows_profile():
    from lume.pipeline import showcase

    case = showcase.certify(7, showcase._options(7))
    _, _, parts = showcase._scene(case.rich, case.solution, Lighting.DAY)
    assert any(":rafter" in solid.name for solid in parts)


def test_mesh_semantics_do_not_depend_on_names():
    import json
    from dataclasses import replace

    from test_architecture import example

    from lume.cad import mesh, model
    from lume.cad.solids import solids
    from lume.contracts import RoofKind

    sheet, scene, inputs = example(8, RoofKind.GABLE, Lighting.EVENING, True)
    parts = solids(model.elevations(sheet, scene, inputs), sheet, inputs)
    blob = mesh.glb([replace(s, name=str(i)) for i, s in enumerate(parts)])
    nodes = json.loads(blob[20 : 20 + int.from_bytes(blob[12:16], "little")])["nodes"]
    attrs = [n["extras"] for n in nodes]
    assert {a["layer"] for a in attrs} == {"yard", "wall", "roof", "opening", "decor"}
    assert {"shine", "light", "glass", "walkway"} <= {a["category"] for a in attrs}
    assert all(a["material"] == "glass" for a in attrs if a["category"] == "glass")
