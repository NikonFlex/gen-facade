"""Два уровня в разрыве контура у стены над пристройкой."""

import pytest
import shapely

from lume import data
from lume.cad import model
from lume.contracts.detailing import WallZoneRole


def _covering(parts, y, x, height):
    for part in parts:
        for tri in part.faces:
            if all(abs(p[1] - y) < 1e-6 for p in tri):
                face = shapely.Polygon([(u, z) for u, _, z in tri])
                if face.covers(shapely.Point(x, height)):
                    yield part
                    break


@pytest.mark.slow
def test_wall_continues_above_lower_roof(gallery_parts):
    parts = gallery_parts(93)
    for x in (-5.9, -3.4, -0.9):
        assert any(p.kind is model.Part.WALL for p in _covering(parts, 10.8, x, 5))
        assert any(p.category is WallZoneRole.UPPER_STOREY for p in _covering(parts, 10.805, x, 5))
        assert not list(_covering(parts, 10.8, x, 2))
    # На высоте 3,6 м над карнизом по бокам стена уже есть, под коньком ещё нет.
    assert list(_covering(parts, 10.8, -5.9, 3.6))
    assert not list(_covering(parts, 10.8, -3.4, 3.6))
    # Центр соседнего окна второго этажа остаётся открыт в толще стены.
    assert all(p.kind is not model.Part.WALL for p in _covering(parts, 10.8, 1.7, 4.5))


def test_unconnected_wall_has_no_abutment():
    from lume.cad import abutment
    from lume.contracts.enums import WingRole
    from lume.data.cottages import Dimensions, plan_for_size

    recipe = data.Recipe(template=data.Template.EXTENSION, full_storeys=2)
    plan = plan_for_size(recipe, Dimensions(14, 10, 3))
    rear = next(w for w in plan.wings if w.role is WingRole.REAR)
    assert len(list(abutment.junctions(plan))) == 1

    def shift(w):
        return w.model_copy(
            update={
                key: p.model_copy(update={"y": p.y + 10})
                for key, p in [("start", w.start), ("end", w.end)]
            }
        )

    walls = tuple(w if w.wing_id != rear.wing_id else shift(w) for w in plan.walls)
    assert not list(abutment.junctions(plan.model_copy(update={"walls": walls})))
