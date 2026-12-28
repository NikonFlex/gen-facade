"""Явный номер карточки и свободная полоса рядом со ступенями."""

import pytest
import shapely

from lume import pipeline
from lume.cad import model
from lume.cad.layers import polygon
from lume.pipeline import showcase


@pytest.fixture(scope="module")
def colonial():
    house = pipeline.hundred_gallery_slots()[88].solve()
    inputs, views, parts = showcase._scene(house.rich, house.solution, model.Lighting.DAY)
    return house, inputs, parts, views[0].point(*views[0].traces.plinth[0])


@pytest.mark.slow
def test_gallery_plate_is_not_the_seed(colonial):
    house, _, parts, _ = colonial
    details = house.solution.details
    assert details and house.rich.case.inputs.seed != 89
    (plate,) = [d for d in details.decor_placements if d.catalog_item_id == 71]
    assert plate.house_number == 89
    key = f"decor:{plate.decor_id}:digits"
    digits = next(s for s in parts if s.name == key)
    assert digits.faces
    gallery = house.project()
    assert gallery.passports[key].catalog_item_id == 71
    assert all(
        gallery.passports[p.name].catalog_item_id == 173 for p in parts if p.catalog_item_id == 173
    )
    vectors = showcase.render_showcase_views(gallery)
    assert b'data-house-number="89"' in vectors["facade.svg"]


@pytest.mark.slow
def test_absent_address():
    case = showcase.certify(7, showcase._options(7))
    assert case.solution.details
    assert all(d.house_number is None for d in case.solution.details.decor_placements)


@pytest.mark.slow
def test_vase_clearance(colonial):
    from lume.cad import landscape
    from lume.cad.solids import _ground

    house, inputs, parts, anchor = colonial
    yard = house.rich.yard
    ground = _ground(yard, anchor)
    obstacles = shapely.union_all(
        [*landscape.deck_areas(inputs), *(polygon(f.polygon_m) for f in yard.features)]
    )
    pots = [p for p in parts if p.catalog_item_id == 173]
    assert pots
    assert all(p.layer == "yard" for p in pots)
    for p in pots:
        points = [v for face in p.faces for v in face]
        assert shapely.MultiPoint([(x, y) for x, y, _ in points]).convex_hull.disjoint(obstacles)
        if p.name.endswith(":pot"):
            offsets = [z - ground(x, y) for x, y, z in set(points)]
            assert min(offsets) >= -1e-6
            assert sum(abs(delta) < 1e-6 for delta in offsets) >= 12
