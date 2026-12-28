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
