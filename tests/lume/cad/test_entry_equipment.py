"""Приборы на простенках входной группы и их ведомость."""

from itertools import combinations

import pytest
from shapely import box

from lume import contracts, pipeline
from lume.cad.layers import polygon
from lume.cad.ornament import ornament
from lume.compiler.layout import opening_box


@pytest.mark.slow
def test_gallery_entry_equipment():
    solution = pipeline.hundred_gallery_slots()[88].solve().solution
    assert solution.plan and solution.sheet and solution.details
    main = next(o for o in solution.plan.openings if o.is_main_entrance)
    items = {
        d.catalog_item_id: d
        for d in solution.details.decor_placements
        if d.catalog_item_id in (72, 73, 133)
    }
    assert set(items) == {72, 73, 133}
    catalog = {i.item_id: i.style_evidence for i in solution.sheet.items}
    openings = [opening_box(o) for o in solution.plan.openings if o.wall_id == main.wall_id]
    for n, d in items.items():
        assert d.wall_id == main.wall_id
        assert catalog[f"catalog:{n}"] == d.style_evidence == contracts.StyleEvidence.INFERRED
        footprint = polygon(d.polygon_m)
        assert all(footprint.disjoint(o) for o in openings)
        layers = tuple(ornament(d))
        assert len(layers) >= 3
        assert all(footprint.buffer(1e-8).covers(part.shape) for part in layers)
        assert max(part.front for part in layers) == pytest.approx(d.projection_m)
        for a, b in combinations(layers, 2):
            overlap = min(a.front, b.front) - max(a.front - a.depth, b.front - b.depth)
            assert overlap < 1e-8 or a.shape.intersection(b.shape).area < 1e-8
    assert any(part.kind == "light" for part in ornament(items[133], night=True))


def test_unavailable_pier_is_recorded():
    from types import SimpleNamespace
    from unittest.mock import Mock

    from lume.compiler.fixtures import _entry

    door = SimpleNamespace(offset_m=0.1, width_m=1.1, opening_id="front")
    wall = SimpleNamespace(
        main=door,
        width=1.3,
        body=box(0, 0, 1.3, 3),
        occupied=box(0, 0, 1.3, 3),
        volumes=[],
        ids={72, 73, 133},
        reject=Mock(),
    )
    _entry(wall)
    assert {call.args[0] for call in wall.reject.call_args_list} == wall.ids
