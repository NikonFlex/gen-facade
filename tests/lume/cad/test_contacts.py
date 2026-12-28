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
    parts = list(solids._yard(yard, model.Lighting.DAY, -0.5))
    distances = [z + 0.5 + (y - 5) / 12 for _, y, z in vertices(parts[1])]
    assert min(distances) == pytest.approx(0)
    assert max(distances) == pytest.approx(0.045)


def test_corner_surfaces_meet():
    sheet, scene, data = example(8, enums.RoofKind.GABLE, "day")
    views = model.elevations(sheet, scene, data)
    parts = {p.name: vertices(p) for p in solids.solids(views, sheet, data)}
    for prefix, offset in [("finish:", .005), ("plinth:", .03), ("wall:", -data.wall_thickness_m)]:
        shared = parts[prefix + "W0"] & parts[prefix + "W1"]
        assert any(abs(x-10-offset)<1e-8 and abs(y+offset)<1e-8 for x,y,z in shared), prefix
