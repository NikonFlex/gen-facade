"""Общая дневная сцена из витрины для проверок геометрии."""

import pytest

from lume.cad import model
from lume.pipeline import gallery_100, showcase


@pytest.fixture
def gallery_parts():
    def build(index):
        slot = next(s for s in gallery_100.hundred_gallery_slots() if s.index == index)
        house = slot.solve()
        _, _, parts = showcase._scene(house.rich, house.solution, model.Lighting.DAY)
        return parts

    return build


@pytest.fixture
def extension_plan():
    from lume import data
    from lume.data.cottages import Dimensions, plan_for_size

    recipe = data.Recipe(template=data.Template.EXTENSION, full_storeys=2)
    return plan_for_size(recipe, Dimensions(14, 10, 3))
